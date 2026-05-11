from fastapi import APIRouter, Query
from fastapi.responses import FileResponse
from pathlib import Path
from ..model import user_login, user_signin
from ..services import service_logic as service
from ..data import raw_data_logic as data
from ..data.database_init import SessionDep

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

router = APIRouter()


@router.get("/")
async def get_home():
    return FileResponse(FRONTEND_DIR / "index.html")


@router.get("/player")
async def get_player(v: str = Query(default="")):
    # video_id is passed as ?v=VIDEO_ID; player.html reads it from location.search
    return FileResponse(FRONTEND_DIR / "player.html")


@router.get("/setting")
async def get_setting():
    return FileResponse(FRONTEND_DIR / "setting.html")


# /video/{video_id}: streaming not yet implemented — disabled until service_logic is ready
# @router.get("/video/{video_id}")
# async def stream_video(video_id: str):
#     from ..services import service_logic as service
#     return service.get_video(video_id)


@router.get("/login-page")
async def get_login():
    return FileResponse(FRONTEND_DIR / "login.html")

@router.post("/login")
async def login_account(user: user_login, session: SessionDep):
    return service.config_account(session, user)

@router.post("/sign-in")
async def create_user(user: user_signin, session: SessionDep):
    return data.create_user(session, user)