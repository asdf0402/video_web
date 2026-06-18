from fastapi import APIRouter, Depends

from ..data.database_init import SessionDep
from ..model import CategoryWeightsForm, CategoryWeightsOut
from ..services import auth
from ..services import recommend as recommend_service

router = APIRouter()


@router.get("/me/category-weights", response_model=CategoryWeightsOut)
def get_my_category_weights(
    session: SessionDep,
    current_user=Depends(auth.get_current_user_optional),
):
    # 비로그인은 균등 기본값을 내려줘 UI가 렌더되게 한다(저장은 로그인 필요).
    return recommend_service.get_weights_payload(session, current_user)


@router.put("/me/category-weights", response_model=CategoryWeightsOut)
def update_my_category_weights(
    form: CategoryWeightsForm,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return recommend_service.update_weights_payload(session, current_user.id, form.weights)
