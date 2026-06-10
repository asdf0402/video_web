from datetime import datetime, timezone

from pydantic import BaseModel, Field


class CommentDocument(BaseModel):
    """MongoDB `comments` 컬렉션의 한 댓글 문서 스키마.

    created_at은 default_factory로 둬야 한다 — 기본값 자리에 datetime.now(...)를 직접
    쓰면 클래스 정의(import) 시점에 한 번만 평가돼 모든 댓글이 같은 시각을 갖게 된다.
    시각은 코드베이스 컨벤션(watch_history)에 맞춰 timezone-aware UTC로 저장한다.
    """

    video_id: str
    user_id: str
    text: str
    likes: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
