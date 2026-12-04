from fastapi import APIRouter, Depends, Request

from ..data.database_init import SessionDep
from ..limiter import limiter, CATEGORY_WEIGHTS_RATE_LIMIT
from ..model import CategoryWeightsForm, CategoryWeightsOut
from ..services import auth
from ..services import recommend as recommend_service
from ..services import video as video_service

router = APIRouter()


@router.get("/me/category-weights", response_model=CategoryWeightsOut)
def get_my_category_weights(
    session: SessionDep,
    current_user=Depends(auth.get_current_user_optional),
):
    # 비로그인은 균등 기본값을 내려줘 UI가 렌더되게 한다(저장은 로그인 필요).
    return recommend_service.get_weights_payload(session, current_user)


@router.put("/me/category-weights", response_model=CategoryWeightsOut)
@limiter.limit(CATEGORY_WEIGHTS_RATE_LIMIT)
async def update_my_category_weights(
    request: Request,
    form: CategoryWeightsForm,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    # 가중치를 저장한 뒤, 새 가중치로 개인화 피드를 동기 재계산해 캐시에 채운다(warm).
    # 응답이 돌아올 때 캐시가 준비돼 있어 다음 홈 피드가 즉시 개인화·고속으로 뜬다.
    # 재계산 동안 요청이 대기하므로 프런트는 "재조정 중" 문구를 띄운다.
    payload = recommend_service.update_weights_payload(session, current_user.id, form.weights)
    await video_service.refresh_personalized_feed(current_user.id)
    return payload
