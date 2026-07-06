from sqlmodel import Session

from ..data import category as category_data


def list_categories(session: Session) -> dict:
    """카테고리 목록을 CategoryListOut 형태의 dict로 반환한다(홈 칩 바용)."""
    return {
        "categories": [
            {"id": c.id, "name": c.name} for c in category_data.get_categories(session)
        ]
    }
