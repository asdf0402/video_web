from sqlmodel import Session, col, select

from ..recommend_system.core.config import DEFAULT_CATEGORIES, DEFAULT_CATEGORY
from .tables.category import Category

# DEFAULT_CATEGORIES(=가중치 벡터의 정규 순서)는 recommend_system.core.config가 단일 소스다.
# 학습(training/)·서빙·시드가 같은 순서를 공유하도록 여기서는 import만 한다.


def seed_categories(session: Session) -> int:
    """기본 카테고리를 멱등하게 시드한다.

    이미 존재하는 이름은 건너뛰므로 서버 재시작마다 안전하게 호출할 수 있다.
    새로 추가한 카테고리 수를 반환한다.
    """
    existing = set(session.exec(select(Category.name)).all())
    new_names = [name for name in DEFAULT_CATEGORIES if name not in existing]
    if not new_names:
        return 0
    session.add_all([Category(name=name) for name in new_names])
    session.commit()
    return len(new_names)


def get_categories(session: Session) -> list[Category]:
    """전체 카테고리 목록(id 순) — 홈 카테고리 칩 바 렌더용."""
    return session.exec(select(Category).order_by(col(Category.id))).all()


def get_or_create_default_category(session: Session, name: str = DEFAULT_CATEGORY) -> Category:
    category = session.exec(select(Category).where(Category.name == name)).first()
    if category is None:
        category = Category(name=name)
        session.add(category)
        session.flush()
    return category


def category_index_by_id(session: Session) -> dict[int, int]:
    """Category.id → 정규 인덱스(DEFAULT_CATEGORIES 내 위치) 매핑.

    Category.id는 시드 순서(autoincrement)라 우연히 인덱스와 같을 수 있으나 의존하지 않고
    이름으로 매핑한다. 미지/2차 카테고리는 '미분류' 인덱스로 보낸다.
    """
    name_to_idx = {name: i for i, name in enumerate(DEFAULT_CATEGORIES)}
    unclassified = name_to_idx[DEFAULT_CATEGORY]
    rows = session.exec(select(Category.id, Category.name)).all()
    return {cid: name_to_idx.get(name, unclassified) for cid, name in rows}
