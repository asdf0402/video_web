from fastapi import APIRouter, Cookie, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pathlib import Path
from ..limiter import limiter
from ..model import UserLogin, UserSignup
from ..services import auth
from ..services.auth import get_current_user, ACCESS_TOKEN_EXPIRE_MINUTES
from ..data.postgresql_init import SessionDep

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

router = APIRouter()

#-----------------------get html--------------------#
@router.get("/")
async def get_home():
    return FileResponse(FRONTEND_DIR / "index.html")


@router.get("/channel")
async def get_channel(id: str = Query(default="")):
    return FileResponse(FRONTEND_DIR / "channel.html")


@router.post("/channel/upload", status_code=202)
async def upload_video(
    file: UploadFile = File(...),
    title: str = Form(...),
    description: str = Form(default=""),
    visibility: str = Form(default="public"),
    channel: str = Form(default=""),
    thumbnail: UploadFile | None = File(default=None),
    current_user=Depends(get_current_user),
):
    # TODO: 업로드된 파일을 스토리지(MinIO)에 저장하고 동영상 DB 레코드를 생성한다.
    return {
        "message": "업로드 요청을 받았습니다.",
        "title": title,
        "filename": file.filename,
        "visibility": visibility,
        "channel": channel,
    }


@router.get("/player")
async def get_player(v: str = Query(default="")):
    return FileResponse(FRONTEND_DIR / "player.html")


@router.get("/setting")
async def get_setting():
    return FileResponse(FRONTEND_DIR / "setting.html")


@router.get("/login-page")
async def get_login():
    return FileResponse(FRONTEND_DIR / "login.html")

#-------------------로그인 및 회원가입---------------#
@router.post("/login")
@limiter.limit("10/minute")
async def login_account(request: Request, user: UserLogin, session: SessionDep, response: Response):
    return auth.login(session, user, response)


@router.post("/refresh")
async def refresh(response: Response, refresh_token: str | None = Cookie(default=None)):
    return auth.refresh_access_token(refresh_token, response)


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token", path="/refresh")
    return {"message": "로그아웃 성공"}


@router.post("/sign-in")
async def create_user(user: UserSignup, session: SessionDep):
    return auth.register_user(session, user)


@router.get("/me")
async def get_me(current_user=Depends(get_current_user)):
    return {"username": current_user.id, "email": current_user.email, "name": current_user.name}
