from fastapi import APIRouter, BackgroundTasks, Cookie, Request, Response

from ..limiter import limiter, LOGIN_RATE_LIMIT, SIGNIN_RATE_LIMIT, REFRESH_RATE_LIMIT
from ..model import UserLogin, UserSignup
from ..model import MeOut
from ..services import auth
from ..data.postgresql_init import SessionDep
from ..data import minio_logic as minio, postgresql_logic as postgresql

router = APIRouter()


@router.post("/login")
@limiter.limit(LOGIN_RATE_LIMIT)
def login_account(request: Request, user: UserLogin, session: SessionDep, response: Response):
    return auth.login(session, user, response)


@router.post("/refresh")
@limiter.limit(REFRESH_RATE_LIMIT)
def refresh(request: Request, response: Response, refresh_token: str | None = Cookie(default=None)):
    return auth.refresh_access_token(refresh_token, response)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token", path="/refresh")
    return {"message": "로그아웃 성공"}


@router.post("/sign-in")
@limiter.limit(SIGNIN_RATE_LIMIT)
def create_user(request: Request, user: UserSignup, session: SessionDep, background_tasks: BackgroundTasks):
    return auth.register_user(session, user, background_tasks)


@router.get("/me", response_model=MeOut)
def get_me(session: SessionDep, token: str = Cookie(None, alias="access_token")):
    current_user = auth.get_current_user(session, token)
    avatar = minio.get_presigned_url(current_user.avatar_url) if current_user.avatar_url else None
    channel = postgresql.get_channel_by_owner_id(session, current_user.id)
    return {
        "username": current_user.id,
        "email": current_user.email,
        "name": current_user.name,
        "avatar_url": avatar,
        "channel_id": channel.id if channel else None,
    }
