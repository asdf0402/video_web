import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from .limiter import limiter
from .web.endpoint import router as web_router
from pathlib import Path
from .data.database_init import create_db_and_tables
from .data.exceptions import UserAlreadyExists

log = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

FIELD_CONFLICT_MESSAGES = {
    "username": "이미 존재하는 아이디입니다.",
    "email": "이미 사용 중인 이메일입니다.",
}

FIELD_LABELS = {
    "username": "아이디",
    "password": "비밀번호",
    "name": "이름",
    "email": "이메일",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(UserAlreadyExists)
async def user_already_exists_handler(request: Request, exc: UserAlreadyExists):
    detail = FIELD_CONFLICT_MESSAGES.get(exc.field, "이미 존재하는 사용자입니다.")
    return JSONResponse(status_code=409, content={"detail": detail})


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = first.get("loc") or ()
    # loc 형식: ("body", "email") 처럼 마지막 항목이 필드명.
    field = loc[-1] if loc else None
    label = FIELD_LABELS.get(field, "입력값")
    return JSONResponse(
        status_code=422,
        content={"detail": f"{label} 형식이 올바르지 않습니다."},
    )


@app.exception_handler(SQLAlchemyError)
async def db_error_handler(request: Request, exc: SQLAlchemyError):
    log.exception("DB error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=503,
        content={"detail": "일시적인 오류입니다. 잠시 후 다시 시도해 주세요."},
    )


app.include_router(web_router)
# CSS/JS/media assets are served under /static/; HTML pages are routed explicitly above.
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
