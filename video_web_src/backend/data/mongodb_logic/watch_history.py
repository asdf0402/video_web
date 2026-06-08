from datetime import datetime, timezone

from ..mongodb_init import get_database


async def upsert_watch_history(user_id: str, video_id: str, position_sec: int | None = None) -> None:
    """시청기록을 (user_id, video_id)당 한 문서로 upsert 한다.

    watched_at은 항상 최신으로 갱신(최근 본 영상 정렬용). position_sec이 주어지면
    재생 위치도 갱신하고, 주어지지 않으면 위치는 건드리지 않는다 — 영상 페이지를 여는
    것만으로 저장된 이어보기 위치가 0으로 덮어써지지 않게 하기 위함.
    """
    now = datetime.now(timezone.utc)
    update: dict = {
        "$set": {"watched_at": now},
        "$setOnInsert": {"created_at": now, "position_sec": 0},
    }
    if position_sec is not None:
        update["$set"]["position_sec"] = position_sec
        # 신규 삽입 시 $set과 $setOnInsert가 같은 필드를 동시에 건드릴 수 없으므로 제거.
        update["$setOnInsert"].pop("position_sec", None)

    db = get_database()
    await db.watch_history.update_one(
        {"user_id": user_id, "video_id": video_id}, update, upsert=True
    )


async def get_position(user_id: str, video_id: str) -> int:
    """저장된 재생 위치(초)를 반환한다. 기록이 없으면 0(이어보기 없음)."""
    db = get_database()
    doc = await db.watch_history.find_one({"user_id": user_id, "video_id": video_id})
    return int(doc.get("position_sec", 0)) if doc else 0


async def get_recent_history(user_id: str, limit: int = 50) -> list[dict]:
    """한 유저의 시청기록을 최근 본 순으로 반환한다."""
    db = get_database()
    cursor = db.watch_history.find({"user_id": user_id}).sort("watched_at", -1).limit(limit)
    return await cursor.to_list(length=limit)
