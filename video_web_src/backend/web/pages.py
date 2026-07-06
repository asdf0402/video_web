from fastapi import APIRouter
from fastapi.responses import FileResponse

from .paths import FRONTEND_DIR

router = APIRouter()


@router.get("/")
async def get_home():
    return FileResponse(FRONTEND_DIR / "index.html")


@router.get("/setting")
async def get_setting():
    return FileResponse(FRONTEND_DIR / "setting.html")


@router.get("/library")
async def get_library():
    return FileResponse(FRONTEND_DIR / "library.html")


@router.get("/login-page")
async def get_login():
    return FileResponse(FRONTEND_DIR / "login.html")
