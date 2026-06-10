from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class RecommendProfile(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="user.id")
    name: str
    is_active: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CategoryWeight(SQLModel, table=True):
    profile_id: int = Field(foreign_key="recommendprofile.id", primary_key=True)
    category_id: int = Field(foreign_key="category.id", primary_key=True)
    weight: float = 1.0
