from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class Subscription(SQLModel, table=True):
    user_id: str = Field(foreign_key="user.id", primary_key=True)
    channel_id: str = Field(foreign_key="channel.id", primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
