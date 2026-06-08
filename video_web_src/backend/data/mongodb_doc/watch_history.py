from datetime import datetime

from pydantic import BaseModel


class WatchHistoryDocument(BaseModel):
    """MongoDB `watch_history` 컬렉션의 (user_id, video_id)당 한 문서 스키마.

    실제 쓰기는 mongodb_logic/watch_history.py의 upsert($set/$setOnInsert)가 담당한다.
    단순 insert가 아니므로 이 모델로 대체하지 않고, 컬렉션 형태를 기록·검증하는
    용도로만 둔다(읽어온 문서를 검증하거나 기본값을 구성할 때 활용 가능).
    """

    user_id: str
    video_id: str
    watched_at: datetime
    created_at: datetime
    position_sec: int = 0
