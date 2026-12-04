import logging
import math
import random

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlmodel import Session

from ..cache import TTLCache
from ..data.database_init import postgresql_engine
from ..data import (
    category as category_data,
    channel as channel_data,
    comment as comment_data,
    objects,
    user as user_data,
    video as video_data,
    video_like as video_like_data,
    watch_history as watch_history_data,
)
from ..data.exceptions import VideoDeletionError
from ..recommend_system.core import config as rec_config
from ..recommend_system.inference.serving import get_recommender
from . import recommend as recommend_service

log = logging.getLogger(__name__)

FEED_PAGE_SIZE = 12
# 후보 카테고리 매핑에 없을 때의 기본 인덱스('미분류').
_UNCLASSIFIED_INDEX = rec_config.DEFAULT_CATEGORIES.index(rec_config.DEFAULT_CATEGORY)

# 콜드스타트(검색 임베딩이 없는 신규 업로드) 후보의 샘플링 가중치 = 최저 모델 가중치 × 이 비율.
# 작게 둬서 대체로 아래쪽에 머물되, 새로고침마다 가끔 위로 올라와 노출 기회를 준다(탐색).
_COLD_START_WEIGHT_RATIO = 0.1

# 홈 글로벌 피드는 누가 보든 내용이 같으므로 모든 유저가 공유하는 캐시에 담는다.
# 키는 (category_id, page) — 전역 피드는 category_id=None, 카테고리 칩 탐색은 해당 id
# (page_size는 항상 12 고정). presigned URL 만료(1h)보다 TTL이 짧아
# 캐시된 URL이 만료될 일은 없다. 새 업로드는 최대 TTL 뒤 자연 반영된다.
_feed_cache = TTLCache(ttl_seconds=30)

# 개인화 피드는 "(video_id, 샘플링 가중치) 리스트"를 유저별로 캐시한다(키=user_id).
# 페이지를 내릴 때(스크롤/페이지네이션)는 이 캐시 위에서 가벼운 작업만 하고 추천 모델(torch)을
# 다시 돌리지 않는다. 추천 입력이 바뀌면(영상 클릭(시청 기록) · 카테고리 가중치 변경)
# refresh_personalized_feed로 해당 유저의 추천을 **재계산해 캐시를 새로 채운다(warm)** —
# 캐시를 비우는 게 아니라. 그래서 다음 /videos 요청은 무거운 torch 계산 없이 캐시를 그대로
# 빠르게 내려준다(영상 클릭은 background, 가중치 변경은 동기). 값이 id+가중치뿐이라 presigned
# URL 만료와 무관하다(페이지를 조립할 때마다 새로 서명한다). TTL(18h)은 워밍이 한동안 없는
# 비활동 유저에게도 신규 업로드가 결국 반영되게 하는 안전망이다.
#
# 새로고침마다 피드를 섞기 위해, 요청의 seed로 점수 비례 가중 샘플링(_weighted_sample_order)을
# 적용한다 — 같은 seed면 같은 순서라 무한스크롤이 일관되고, 새 seed(새로고침)면 순서가 바뀐다.
# 비싼 점수 계산은 캐시하고, 싼 셔플만 매 요청 수행한다.
_personalized_cache = TTLCache(ttl_seconds=18 * 3600)


def _serialize_video_cards(videos, channel_names: dict, channel_avatars: dict) -> list[dict]:
    """영상 목록을 홈 피드 카드 dict(VideoCardOut 형태)로 직렬화한다(최신순/개인화 공통)."""
    return [
        {
            "id": v.id,
            "title": v.title,
            "channel_id": v.channel_id,
            "channel_name": channel_names.get(v.channel_id, ""),
            "channel_avatar": (
                objects.get_presigned_url(channel_avatars[v.channel_id])
                if channel_avatars.get(v.channel_id)
                else None
            ),
            "thumbnail_url": objects.get_presigned_url(v.thumbnail_key) if v.thumbnail_key else None,
            "views": v.view_count,
            "uploaded_at": v.uploaded_at.isoformat(),
        }
        for v in videos
    ]


def get_videos_feed(session: Session, page: int = 1, current_user=None, watch_history=None,
                    seed=None, category_id: int | None = None) -> dict:
    """홈 피드 한 페이지를 직렬화 가능한 dict로 반환한다.

    로그인 유저 + 추천 모델 산출물이 있으면 개인화 재랭킹 경로를 타고, 그 외(비로그인 또는
    모델 부재)에는 모든 유저가 공유하는 최신순 글로벌 피드를 그대로 내려준다. 임시 추천기는
    만들지 않는다 — 모델이 없으면 기존 최신순 동작이 유지된다. watch_history(Mongo 조회 결과)는
    웹 계층이 event loop에서 미리 await해 넘긴다(이 함수는 동기 — 스레드풀에서 호출된다).
    seed는 개인화 피드의 새로고침별 셔플용(없으면 순수 점수 순서). 최신순 피드는 seed 무시.
    category_id가 있으면(카테고리 칩 탐색) 개인화를 건너뛰고 해당 카테고리의 최신순 피드를
    내려준다 — 탐색은 명시적 필터라 추천 재랭킹 대상이 아니다.
    """
    if category_id is not None:
        return _get_recency_feed(session, page, category_id)
    recommender = get_recommender()
    if current_user is not None and recommender.available():
        return _get_personalized_feed(session, page, current_user, recommender, watch_history, seed)
    return _get_recency_feed(session, page)


def _build_candidates(session: Session, pool, cat_idx: dict) -> list[dict]:
    """후보풀 영상 → 추천기 rank()가 받는 후보 dict 목록(검색/랭킹 피처 키 포함)."""
    like_counts = video_data.get_like_counts(session, [v.id for v in pool])
    return [
        {
            "video_id": v.id,
            "channel_id": v.channel_id,
            "category_index": cat_idx.get(v.category_id, _UNCLASSIFIED_INDEX),
            "view_count": v.view_count,
            "like_count": like_counts.get(v.id, 0),
            "duration_sec": v.duration_sec,
        }
        for v in pool
    ]


def _get_recency_feed(session: Session, page: int, category_id: int | None = None) -> dict:
    """최신순 글로벌 피드(누가 보든 동일) — (category_id, page) 키로 모든 유저가 공유하는
    캐시에 담는다(read-through). 전역 피드는 category_id=None 키를 쓴다."""
    cache_key = (category_id, page)
    cached = _feed_cache.get(cache_key)
    if cached is not None:
        return cached
    videos, channel_names, channel_avatars, total = video_data.get_public_videos_page(
        session, page, category_id=category_id
    )
    result = {
        "videos": _serialize_video_cards(videos, channel_names, channel_avatars),
        "total": total,
        "page": page,
    }
    _feed_cache.set(cache_key, result)
    return result


def get_subscription_feed(session: Session, user_id: str, page: int) -> dict:
    videos, channel_names, channel_avatars, total = video_data.get_public_videos_page(
        session, page, subscriber_id=user_id
    )
    return {
        "videos": _serialize_video_cards(videos, channel_names, channel_avatars),
        "total": total,
        "page": page,
    }


def _get_personalized_feed(session: Session, page: int, current_user, recommender,
                           watch_history=None, seed=None) -> dict:
    """개인화 피드 한 페이지. 정렬용 (video_id, 가중치) 리스트를 유저별로 캐시한다.

    캐시 hit(스크롤/페이지네이션): 추천 모델을 돌리지 않고 캐시된 점수/가중치 위에서 seed로
    셔플해 해당 페이지만 잘라 직렬화한다. 캐시 miss(영상 클릭·가중치 변경으로 무효화됐거나
    TTL 만료): 후보풀을 한 번 재랭킹해 전체 (id, 가중치)를 만들고 캐시한 뒤 페이지를 내려준다.
    홈 피드는 seed-아이템이 없으므로 쿼리 타워는 zero-seed(seed=None)로 재사용한다 — 여기의
    seed 인자는 검색 seed가 아니라 새로고침별 셔플 seed다.
    """
    scored_list = _personalized_cache.get(current_user.id)
    if scored_list is None:
        scored_list = _compute_personalized_ranking(session, current_user.id, recommender, watch_history)
        _personalized_cache.set(current_user.id, scored_list)
    return _serve_ranked_page(session, scored_list, page, seed)


def _compute_personalized_ranking(session: Session, user_id: str, recommender,
                                  watch_history=None) -> list[tuple[str, float]]:
    """후보풀 → 쿼리(zero-seed)·랭킹 점수 × softmax(카테고리 가중치) = (video_id, 가중치) 리스트.

    추천 모델 추론(torch)을 포함하는 비싼 경로 — 유저별로 캐시되어 추천 입력이 바뀔 때만 다시 돈다.
    가중치(>0)는 _serve_ranked_page의 점수 비례 샘플링에 쓰인다. 검색 임베딩이 없는 후보
    (콜드스타트)는 작은 가중치를 줘 대체로 아래쪽에 두되 가끔 노출되게 한다(신규 업로드 탐색).
    """
    pool = video_data.get_candidate_pool(session)
    pool_by_id = {v.id: v for v in pool}
    cat_idx = category_data.category_index_by_id(session)

    weights = recommend_service.get_user_weights(session, user_id)
    mults = recommend_service.softmax_category_multipliers(weights)
    user_base = recommend_service.build_user_base_feats(session, user_id)

    candidates = _build_candidates(session, pool, cat_idx)
    scored = recommender.rank(None, watch_history or [], user_base, weights, candidates)

    return _rerank_scored(scored, pool, pool_by_id, cat_idx, mults)


def _serve_ranked_page(session: Session, scored_list: list[tuple[str, float]], page: int,
                       seed=None) -> dict:
    """(video_id, 가중치) 리스트에서 한 페이지를 잘라 카드로 직렬화한다(캐시 hit/miss 공통).

    seed가 있으면 점수 비례 가중 샘플링으로 순서를 정하고(새로고침마다 다른 피드), 없으면 점수
    내림차순 그대로 쓴다. 캐시된 id가 그 사이 삭제됐을 수 있으므로 조회되지 않는 id는 건너뛴다
    (total은 전체 길이 유지).
    """
    if seed is not None:
        ordered_ids = _weighted_sample_order(scored_list, seed)
    else:
        ordered_ids = [vid for vid, _ in scored_list]

    total = len(ordered_ids)
    offset = (page - 1) * FEED_PAGE_SIZE
    page_ids = ordered_ids[offset:offset + FEED_PAGE_SIZE]

    videos_by_id = video_data.get_videos_by_ids(session, page_ids)
    page_videos = [videos_by_id[vid] for vid in page_ids if vid in videos_by_id]

    channel_names, channel_avatars = video_data.get_channel_meta(
        session, {v.channel_id for v in page_videos}
    )
    return {
        "videos": _serialize_video_cards(page_videos, channel_names, channel_avatars),
        "total": total,
        "page": page,
    }


def _weighted_sample_order(scored_list: list[tuple[str, float]], seed) -> list[str]:
    """점수 비례 가중치로 seed-결정적 순열을 만든다(Efraimidis–Spirakis 가중 샘플링).

    각 항목 key = u^(1/w) (u~Uniform(0,1)) → key 내림차순이 가중 무작위 순열. 로그로 계산해
    수치 안정화: key' = ln(u)/w (ln u < 0, w 클수록 0에 가까워 상위). 같은 seed면 같은 순서라
    무한스크롤이 일관되고, seed가 바뀌면(새로고침) 순서가 바뀐다. 가중치 큰 영상이 위로 갈
    확률이 높지만 낮은 영상도 가끔 올라온다(탐색).
    """
    rng = random.Random(seed)
    keyed: list[tuple[float, str]] = []
    for vid, w in scored_list:
        w = w if w > 0 else 1e-9
        u = rng.random()
        key = math.log(u) / w if u > 0.0 else float("-inf")
        keyed.append((key, vid))
    keyed.sort(key=lambda kv: kv[0], reverse=True)
    return [vid for _, vid in keyed]


def has_cached_personalized_feed(user_id: str) -> bool:
    """유저의 개인화 피드 정렬 결과가 캐시돼 있는지(웹 계층이 시청기록 Mongo 조회를 건너뛰는 판단용)."""
    return _personalized_cache.get(user_id) is not None


def _open_session() -> Session:
    """요청 밖(background 워밍)에서 새 DB 세션을 연다. 테스트가 monkeypatch로 교체한다."""
    return Session(postgresql_engine)


async def refresh_personalized_feed(user_id: str) -> None:
    """추천 입력이 바뀌면(영상 시청 · 카테고리 가중치 변경) 개인화 피드를 즉시 재계산해
    캐시에 새로 채운다(warm). 캐시를 비우지 않으므로 다음 /videos는 무거운 torch 계산 없이
    캐시를 그대로 빠르게 내려준다.

    비싼 torch 추론은 threadpool에서 돌려 호출자(영상 시청 background task / 가중치 변경
    핸들러)의 이벤트 루프를 막지 않는다. 추천 모델이 없으면 no-op — /videos가 어차피 최신순
    폴백이라 캐시가 불필요하다.
    """
    recommender = get_recommender()
    if not recommender.available():
        return
    watch_history = await watch_history_data.get_recent_history(
        user_id, limit=rec_config.MAX_WATCH_HISTORY
    )
    await run_in_threadpool(_recompute_and_cache, user_id, watch_history)


def _recompute_and_cache(user_id: str, watch_history: list) -> None:
    """개인화 랭킹을 재계산해 캐시에 채운다(동기 — 스레드풀에서 호출). 요청 밖이라 자체 세션을 연다."""
    recommender = get_recommender()
    with _open_session() as session:
        scored = _compute_personalized_ranking(session, user_id, recommender, watch_history)
    _personalized_cache.set(user_id, scored)


def _rerank_scored(scored, pool, pool_by_id, cat_idx, mults) -> list[tuple[str, float]]:
    """랭킹 점수 × 카테고리 softmax 곱셈자 = (video_id, 가중치) 리스트(점수 내림차순).

    검색에서 빠진 후보(콜드스타트)는 최저 가중치의 일부(_COLD_START_WEIGHT_RATIO)를 줘 뒤에
    덧붙인다 — 점수 순서 폴백에선 맨 아래, 샘플링에선 가끔만 위로 올라온다(신규 업로드 탐색).
    """
    weighted = [
        (vid, s * mults[cat_idx.get(pool_by_id[vid].category_id, _UNCLASSIFIED_INDEX)])
        for vid, s in scored
    ]
    weighted.sort(key=lambda vs: vs[1], reverse=True)
    scored_set = {vid for vid, _ in weighted}

    baseline = weighted[-1][1] * _COLD_START_WEIGHT_RATIO if weighted else 1.0
    leftover = [(v.id, baseline) for v in pool if v.id not in scored_set]
    return weighted + leftover


def _get_watchable_video(session: Session, video_id: str, current_user, *,
                         require_ready: bool = False):
    """시청 가능한 영상인지 검사하는 공용 가드(동기 — 필요 시 스레드풀에서 호출).

    재생·댓글·좋아요가 공유한다. 규칙:
    - 없는 영상 → 404. private 영상은 채널 소유자 외 404(존재 자체를 숨긴다).
    - require_ready=True(댓글/좋아요): 피드에 노출되지 않는 처리중/실패 영상도
      소유자 외에는 404. 재생(get_playback_data)은 처리 상태를 안내해야 하므로 False.
    반환: (video, channel)
    """
    video, channel = _load_video_and_channel(session, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")
    is_owner = (current_user is not None and channel is not None
                and channel.owner_id == current_user.id)
    if video.visibility == "private" and not is_owner:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")
    if require_ready and video.status != "ready" and not is_owner:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")
    return video, channel


def get_playback_data(session: Session, video_id: str, current_user) -> dict:
    """재생에 필요한 메타데이터와 화질별 presigned URL을 반환한다.

    브라우저 <video>가 MinIO에서 직접 받도록 presigned URL을 내려준다(MinIO가
    Range 요청을 처리하므로 구간 탐색이 가능). private 영상은 채널 소유자에게만
    노출하고, 그 외에는 존재 자체를 숨기려고 404를 돌려준다.
    """
    video, channel = _get_watchable_video(session, video_id, current_user)

    # 아직 변환 전/중이거나 실패한 영상은 재생할 변형이 없으므로 상태만 알려준다.
    # (프론트는 processing이면 안내 후 폴링, failed면 실패 메시지를 띄운다.)
    if video.status != "ready":
        return {
            "id": video.id,
            "title": video.title,
            "status": video.status,
            "default_url": None,
            "qualities": [],
        }

    variants = video_data.get_video_variants(session, video_id)
    qualities = [
        {"resolution": v.resolution, "url": video_data.get_video_url(v.minio_key)}
        for v in variants
    ]
    # 기본 재생 URL: video.minio_key(최고화질)는 이미 qualities에 포함된 동일 객체이므로
    # 그 presign을 재사용한다(서명 1회 절약). 매칭이 없을 때만 따로 서명한다.
    url_by_key = {v.minio_key: q["url"] for v, q in zip(variants, qualities)}
    if video.minio_key:
        default_url = url_by_key.get(video.minio_key) or video_data.get_video_url(video.minio_key)
    else:
        default_url = qualities[0]["url"] if qualities else None

    owner = user_data.get_user_by_id(session, channel.owner_id) if channel else None
    like_count, liked = video_like_data.get_like_state(
        session, video_id, current_user.id if current_user else None
    )
    return {
        "id": video.id,
        "title": video.title,
        "status": video.status,
        "description": video.description,
        "views": video.view_count,  # DB에 저장된 실제값. 증가분은 응답 후 백그라운드에서 집계.
        "uploaded_at": video.uploaded_at,
        "duration_sec": video.duration_sec,
        "channel_id": video.channel_id,
        # category_id는 PlaybackOut에 없어 응답에서 걸러지지만, 시청기록 기록(background)에 쓰인다.
        "category_id": video.category_id,
        "channel_name": owner.name if owner else "",
        "channel_avatar": objects.get_presigned_url(owner.avatar_url) if owner and owner.avatar_url else None,
        "default_url": default_url,
        "qualities": qualities,
        "like_count": like_count,
        "liked": liked,
    }


def set_video_like(session: Session, video_id: str, current_user, liked: bool) -> dict:
    """현재 유저의 좋아요를 추가/제거한다. 볼 수 없는 영상이면 404. 갱신된 상태를 반환한다."""
    _get_watchable_video(session, video_id, current_user, require_ready=True)
    like_count = video_like_data.set_like(session, current_user.id, video_id, liked)
    return {"liked": liked, "like_count": like_count}


# ── 시청기록(watch history) ─────────────────────────────────
# 웹 계층은 mongodb를 직접 호출하지 않고 아래 서비스 함수를 통해서만 접근한다.

async def get_playback_with_resume(session: Session, video_id: str, current_user) -> dict:
    """재생 데이터에 이어볼 위치(resume_position_sec)를 병합해 한 번에 내려준다.

    동기 DB/MinIO 작업(get_playback_data)은 스레드풀로 오프로드해 이벤트 루프를
    막지 않는다(delete_video_owned와 동일 패턴). 이어볼 위치 읽기는 응답 경로에서
    동기적으로 처리해야 하므로 background가 아니라 여기서 직접 await 한다.
    """
    data = await run_in_threadpool(get_playback_data, session, video_id, current_user)
    if current_user is not None and data.get("status") == "ready":
        data["resume_position_sec"] = await watch_history_data.get_position(current_user.id, video_id)
    else:
        data["resume_position_sec"] = 0
    return data


async def record_watch_history(user_id: str, video_id: str, channel_id: str | None = None,
                               category_id: int | None = None, duration_sec: int | None = None) -> None:
    """영상을 열었다는 사실을 기록한다(위치 미변경). 로드 시 background task가 호출.

    추천 학습/서빙용 영상 메타(채널/카테고리/길이)도 함께 기록한다 — 재생 데이터에 이미 있어
    추가 쿼리가 없다. 시청 시퀀스의 seed 후보·candidate 피처 원천이 된다.

    영상 클릭은 개인화 피드의 입력(past-watch 시퀀스)을 바꾸므로, 시청기록을 갱신한 뒤 이 유저의
    추천을 즉시 재계산해 캐시에 새로 채운다(warm). 무거운 torch 계산은 이 background task 안에서
    끝나므로, 다음 홈 피드 요청은 캐시를 그대로 빠르게 받는다.
    """
    await watch_history_data.upsert_watch_history(
        user_id, video_id, channel_id=channel_id, category_id=category_id, duration_sec=duration_sec
    )
    await refresh_personalized_feed(user_id)


async def save_watch_progress(user_id: str, video_id: str, position_sec: int) -> None:
    """현재 재생 위치를 저장한다(이어보기용). player.js의 주기 보고가 호출."""
    await watch_history_data.upsert_watch_history(user_id, video_id, position_sec)


async def get_watch_history(session: Session, user_id: str) -> dict:
    """내 시청기록을 최근 본 순으로 반환한다. Mongo 기록 + PostgreSQL 영상 메타를 합친다."""
    docs = await watch_history_data.get_recent_history(user_id)
    items = await run_in_threadpool(_build_history_items, session, docs)
    return {"history": items}


def _build_history_items(session: Session, docs: list[dict]) -> list[dict]:
    """시청기록 문서 목록에 PostgreSQL 영상 메타를 입혀 카드 아이템으로 만든다(동기 — 스레드풀).

    이미 삭제된 영상은 건너뛴다(Mongo 정리 전 레이스 등 방어)."""
    items: list[dict] = []
    for doc in docs:
        video = video_data.get_video_by_id(session, doc["video_id"])
        if video is None:
            continue
        channel = channel_data.get_channel_by_id(session, video.channel_id)
        owner = user_data.get_user_by_id(session, channel.owner_id) if channel else None
        watched_at = doc.get("watched_at")
        items.append({
            "id": video.id,
            "title": video.title,
            "channel_id": video.channel_id,
            "channel_name": owner.name if owner else "",
            "channel_avatar": (
                objects.get_presigned_url(owner.avatar_url) if owner and owner.avatar_url else None
            ),
            "thumbnail_url": objects.get_presigned_url(video.thumbnail_key) if video.thumbnail_key else None,
            "uploaded_at": video.uploaded_at.isoformat(),
            "duration_sec": video.duration_sec,
            "position_sec": doc.get("position_sec", 0),
            "watched_at": watched_at.isoformat() if hasattr(watched_at, "isoformat") else watched_at,
        })
    return items


# ── 댓글(comment) ───────────────────────────────────────────
# 웹 계층은 mongodb를 직접 호출하지 않고 아래 서비스 함수를 통해서만 접근한다.

async def add_video_comment(session: Session, video_id: str, current_user, text: str) -> dict:
    """영상에 댓글을 단다. 볼 수 없는 영상(_get_watchable_video 규칙)이면 404.
    저장된 댓글을 카드 dict로 반환한다."""
    await run_in_threadpool(
        _get_watchable_video, session, video_id, current_user, require_ready=True
    )
    doc = await comment_data.add_comment(video_id, current_user.id, text)
    items = await run_in_threadpool(_build_comment_items, session, [doc])
    return items[0]


async def get_video_comments(session: Session, video_id: str, current_user) -> dict:
    """한 영상의 댓글을 최신순으로 작성자 메타와 함께 반환한다.

    볼 수 없는 영상(_get_watchable_video 규칙)이면 404 — private 영상 id를 아는 것만으로
    댓글이 읽히는 유출을 막는다."""
    await run_in_threadpool(
        _get_watchable_video, session, video_id, current_user, require_ready=True
    )
    docs = await comment_data.get_comments(video_id)
    items = await run_in_threadpool(_build_comment_items, session, docs)
    return {"comments": items, "total": len(items)}


def _build_comment_items(session: Session, docs: list[dict]) -> list[dict]:
    """댓글 문서 목록에 PostgreSQL 작성자 메타(이름/아바타)를 입힌다(동기 — 스레드풀).

    _build_history_items와 같은 패턴. 작성자가 탈퇴 등으로 없으면 빈 값으로 둔다."""
    items: list[dict] = []
    for doc in docs:
        author = user_data.get_user_by_id(session, doc["user_id"])
        created_at = doc.get("created_at")
        items.append({
            "id": str(doc["_id"]),
            "text": doc["text"],
            "user_id": doc["user_id"],
            "author_name": author.name if author else "",
            "author_avatar": (
                objects.get_presigned_url(author.avatar_url) if author and author.avatar_url else None
            ),
            "likes": doc.get("likes", 0),
            "created_at": created_at.isoformat() if hasattr(created_at, "isoformat") else created_at,
        })
    return items


async def delete_video_comment(video_id: str, comment_id: str, current_user) -> None:
    """본인이 쓴 댓글만 삭제한다. 없거나 본인 것이 아니면 404."""
    deleted = await comment_data.delete_comment(video_id, comment_id, current_user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail="댓글을 찾을 수 없습니다.")


def update_video_owned(session: Session, video_id: str, current_user, form) -> dict:
    """채널 소유자만 자신의 영상 메타(제목/설명/공개 범위)를 수정한다(PATCH).

    제목/설명 변경은 캐시를 건드리지 않는다 — 개인화 피드는 페이지마다 행을 재조회하고
    (_serve_ranked_page → get_videos_by_ids), 최신순 캐시는 30s TTL이라 곧 자연 반영된다.
    공개 범위가 바뀌면(특히 → private/unlisted) 두 캐시를 모두 비운다: 개인화 캐시의
    id 리스트는 visibility를 다시 거르지 않으므로(get_videos_by_ids에 필터 없음) 비우지
    않으면 비공개 전환된 영상이 최대 18h 동안 피드에 계속 노출된다.
    """
    video, channel = _load_video_and_channel(session, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")
    if channel is None or channel.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="수정 권한이 없습니다.")

    visibility_changed = form.visibility is not None and form.visibility != video.visibility
    video = video_data.update_video_fields(
        session, video,
        title=form.title, description=form.description, visibility=form.visibility,
    )
    if visibility_changed:
        _feed_cache.clear()
        _personalized_cache.clear()
    return {
        "id": video.id,
        "title": video.title,
        "description": video.description,
        "visibility": video.visibility,
        "status": video.status,
    }


async def delete_video_owned(session: Session, video_id: str, current_user):
    """채널 소유자만 자신의 영상을 삭제하도록 권한을 검사한 뒤, 저장소 간 정리를 조율한다.

    삭제 순서: 외부 저장소(MinIO → MongoDB)를 먼저 정리하고, 소스 오브 트루스인
    PostgreSQL 행을 마지막에 지운다. MinIO·MongoDB 삭제는 idempotent(없는 객체/문서
    삭제는 no-op)하므로, 어느 외부 단계가 실패해도 PG 레코드가 남아 같은 video_id로
    안전하게 재시도할 수 있다. 마지막 PG 삭제만 실패하면 객체가 이미 지워진 tombstone
    레코드가 남는데, 이 역시 재시도 시 idempotent 외부 삭제 후 정리된다.

    이 cross-store 오케스트레이션은 서비스 계층의 책임이다 — data/ 계층은 각 저장소의
    단일 CRUD만 담당한다. 동기 boto3/DB I/O는 스레드풀로 오프로드해 이벤트 루프를 막지
    않는다(MongoDB await 때문에 이 함수는 async).
    """
    # 권한 검사용 동기 DB 읽기는 한 번의 스레드풀 hop으로 묶는다. 레코드는 외부 정리가
    # 끝날 때까지(재시도 대비) PG에 유지한다.
    video, channel = await run_in_threadpool(_load_video_and_channel, session, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")
    if channel is None or channel.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="삭제 권한이 없습니다.")

    await delete_video_storage(session, video)

    # 삭제된 영상이 캐시된 피드에 깨진 썸네일 카드로 남지 않도록 즉시 무효화한다.
    # 개인화 캐시는 id 리스트라 _serve_ranked_page가 삭제된 id를 건너뛰지만, 페이지가 한 칸씩
    # 비는 걸 막으려 전체를 비운다(삭제는 드물다).
    _feed_cache.clear()
    _personalized_cache.clear()


async def delete_video_storage(session: Session, video) -> None:
    """한 영상의 저장소 간 정리(MinIO → MongoDB → PostgreSQL)를 수행한다.

    권한 검사는 호출자 책임 — delete_video_owned(소유자 검사 후)와
    services.account.delete_account(본인 계정 전체 정리)가 공유한다.
    """
    video_id = video.id
    try:
        await run_in_threadpool(video_data.delete_video_objects, video_id)
    except Exception:
        log.exception("영상 삭제 실패 [MinIO] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (MinIO)")

    try:
        await video_data.delete_video_documents(video_id)
    except Exception:
        log.exception("영상 삭제 실패 [MongoDB] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (MongoDB)")

    try:
        await run_in_threadpool(video_data.delete_video_rows, session, video)
    except VideoDeletionError:
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (PostgreSQL)")


def _load_video_and_channel(session: Session, video_id: str):
    """삭제 권한 검사에 필요한 video·channel을 함께 조회한다(동기 — 스레드풀에서 호출)."""
    video = video_data.get_video_by_id(session, video_id)
    if video is None:
        return None, None
    channel = channel_data.get_channel_by_id(session, video.channel_id)
    return video, channel
