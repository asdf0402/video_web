from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from .web_hcy.endpoint import router as web_router

app = FastAPI()

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app.include_router(web_router)
app.mount("/", StaticFiles(directory=FRONTEND_DIR), name="static")
