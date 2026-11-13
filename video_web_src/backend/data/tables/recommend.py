from datetime import datetime, timezone

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from ...recommend_system.core.config import ACTIVE_CATEGORY_COUNT, WEIGHT_DEFAULT


def _default_weights() -> list[int]:
    # 균등 기본값 → softmax가 균등분포라 재랭킹에 영향 없음(중립). 길이는 활성 카테고리 수와 단일 소스.
    return [WEIGHT_DEFAULT] * ACTIVE_CATEGORY_COUNT


class RecommendProfile(SQLModel, table=True):
    """유저별 추천 프로필. 카테고리 가중치를 정규 순서(DEFAULT_CATEGORIES)의 15-int 벡터로 보관한다.

    JSON 칼럼은 Postgres(jsonb/json)·SQLite(직렬화 TEXT) 모두 호환되므로 인메모리 SQLite
    테스트와 운영 DB가 동일하게 동작한다. (정규화 조인 테이블 CategoryWeight를 대체)
    """

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    name: str = "default"
    is_active: bool = True
    weights: list[int] = Field(default_factory=_default_weights, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
