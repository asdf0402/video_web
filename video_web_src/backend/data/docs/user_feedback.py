from datetime import datetime, timezone

from pydantic import BaseModel, Field


class UserFeedbackDocument(BaseModel):
    """MongoDB `user_feedback` 컬렉션 — 유저의 영상별 피드백 신호.

    (user_id, video_id)당 한 문서이며, 추천 프로필(recommend_table) 가중치 산정에
    쓰일 신호를 담는다. 아직 읽기/쓰기 로직이 없어 필드 형태는 잠정(provisional)이다.
    kind는 명시 피드백 종류(예: "like" / "dislike" / "not_interested").
    """

    user_id: str
    video_id: str
    kind: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
