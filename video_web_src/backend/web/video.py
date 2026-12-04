from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response

from .paths import FRONTEND_DIR
from ..model import CommentCreateForm, VideoUpdateForm, WatchProgressForm
from ..model import (
    CommentListOut,
    CommentOut,
    FeedOut,
    HistoryListOut,
    LikeStateOut,
    PlaybackOut,
    VideoUpdateOut,
)
from ..recommend_system.core import config as rec_config
from ..services import auth
from ..services import video as video_service
from ..data.database_init import SessionDep
from ..data import video as video_data
from ..data import watch_history as watch_history_data

router = APIRouter()


async def _recent_history(current_user):
    """로그인 유저의 최근 시청기록(개인화 쿼리 타워 입력)을 Mongo에서 await로 조회한다.

    추천 모델이 없으면(최신순 폴백) 시청기록이 쓰이지 않으므로 Mongo 접근을 건너뛴다.
    또 정렬 결과가 캐시되면(스크롤/페이지네이션) 재계산하지 않으니 시청기록도 필요 없어
    건너뛴다 — 캐시는 영상 클릭/가중치 변경 때만 무효화된다.
    video_service.get_recommender를 통해 판단해 테스트의 monkeypatch와 동일한 싱글턴을 본다.
    """
    if current_user is None or not video_service.get_recommender().available():
        return None
    if video_service.has_cached_personalized_feed(current_user.id):
        return None
    return await watch_history_data.get_recent_history(
        current_user.id, limit=rec_config.MAX_WATCH_HISTORY
    )


@router.get("/videos", response_model=FeedOut)
async def get_videos(
    session: SessionDep,
    # ge=1: 0/음수 page는 음수 OFFSET(SQL 오류)이나 잘못된 슬라이스(개인화 피드)가 되므로
    # 422로 선차단한다. category id도 1부터 시작하는 자동증가 PK.
    page: int = Query(1, ge=1),
    seed: str | None = None,
    category: int | None = Query(None, ge=1),
    current_user=Depends(auth.get_current_user_optional),
):
    # 로그인 시 시청기록(Mongo)은 event loop에서 await로 조회하고, 동기 DB/torch 작업은
    # 스레드풀로 오프로드한다. 로그인 + 추천 모델이 있으면 개인화, 아니면 최신순(서비스가 분기).
    # 정렬 결과가 캐시돼 있으면(페이지네이션) 재계산하지 않으므로 시청기록 조회도 건너뛴다.
    # seed는 개인화 피드의 새로고침별 셔플용 — 프런트가 첫 로드 때 정해 같은 세션의 모든
    # 페이지 요청에 동일하게 보낸다(무한스크롤 일관성). 새로고침하면 새 seed가 와 순서가 바뀐다.
    # category(칩 탐색)가 있으면 최신순 필터 경로만 타므로 시청기록 조회를 건너뛴다.
    watch_history = None if category is not None else await _recent_history(current_user)
    return await run_in_threadpool(
        video_service.get_videos_feed, session, page, current_user, watch_history, seed, category
    )


@router.get("/videos/subscriptions", response_model=FeedOut)
def get_subscription_feed(
    session: SessionDep,
    page: int = Query(1, ge=1),
    current_user=Depends(auth.get_current_user),
):
    return video_service.get_subscription_feed(session, current_user.id, page)


# Accept 헤더로 분기해 HTML(FileResponse) 또는 재생 JSON을 돌려준다. FastAPI는 Response
# 인스턴스를 반환하면 response_model을 건너뛰므로, HTML 응답은 그대로 통과하고 JSON
# 응답만 PlaybackOut으로 검증된다.
@router.get("/video/{video_id}", response_model=PlaybackOut)
async def get_video_playback(
    video_id: str,
    request: Request,
    session: SessionDep,
    background_tasks: BackgroundTasks,
    # count=0: 조회로 세지 않는 재조회 — 플레이어의 presigned URL 만료 복구
    # (refreshAndResume)와 처리상태 폴링(pollUntilReady)이 쓴다. 새 시청이 아니라
    # 같은 시청의 연장이므로 조회수 증가와 시청기록(추천 재계산) 둘 다 건너뛴다.
    count: int = Query(1),
    current_user=Depends(auth.get_current_user_optional),
):
    # JSON 요청(player.js의 fetch)에는 재생 데이터를, 브라우저 내비게이션에는 플레이어
    # 페이지를 돌려준다. 데이터는 페이지가 로드된 뒤 player.js가 같은 경로로 fetch해 채운다.
    if "application/json" not in request.headers.get("accept", ""):
        return FileResponse(FRONTEND_DIR / "player.html")

    # 이어볼 위치(resume_position_sec)는 응답에 포함해 단일 요청으로 내려준다.
    data = await video_service.get_playback_with_resume(session, video_id, current_user)
    # 조회수·시청기록은 응답 경로에서 분리해 background로 집계한다(ready 영상만).
    if data.get("status") == "ready" and count != 0:
        background_tasks.add_task(video_data.increment_view_count, video_id)  # 로그인 무관 집계
        if current_user is not None:
            # 재생 데이터에 이미 있는 영상 메타(채널/카테고리/길이)를 함께 기록(추가 쿼리 없음).
            background_tasks.add_task(
                video_service.record_watch_history, current_user.id, video_id,
                data.get("channel_id"), data.get("category_id"), data.get("duration_sec"),
            )
    return data


@router.post("/video/{video_id}/progress", status_code=204)
async def save_progress(
    video_id: str,
    form: WatchProgressForm,
    current_user=Depends(auth.get_current_user),
):
    await video_service.save_watch_progress(current_user.id, video_id, form.position_sec)
    return Response(status_code=204)


@router.get("/history", response_model=HistoryListOut)
async def get_history(
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return await video_service.get_watch_history(session, current_user.id)


@router.get("/video/{video_id}/comments", response_model=CommentListOut)
async def get_comments(
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user_optional),
):
    # 비공개/비ready 영상의 댓글 유출 방지 — 서비스가 시청 가능 여부를 검사한다.
    return await video_service.get_video_comments(session, video_id, current_user)


@router.post("/video/{video_id}/comments", status_code=201, response_model=CommentOut)
async def add_comment(
    video_id: str,
    form: CommentCreateForm,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return await video_service.add_video_comment(session, video_id, current_user, form.text)


@router.delete("/video/{video_id}/comments/{comment_id}", status_code=204)
async def delete_comment(
    video_id: str,
    comment_id: str,
    current_user=Depends(auth.get_current_user),
):
    await video_service.delete_video_comment(video_id, comment_id, current_user)
    return Response(status_code=204)


@router.patch("/video/{video_id}", response_model=VideoUpdateOut)
def update_video(
    video_id: str,
    form: VideoUpdateForm,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    # 동기(def) 라우트 → 스레드풀 실행. 소유자 검사·캐시 무효화는 서비스가 담당한다.
    return video_service.update_video_owned(session, video_id, current_user, form)


@router.delete("/video/{video_id}", status_code=204)
async def delete_video(
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    # MongoDB 정리(await)를 포함하므로 이 라우트는 async로 둔다.
    await video_service.delete_video_owned(session, video_id, current_user)
    return Response(status_code=204)


@router.post("/video/{video_id}/like", response_model=LikeStateOut)
def like_video(
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return video_service.set_video_like(session, video_id, current_user, True)


@router.delete("/video/{video_id}/like", response_model=LikeStateOut)
def unlike_video(
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return video_service.set_video_like(session, video_id, current_user, False)
