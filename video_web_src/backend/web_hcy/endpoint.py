from fastapi import APIRouter
from fastapi.responses import FileResponse, StreamingResponse
from pathlib import Path
from ..service_hcy import service_logic as service

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

router = APIRouter()

@router.get("/")
async def get_home():
    return FileResponse(FRONTEND_DIR / "index.html")

@router.get("/player/{video_id}")
async def get_player(video_id: str):
    return FileResponse(FRONTEND_DIR / "player.html")

@router.get("/video/{video_id}", response_class=StreamingResponse)
async def get_video(video_id: str):
    return service.get_video(video_id)

@router.get("/setting")
async def get_setting():
    return FileResponse(FRONTEND_DIR / "setting.html")