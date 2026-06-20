import logging
from datetime import datetime, timezone

from pydantic import ValidationError

from .docs import WatchHistoryDocument
from .database_init.mongodb import get_database

log = logging.getLogger(__name__)

# upsert 필터 키 — 이 값들은 $setOnInsert에 중복으로 넣지 않는다(쿼리 동등 조건이 이미 설정).
_FILTER_KEYS = ("user_id", "video_id")


async def upsert_watch_history(
    user_id: str,
    video_id: str,
    position_sec: int | None = None,
    channel_id: str | None = None,
    category_id: int | None = None,
    duration_sec: int | None = None,
) -> None:
    """시청기록을 (user_id, video_id)당 한 문서로 upsert 한다.

    문서의 필드/기본값은 WatchHistoryDocument가 정의한다. 그 문서 형태에서 $set/$setOnInsert를
    파생한다: watched_at은 항상 갱신(최근 본 영상 정렬용), position_sec은 주어졌을 때만 갱신한다
    — 영상 페이지를 여는 것만으로 저장된 이어보기 위치가 0으로 덮어써지지 않게 하기 위함.
    추천 메타(channel_id/category_id/duration_sec)는 주어졌을 때 $set으로 갱신한다 — 안정적인
    값이라 반복 set이 무해하고, 필드 없는 레거시 문서를 다음 시청 때 점진적으로 백필한다.
    나머지(created_at, 그리고 position 미지정 시 position_sec=0)는 최초 삽입시에만 넣는다.
    """
    now = datetime.now(timezone.utc)
    doc = WatchHistoryDocument(
        user_id=user_id,
        video_id=video_id,
        watched_at=now,
        created_at=now,
        position_sec=position_sec or 0,
        channel_id=channel_id,
        category_id=category_id,
        duration_sec=duration_sec or 0,
    ).model_dump()

    set_fields = {"watched_at": doc["watched_at"]}
    if position_sec is not None:
        set_fields["position_sec"] = doc["position_sec"]
    for field, value in (("channel_id", channel_id), ("category_id", category_id),
                         ("duration_sec", duration_sec)):
        if value is not None:
            set_fields[field] = doc[field]
    # 최초 삽입시에만 넣을 필드: 필터 키와 이미 $set에 들어간 키는 제외.
    set_on_insert = {
        k: v for k, v in doc.items() if k not in _FILTER_KEYS and k not in set_fields
    }

    db = get_database()
    await db.watch_history.update_one(
        {"user_id": user_id, "video_id": video_id},
        {"$set": set_fields, "$setOnInsert": set_on_insert},
        upsert=True,
    )


async def get_position(user_id: str, video_id: str) -> int:
    """저장된 재생 위치(초)를 반환한다. 기록이 없거나 문서가 손상됐으면 0(이어보기 없음)."""
    db = get_database()
    doc = await db.watch_history.find_one({"user_id": user_id, "video_id": video_id})
    if not doc:
        return 0
    try:
        return WatchHistoryDocument(**doc).position_sec
    except ValidationError:
        log.warning("malformed watch_history doc (user=%s, video=%s)", user_id, video_id)
        return 0


async def get_recent_history(user_id: str, limit: int = 50) -> list[dict]:
    """한 유저의 시청기록을 최근 본 순으로 반환한다(문서를 모델로 검증·정규화).

    필수 필드가 빠진 레거시/손상 문서는 경고만 남기고 건너뛴다 — 문서 하나 때문에
    시청기록 조회 전체가 실패하지 않게 하기 위함."""
    db = get_database()
    cursor = db.watch_history.find({"user_id": user_id}).sort("watched_at", -1).limit(limit)
    docs = await cursor.to_list(length=limit)
    items: list[dict] = []
    for doc in docs:
        try:
            items.append(WatchHistoryDocument(**doc).model_dump())
        except ValidationError:
            log.warning("skipping malformed watch_history doc (user=%s, _id=%s)", user_id, doc.get("_id"))
    return items
