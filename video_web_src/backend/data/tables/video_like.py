from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class VideoLike(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("user_id", "video_id", name="uq_videolike_user_video"),
    )
    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="user.id")
    video_id: str = Field(foreign_key="video.id")
    is_like: bool
