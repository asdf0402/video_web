from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import FileResponse, Response

from .paths import FRONTEND_DIR
from ..model import CommentCreateForm, WatchProgressForm
from ..model import (
    CommentListOut,
    CommentOut,
    FeedOut,
    HistoryListOut,
    LikeStateOut,
    PlaybackOut,
)
from ..services import auth
from ..services import video as video_service
from ..data.database_init import SessionDep
from ..data import video as video_data

router = APIRouter()


@router.get("/videos", response_model=FeedOut)
def get_videos(
    session: SessionDep,
    page: int = 1,
    current_user=Depends(auth.get_current_user_optional),
):
    # 로그인 + 추천 모델이 있으면 개인화, 아니면 최신순 글로벌 피드(서비스가 분기).
    return video_service.get_videos_feed(session, page, current_user)


# Accept 헤더로 분기해 HTML(FileResponse) 또는 재생 JSON을 돌려준다. FastAPI는 Response
# 인스턴스를 반환하면 response_model을 건너뛰므로, HTML 응답은 그대로 통과하고 JSON
# 응답만 PlaybackOut으로 검증된다.
@router.get("/video/{video_id}", response_model=PlaybackOut)
async def get_video_playback(
    video_id: str,
    request: Request,
    session: SessionDep,
    background_tasks: BackgroundTasks,
    current_user=Depends(auth.get_current_user_optional),
):
    # JSON 요청(player.js의 fetch)에는 재생 데이터를, 브라우저 내비게이션에는 플레이어
    # 페이지를 돌려준다. 데이터는 페이지가 로드된 뒤 player.js가 같은 경로로 fetch해 채운다.
    if "application/json" not in request.headers.get("accept", ""):
        return FileResponse(FRONTEND_DIR / "player.html")

    # 이어볼 위치(resume_position_sec)는 응답에 포함해 단일 요청으로 내려준다.
    data = await video_service.get_playback_with_resume(session, video_id, current_user)
    # 조회수·시청기록은 응답 경로에서 분리해 background로 집계한다(ready 영상만).
    if data.get("status") == "ready":
        background_tasks.add_task(video_data.increment_view_count, video_id)  # 로그인 무관 집계
        if current_user is not None:
            background_tasks.add_task(video_service.record_watch_history, current_user.id, video_id)
    return data


@router.post("/video/{video_id}/progress", status_code=204)
async def save_progress(
    video_id: str,
    form: WatchProgressForm,
    current_user=Depends(auth.get_current_user),
):
    await video_service.save_watch_progress(current_user.id, video_id, form.position_sec)
    return Response(status_code=204)


@router.get("/history", response_model=HistoryListOut)
async def get_history(
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return await video_service.get_watch_history(session, current_user.id)


@router.get("/video/{video_id}/comments", response_model=CommentListOut)
async def get_comments(
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user_optional),
):
    return await video_service.get_video_comments(session, video_id)


@router.post("/video/{video_id}/comments", status_code=201, response_model=CommentOut)
async def add_comment(
    video_id: str,
    form: CommentCreateForm,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return await video_service.add_video_comment(session, video_id, current_user.id, form.text)


@router.delete("/video/{video_id}/comments/{comment_id}", status_code=204)
async def delete_comment(
    video_id: str,
    comment_id: str,
    current_user=Depends(auth.get_current_user),
):
    await video_service.delete_video_comment(video_id, comment_id, current_user)
    return Response(status_code=204)


@router.delete("/video/{video_id}", status_code=204)
async def delete_video(
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    # MongoDB 정리(await)를 포함하므로 이 라우트는 async로 둔다.
    await video_service.delete_video_owned(session, video_id, current_user)
    return Response(status_code=204)


@router.post("/video/{video_id}/like", response_model=LikeStateOut)
def like_video(
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return video_service.set_video_like(session, video_id, current_user, True)


@router.delete("/video/{video_id}/like", response_model=LikeStateOut)
def unlike_video(
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return video_service.set_video_like(session, video_id, current_user, False)
