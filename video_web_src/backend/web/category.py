from fastapi import APIRouter

from ..model import CategoryListOut
from ..services import category as category_service
from ..data.database_init import SessionDep

router = APIRouter()


@router.get("/categories", response_model=CategoryListOut)
def get_categories(session: SessionDep):
    # 홈 카테고리 칩 바용 목록. 시드는 startup lifespan에서 이미 보장된다(main.py).
    return category_service.list_categories(session)
