from fastapi import APIRouter, Depends, Request, Response

from ..limiter import (
    limiter,
    ACCOUNT_DELETE_RATE_LIMIT,
    EMAIL_CHANGE_RATE_LIMIT,
    PASSWORD_CHANGE_RATE_LIMIT,
)
from ..model import AccountDeleteForm, EmailChangeForm, PasswordChangeForm
from ..model import EmailChangeOut, MessageOut
from ..services import account as account_service, auth
from ..data.database_init import SessionDep

router = APIRouter()


@router.post("/me/password", response_model=MessageOut)
@limiter.limit(PASSWORD_CHANGE_RATE_LIMIT)
def change_password(
    request: Request,
    form: PasswordChangeForm,
    session: SessionDep,
    response: Response,
    current_user=Depends(auth.get_current_user),
):
    return account_service.change_password(session, current_user, form, response)


@router.post("/me/email", response_model=EmailChangeOut)
@limiter.limit(EMAIL_CHANGE_RATE_LIMIT)
def change_email(
    request: Request,
    form: EmailChangeForm,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return account_service.change_email(session, current_user, form)


# status_code=204 + None 반환: 주입된 response의 delete_cookie 헤더가 유지된다
# (새 Response 인스턴스를 반환하면 쿠키 삭제 헤더가 유실된다).
@router.delete("/me", status_code=204)
@limiter.limit(ACCOUNT_DELETE_RATE_LIMIT)
async def delete_me(
    request: Request,
    form: AccountDeleteForm,
    session: SessionDep,
    response: Response,
    current_user=Depends(auth.get_current_user),
):
    await account_service.delete_account(session, current_user, form, response)
