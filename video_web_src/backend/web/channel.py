import json as json_module
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import HTMLResponse

from .paths import FRONTEND_DIR
from ..model import VideoUploadForm, ChannelCreateForm
from ..services import auth
from ..services import channel as channel_service
from ..services import upload as video_service
from ..data.postgresql_init import SessionDep

router = APIRouter()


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
        .replace("", "\\u2028")
        .replace("", "\\u2029")
    )
    script = f"<script>window.__CHANNEL_DATA__ = {payload};</script>"
    html = html.replace('</head>', script + '\n</head>')
    return HTMLResponse(html)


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
