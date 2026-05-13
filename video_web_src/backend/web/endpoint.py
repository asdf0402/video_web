from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from pathlib import Path
from ..limiter import limiter
from ..model import user_login, user_signin
from ..services import auth as service
from ..services.auth import get_current_user, ACCESS_TOKEN_EXPIRE_MINUTES
from ..data import raw_data_logic as data
from ..data.database_init import SessionDep

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

router = APIRouter()


@router.get("/")
async def get_home():
    return FileResponse(FRONTEND_DIR / "index.html")


@router.get("/player")
async def get_player(v: str = Query(default="")):
    return FileResponse(FRONTEND_DIR / "player.html")


@router.get("/setting")
async def get_setting():
    return FileResponse(FRONTEND_DIR / "setting.html")


@router.get("/login-page")
async def get_login():
    return FileResponse(FRONTEND_DIR / "login.html")


@router.post("/login")
@limiter.limit("10/minute")
async def login_account(request: Request, user: user_login, session: SessionDep, response: Response):
    return service.config_account(session, user, response)


@router.post("/refresh")
async def refresh(response: Response, refresh_token: str | None = Cookie(default=None)):
    return service.refresh_access_token(refresh_token, response)


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token", path="/refresh")
    return {"message": "로그아웃 성공"}


@router.post("/sign-in")
async def create_user(user: user_signin, session: SessionDep):
    return data.create_user(session, user)


@router.get("/me")
async def get_me(current_user=Depends(get_current_user)):
    return {"username": current_user.id, "email": current_user.email, "name": current_user.name}
