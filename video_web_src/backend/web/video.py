from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import Response

from ..services import auth
from ..services import video as video_service
from ..data.postgresql_init import SessionDep
from ..data import postgresql_logic as postgresql

router = APIRouter()


@router.get("/videos")
def get_videos(session: SessionDep, page: int = 1):
    return video_service.get_videos_feed(session, page)


@router.get("/video/{video_id}")
def get_video_playback(
    video_id: str,
    session: SessionDep,
    background_tasks: BackgroundTasks,
    current_user=Depends(auth.get_current_user_optional),
):
    data = video_service.get_playback_data(session, video_id, current_user)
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
    await video_service.delete_video_owned(session, video_id, current_user)
    return Response(status_code=204)


@router.post("/video/{video_id}/like")
def like_video(
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return video_service.set_video_like(session, video_id, current_user, True)


@router.delete("/video/{video_id}/like")
def unlike_video(
    video_id: str,
    session: SessionDep,
    current_user=Depends(auth.get_current_user),
):
    return video_service.set_video_like(session, video_id, current_user, False)
