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
from .web import router as web_router
from pathlib import Path
from sqlmodel import Session
from .data.database_init import (
    create_db_and_tables,
    create_indexes,
    ensure_bucket,
    postgresql_engine,
)
from .data import category as category_data
from .data.exceptions import ChannelAlreadyExists, UserAlreadyExists
from .services.upload import reap_stuck_processing_videos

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
    "current_password": "현재 비밀번호",
    "new_password": "새 비밀번호",
    "new_email": "이메일",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    # 추천 시스템용 기본 카테고리를 멱등하게 시드한다(이미 있으면 건너뜀).
    with Session(postgresql_engine) as session:
        added = category_data.seed_categories(session)
        if added:
            log.info("기본 카테고리 %d개를 시드했습니다.", added)
    await create_indexes()
    ensure_bucket()
    # 워커 재시작으로 멈춘 처리중 영상을 회수한다(BackgroundTasks는 재시작을 넘기지 못함).
    reap_stuck_processing_videos()
    yield


app = FastAPI(lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(UserAlreadyExists)
async def user_already_exists_handler(request: Request, exc: UserAlreadyExists):
    detail = FIELD_CONFLICT_MESSAGES.get(exc.field, "이미 존재하는 사용자입니다.")
    return JSONResponse(status_code=409, content={"detail": detail})


@app.exception_handler(ChannelAlreadyExists)
async def channel_already_exists_handler(request: Request, exc: ChannelAlreadyExists):
    return JSONResponse(status_code=409, content={"detail": "이미 채널이 있습니다."})


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    # loc 형식: ("body", "email") 처럼 첫 항목이 위치, 마지막 항목이 필드명.
    # 요청 본문(body) 검증 실패만 사용자용 메시지로 변환하고,
    # 쿼리/경로 파라미터 오류는 일반 메시지를 유지한다.
    fields = []
    for err in exc.errors():
        loc = err.get("loc") or ()
        if len(loc) > 1 and loc[0] == "body" and loc[-1] not in fields:
            fields.append(loc[-1])
    if not fields:
        return JSONResponse(
            status_code=422,
            content={"detail": "잘못된 요청입니다."},
        )
    labels = ", ".join(FIELD_LABELS.get(f, "입력값") for f in fields)
    return JSONResponse(
        status_code=422,
        content={"detail": f"{labels} 형식이 올바르지 않습니다."},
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
