from fastapi import APIRouter, Query
from fastapi.responses import FileResponse

from .paths import FRONTEND_DIR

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
