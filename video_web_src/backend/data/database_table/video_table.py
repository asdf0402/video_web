from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class Video(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    channel_id: int = Field(foreign_key="channel.id")
    category_id: int = Field(foreign_key="category.id")
    title: str
    minio_key: str
    description: str = ""
    visibility: str = "public"
    thumbnail_key: str | None = None
    duration_sec: int = 0
    view_count: int = 0
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
