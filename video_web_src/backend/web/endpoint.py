import json as json_module
from typing import Annotated
from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from pathlib import Path
from ..limiter import limiter, LOGIN_RATE_LIMIT, SIGNIN_RATE_LIMIT, REFRESH_RATE_LIMIT
from ..model import UserLogin, UserSignup, VideoUploadForm, ChannelCreateForm
from ..services import auth
from ..services import channel as channel_service
from ..services import upload as video_service
from ..services import service_logic
from ..data.postgresql_init import SessionDep
from ..data import minio_logic as minio, postgresql_logic as postgresql

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

router = APIRouter()

#-----------------------get html--------------------#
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

#-------------------로그인 및 회원가입---------------#
@router.post("/login")
@limiter.limit(LOGIN_RATE_LIMIT)
def login_account(request: Request, user: UserLogin, session: SessionDep, response: Response):
    return auth.login(session, user, response)


@router.post("/refresh")
@limiter.limit(REFRESH_RATE_LIMIT)
def refresh(request: Request, response: Response, refresh_token: str | None = Cookie(default=None)):
    return auth.refresh_access_token(refresh_token, response)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token", path="/refresh")
    return {"message": "로그아웃 성공"}


@router.post("/sign-in")
@limiter.limit(SIGNIN_RATE_LIMIT)
def create_user(request: Request, user: UserSignup, session: SessionDep, background_tasks: BackgroundTasks):
    return auth.register_user(session, user, background_tasks)


@router.get("/me")
def get_me(session: SessionDep, token: str = Cookie(None, alias="access_token")):
    current_user = auth.get_current_user(session, token)
    avatar = minio.get_presigned_url(current_user.avatar_url) if current_user.avatar_url else None
    channel = postgresql.get_channel_by_owner_id(session, current_user.id)
    return {
        "username": current_user.id,
        "email": current_user.email,
        "name": current_user.name,
        "avatar_url": avatar,
        "channel_id": channel.id if channel else None,
    }



#-----------------------채널--------------------#

@router.post("/channel", status_code=201)
def create_channel(
    form: Annotated[ChannelCreateForm, Depends()],
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return channel_service.create_channel(session, current_user, form)


@router.get("/channel/{channel_id}")
def get_channel(
    channel_id: str,
    request: Request,
    session: SessionDep,
    page: int = 1,
    current_user=Depends(auth.get_current_user_optional),
):
    data = channel_service.get_channel_data(session, channel_id, page, current_user)

    if "application/json" in request.headers.get("accept", ""):
        return data

    html = (FRONTEND_DIR / "channel.html").read_text()
    # json.dumps는 </, U+2028/U+2029를 이스케이프하지 않으므로 인라인 <script> 컨텍스트를
    # 탈출하는 저장형 XSS가 가능하다. 끼워 넣기 전에 스크립트 탈출 시퀀스를 무력화한다.
    payload = (
        json_module.dumps(data, default=str)
        .replace("</", "<\\/")
        .replace(" ", "\\u2028")
        .replace(" ", "\\u2029")
    )
    script = f"<script>window.__CHANNEL_DATA__ = {payload};</script>"
    html = html.replace('</head>', script + '\n</head>')
    return HTMLResponse(html)


@router.get("/videos")
def get_videos(session: SessionDep, page: int = 1):
    videos, channel_names, total = postgresql.get_public_videos_page(session, page)
    return {
        "videos": [
            {
                "id": v.id,
                "title": v.title,
                "channel_id": v.channel_id,
                "channel_name": channel_names.get(v.channel_id, ""),
                "thumbnail_url": minio.get_presigned_url(v.thumbnail_key) if v.thumbnail_key else None,
                "views": v.view_count,
            }
            for v in videos
        ],
        "total": total,
        "page": page,
    }


@router.get("/video/{video_id}")
def get_video_playback(
    video_id: str,
    session: SessionDep,
    background_tasks: BackgroundTasks,
    current_user=Depends(auth.get_current_user_optional),
):
    data = service_logic.get_playback_data(session, video_id, current_user)
    # 조회수 증가는 응답 경로에서 분리해 원자적 UPDATE로 집계한다.
    # (재생 가능한 ready 영상만 집계 — 처리중/실패 영상은 제외)
    if data.get("status") == "ready":
        background_tasks.add_task(postgresql.increment_view_count, video_id)
    return data


@router.delete("/video/{video_id}", status_code=204)
async def delete_video(
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    # MongoDB 정리(await)를 포함하므로 이 라우트는 async로 둔다.
    await service_logic.delete_video_owned(session, video_id, current_user)
    return Response(status_code=204)


#-----------------------비디오 업로드--------------------#

@router.post("/channel/upload", status_code=202)
def upload_video(
    request: Request,
    form: Annotated[VideoUploadForm, Depends()],
    session: SessionDep,
    background_tasks: BackgroundTasks,
    current_user=Depends(auth.get_current_user),
):
    # 동기(def) 라우트 → FastAPI가 스레드풀에서 실행하므로, 원본의 동기 MinIO 저장도
    # 이벤트 루프를 막지 않는다. 트랜스코딩은 응답 후 백그라운드에서 수행한다.
    cl = request.headers.get("content-length")
    content_length = int(cl) if cl and cl.isdigit() else None
    result = video_service.create_video_upload(session, current_user, form, content_length)
    background_tasks.add_task(video_service.process_video, result["id"])
    return result