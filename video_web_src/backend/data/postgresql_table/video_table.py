import uuid
from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class Video(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    channel_id: str = Field(foreign_key="channel.id")
    category_id: int = Field(foreign_key="category.id")
    title: str
    minio_key: str
    description: str = ""
    visibility: str = "public"
    # 트랜스코딩 처리 상태: processing(접수/변환 중) / ready(재생 가능) / failed(변환 실패)
    status: str = Field(default="processing", index=True)
    thumbnail_key: str | None = None
    duration_sec: int = 0
    view_count: int = 0
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
