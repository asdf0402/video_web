from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from .config import FRONTEND_DIR
from .routes.endpoint import router as web_router

app = FastAPI()

app.include_router(web_router)
# CSS/JS/media assets are served under /static/; HTML pages are routed explicitly above.
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
