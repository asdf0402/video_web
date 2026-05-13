from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from .limiter import limiter
from .web.endpoint import router as web_router
from pathlib import Path
from .data.database_init import create_db_and_tables

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield

app = FastAPI(lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.include_router(web_router)
# CSS/JS/media assets are served under /static/; HTML pages are routed explicitly above.
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
