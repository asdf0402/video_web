from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, RedirectResponse

from .paths import FRONTEND_DIR
from ..model import VideoUploadForm, ChannelCreateForm, ChannelUpdateForm
from ..model import (
    ChannelCreateOut,
    ChannelDetailOut,
    ChannelUpdateOut,
    PlaylistListOut,
    SubscriptionOut,
)
from ..limiter import limiter, UPLOAD_RATE_LIMIT
from ..services import auth
from ..services import channel as channel_service
from ..services import playlist as playlist_service
from ..services import upload as video_service
from ..data.database_init import SessionDep

router = APIRouter()


@router.post("/channel", status_code=201, response_model=ChannelCreateOut)
def create_channel(
    form: Annotated[ChannelCreateForm, Depends()],
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return channel_service.create_channel(session, current_user, form)


# Accept 헤더로 분기(JSON 데이터 / channel.html). Response 인스턴스(FileResponse)는
# response_model 검증을 건너뛰므로 HTML은 그대로 통과하고 JSON만 ChannelDetailOut으로 검증된다.
@router.get("/channel/{channel_id}", response_model=ChannelDetailOut)
def get_channel(
    channel_id: str,
    request: Request,
    session: SessionDep,
    # ge=1: 0/음수 page는 음수 OFFSET(SQL 오류 → 503)이 되므로 422로 선차단한다.
    page: int = Query(1, ge=1),
    current_user=Depends(auth.get_current_user_optional),
):
    # JSON 요청(channel.js의 fetch)에는 데이터를, 브라우저 내비게이션에는 빈 채널 페이지를
    # 돌려준다. 데이터는 채널 페이지가 로드된 뒤 channel.js가 같은 경로로 fetch해 채운다.
    if "application/json" in request.headers.get("accept", ""):
        return channel_service.get_channel_data(session, channel_id, page, current_user)

    return FileResponse(FRONTEND_DIR / "channel.html")


@router.patch("/channel/{channel_id}", response_model=ChannelUpdateOut)
def update_channel(
    channel_id: str,
    form: Annotated[ChannelUpdateForm, Depends()],
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    # 동기(def) 라우트 → 스레드풀 실행이라 동기 MinIO 업로드가 이벤트 루프를 막지 않는다.
    return channel_service.update_channel_owned(session, channel_id, current_user, form)


@router.get("/channel/{channel_id}/manage", include_in_schema=False)
def get_channel_manage_page(
    channel_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user_optional),
):
    """채널 관리 화면(HTML). 소유자만 접근한다 — 프런트에서 버튼을 숨기는 것만으로는
    URL 직접 입력을 막을 수 없으므로 소유권을 서버에서 확인하고 아니면 돌려보낸다.

    비로그인은 로그인 페이지로, 남의 채널이면 그 채널 페이지로 303을 준다(GET으로 따라오게).
    """
    verdict = channel_service.manage_access(session, channel_id, current_user)
    if verdict == "missing":
        raise HTTPException(status_code=404, detail="채널을 찾을 수 없습니다.")
    if verdict == "login":
        return RedirectResponse("/login-page", status_code=303)
    if verdict == "forbidden":
        return RedirectResponse(f"/channel/{channel_id}", status_code=303)
    return FileResponse(FRONTEND_DIR / "channel-manage.html")


@router.get("/channel/{channel_id}/playlists", response_model=PlaylistListOut)
def get_channel_playlists(
    channel_id: str,
    session: SessionDep,
):
    # 채널 페이지 재생목록 탭 — 소유자의 공개 재생목록만, 로그인 불필요.
    return playlist_service.get_channel_public_playlists(session, channel_id)


@router.post("/channel/{channel_id}/subscribe", response_model=SubscriptionOut)
def subscribe_channel(
    channel_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return channel_service.set_subscription(session, channel_id, current_user, True)


@router.delete("/channel/{channel_id}/subscribe", response_model=SubscriptionOut)
def unsubscribe_channel(
    channel_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return channel_service.set_subscription(session, channel_id, current_user, False)


#-----------------------비디오 업로드--------------------#

@router.post("/channel/upload", status_code=202)
@limiter.limit(UPLOAD_RATE_LIMIT)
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
    result = video_service.create_video_upload(session, current_user, form, content_length)     #/services/upload.py
    background_tasks.add_task(video_service.process_video, result["id"])    #/services/upload.py
    return result
