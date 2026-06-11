from fastapi import APIRouter, BackgroundTasks, Cookie, Request, Response

from ..limiter import limiter, LOGIN_RATE_LIMIT, SIGNIN_RATE_LIMIT, REFRESH_RATE_LIMIT
from ..model import UserLogin, UserSignup
from ..model import MeOut
from ..services import auth
from ..data.database_init import SessionDep
from ..data import channel as channel_data, objects

router = APIRouter()


@router.post("/login")
@limiter.limit(LOGIN_RATE_LIMIT)
def login_account(request: Request, user: UserLogin, session: SessionDep, response: Response):
    return auth.login(session, user, response)


@router.post("/refresh")
@limiter.limit(REFRESH_RATE_LIMIT)
def refresh(
    request: Request,
    response: Response,
    session: SessionDep,
    refresh_token: str | None = Cookie(default=None),
):
    return auth.refresh_access_token(session, refresh_token, response)


@router.post("/logout")
def logout(
    response: Response,
    session: SessionDep,
    access_token: str | None = Cookie(default=None),
):
    # 쿠키 삭제 + 서버측 refresh 세션 폐기(access 토큰의 sid 기준, best-effort).
    return auth.logout(session, access_token, response)


@router.post("/sign-in")
@limiter.limit(SIGNIN_RATE_LIMIT)
def create_user(request: Request, user: UserSignup, session: SessionDep, background_tasks: BackgroundTasks):
    return auth.register_user(session, user, background_tasks)


@router.get("/me", response_model=MeOut)
def get_me(session: SessionDep, token: str = Cookie(None, alias="access_token")):
    current_user = auth.get_current_user(session, token)
    avatar = objects.get_presigned_url(current_user.avatar_url) if current_user.avatar_url else None
    channel = channel_data.get_channel_by_owner_id(session, current_user.id)
    return {
        "username": current_user.id,
        "email": current_user.email,
        "name": current_user.name,
        "avatar_url": avatar,
        "channel_id": channel.id if channel else None,
    }
