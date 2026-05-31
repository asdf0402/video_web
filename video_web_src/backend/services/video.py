import logging

from fastapi import HTTPException
from sqlmodel import Session

from ..data.database_table.video_table import Video
from ..data.minio_logic import (
    delete_video_objects,
    upload_thumbnail_object,
    upload_video_object,
)
from ..data.postgresql_logic import get_or_create_channel, get_or_create_default_category
from ..model import VideoUploadForm

log = logging.getLogger(__name__)

_ALLOWED_VISIBILITY = {"public", "unlisted", "private"}


def create_video_upload(session: Session, current_user, form: VideoUploadForm) -> dict:
    """업로드된 동영상을 MinIO에 저장하고 PostgreSQL 레코드를 생성한다(동기).

    채널/카테고리는 로그인 사용자 기준으로 자동 확보하고, MinIO 키는 video.id가 필요하므로
    먼저 flush로 id를 확보한 뒤 업로드한다. 저장 단계에서 실패하면 DB를 롤백하고 이미 올라간
    MinIO 객체를 정리해 일관성을 유지한다.
    """
    if not (form.file.content_type or "").startswith("video/"):
        raise HTTPException(status_code=400, detail="동영상 파일만 업로드할 수 있습니다.")

    visibility = form.visibility if form.visibility in _ALLOWED_VISIBILITY else "public"

    channel = get_or_create_channel(session, current_user.id, current_user.name)
    category = get_or_create_default_category(session)

    video = Video(
        channel_id=channel.id,
        category_id=category.id,
        title=form.title,
        minio_key="",
        description=form.description,
        visibility=visibility,
    )
    session.add(video)
    session.flush()  # video.id 확보 (MinIO 키 생성에 필요)
    video_id = video.id

    try:
        video.minio_key = upload_video_object(video_id, form.file)
        if form.thumbnail is not None and form.thumbnail.filename:
            video.thumbnail_key = upload_thumbnail_object(video_id, form.thumbnail)
        session.add(video)
        session.commit()
    except Exception:
        session.rollback()
        log.exception("동영상 업로드 실패 video_id=%s", video_id)
        try:
            delete_video_objects(video_id)
        except Exception:
            log.exception("업로드 실패 후 MinIO 객체 정리 실패 video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="동영상 업로드 중 오류가 발생했습니다.")

    return {"message": "업로드 완료", "id": video_id, "title": video.title}
