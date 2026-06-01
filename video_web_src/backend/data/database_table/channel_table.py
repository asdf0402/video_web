import uuid
from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class Channel(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    owner_id: str = Field(foreign_key="user.id", unique=True)
    description: str = ""
    avatar_key: str | None = Field(default=None)
    subscribe_num: int = Field(default=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
