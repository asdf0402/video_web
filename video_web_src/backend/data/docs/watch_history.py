from datetime import datetime

from pydantic import BaseModel, ConfigDict


class WatchHistoryDocument(BaseModel):
    """MongoDB `watch_history` 컬렉션의 (user_id, video_id)당 한 문서 스키마.

    쓰기는 단순 insert가 아니라 upsert($set/$setOnInsert)지만, 문서의 필드와 기본값
    (position_sec 등)은 이 모델이 단일 출처로 정의한다 — upsert_watch_history가 이 모델로
    문서 형태를 만든 뒤 $set/$setOnInsert로 나눈다. 읽기(get_position/get_recent_history)는
    조회한 문서를 이 모델로 검증·정규화한다.

    extra="ignore": 읽기 검증 시 Mongo가 붙이는 `_id` 등 모델에 없는 필드를 무시한다.
    """

    model_config = ConfigDict(extra="ignore")

    user_id: str
    video_id: str
    watched_at: datetime
    created_at: datetime
    position_sec: int = 0
    # 추천 학습/서빙용 영상 메타(영상을 연 시점에 채워진다). 레거시 문서 호환 위해 Optional.
    channel_id: str | None = None
    category_id: int | None = None
    duration_sec: int = 0
