from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse

from .paths import FRONTEND_DIR
from ..model import PlaylistCreateForm
from ..model import PlaylistDetailOut, PlaylistListOut, PlaylistOut, PlaylistVideoStateOut
from ..services import auth
from ..services import playlist as playlist_service
from ..data.database_init import SessionDep

router = APIRouter()


@router.post("/playlist", status_code=201, response_model=PlaylistOut)
def create_playlist(
    form: PlaylistCreateForm,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return playlist_service.create_playlist(session, current_user, form)


@router.get("/playlists", response_model=PlaylistListOut)
def get_my_playlists(
    session: SessionDep,
    video: str | None = None,
    current_user=Depends(auth.get_current_user),
):
    # video 쿼리 파라미터(플레이어 저장 모달)가 있으면 항목별 contains_video를 채워 내려준다.
    return playlist_service.get_my_playlists(session, current_user, video)


# Accept 헤더로 분기(JSON 데이터 / playlist.html) — channel/video 상세와 동일한 단일
# 엔드포인트 패턴. Response 인스턴스(FileResponse)는 response_model 검증을 건너뛴다.
@router.get("/playlist/{playlist_id}", response_model=PlaylistDetailOut)
def get_playlist(
    playlist_id: int,
    request: Request,
    session: SessionDep,
    current_user=Depends(auth.get_current_user_optional),
):
    if "application/json" in request.headers.get("accept", ""):
        return playlist_service.get_playlist_detail(session, playlist_id, current_user)

    return FileResponse(FRONTEND_DIR / "playlist.html")


@router.delete("/playlist/{playlist_id}", status_code=204)
def delete_playlist(
    playlist_id: int,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    playlist_service.delete_playlist_owned(session, playlist_id, current_user)
    return Response(status_code=204)


@router.post("/playlist/{playlist_id}/video/{video_id}", response_model=PlaylistVideoStateOut)
def add_playlist_video(
    playlist_id: int,
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return playlist_service.set_playlist_video(session, playlist_id, video_id, current_user, True)


@router.delete("/playlist/{playlist_id}/video/{video_id}", response_model=PlaylistVideoStateOut)
def remove_playlist_video(
    playlist_id: int,
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return playlist_service.set_playlist_video(session, playlist_id, video_id, current_user, False)
