from datetime import datetime, timezone

from pydantic import BaseModel, Field


class ChannelPostDocument(BaseModel):
    """MongoDB `channel_posts` 컬렉션 — 채널 "게시판" 글 한 건.

    channel_id로 인덱싱된다(`database_init/mongodb.py`). 채널 게시판 탭(channel.html)은 아직
    UI만 있고 백엔드 로직이 없어 필드 형태는 잠정(provisional)이다. CommentDocument와
    같은 스타일로 작성자(user_id)·본문(text)·좋아요(likes)·작성시각을 둔다.
    """

    channel_id: str
    user_id: str
    text: str
    likes: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
