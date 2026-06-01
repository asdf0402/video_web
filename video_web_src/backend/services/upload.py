import logging
import os
import shutil
import tempfile

from fastapi import HTTPException
from sqlmodel import Session

from ..data.database_table.video_table import Video
from ..data.database_table.video_variant_table import VideoVariant
from ..data import minio_logic as minio, postgresql_logic as postgresql
from ..model import VideoUploadForm
from . import transcode

log = logging.getLogger(__name__)

_ALLOWED_VISIBILITY = {"public", "unlisted", "private"}


def create_video_upload(session: Session, current_user, form: VideoUploadForm) -> dict:
    """업로드 영상을 화질별(1080/720/480/360p, 원본 이하)로 변환해 MinIO에 저장하고
    PostgreSQL에 Video + VideoVariant 레코드를 만든다(동기).

    원본보다 큰 화질은 만들지 않는다(업스케일 방지). 썸네일은 사용자가 올리면 그걸,
    없으면 영상 프레임에서 자동 추출한다. video.minio_key는 가장 높은 화질을 가리켜
    기존 목록/플레이어와 호환된다. 저장 단계에서 실패하면 DB를 롤백하고 이미 올라간
    MinIO 객체를 정리해 일관성을 유지한다.
    """
    if not (form.file.content_type or "").startswith("video/"):
        raise HTTPException(status_code=400, detail="동영상 파일만 업로드할 수 있습니다.")

    visibility = form.visibility if form.visibility in _ALLOWED_VISIBILITY else "public"
    channel = postgresql.get_or_create_channel(session, current_user.id)
    category = postgresql.get_or_create_default_category(session)

    video = Video(
        channel_id=channel.id,
        category_id=category.id,
        title=form.title,
        minio_key="",
        description=form.description,
        visibility=visibility,
    )
    video_id = video.id  # UUID라 INSERT 전에 확정됨 (MinIO 키 경로에 사용)

    workdir = tempfile.mkdtemp(prefix=f"vw_upload_{video_id}_")
    try:
        # 1) ffmpeg는 파일 경로를 요구하므로 원본을 디스크에 저장한다.
        src_path = os.path.join(workdir, "source")
        form.file.file.seek(0)
        with open(src_path, "wb") as f:
            shutil.copyfileobj(form.file.file, f)

        # 2) 원본 해상도/길이를 파악해 만들 화질을 정한다(원본 이하만).
        src_height, duration_sec = transcode.probe(src_path)
        heights = transcode.target_resolutions(src_height)

        # 3) 화질별로 변환 → MinIO 업로드 → 변형 레코드 생성.
        variants: list[VideoVariant] = []
        for height in heights:
            out_path = os.path.join(workdir, f"{height}p.mp4")
            transcode.transcode(src_path, height, out_path)
            key = minio.upload_video_variant(video_id, height, out_path)
            variants.append(VideoVariant(video_id=video_id, resolution=height, minio_key=key))

        video.minio_key = variants[0].minio_key  # 가장 높은 화질을 기본 재생 키로
        video.duration_sec = duration_sec

        # 4) 썸네일: 사용자가 올렸으면 그걸, 없으면 프레임에서 자동 추출한다.
        if form.thumbnail is not None and form.thumbnail.filename:
            video.thumbnail_key = minio.upload_thumbnail_object(video_id, form.thumbnail)
        else:
            thumb_path = os.path.join(workdir, "thumbnail.jpg")
            transcode.extract_thumbnail(src_path, thumb_path, at_sec=min(1.0, duration_sec / 2))
            video.thumbnail_key = minio.upload_thumbnail_path(video_id, thumb_path)

        # 5) 한 트랜잭션으로 저장한다.
        session.add(video)
        for variant in variants:
            session.add(variant)
        session.commit()
    except HTTPException:
        raise
    except transcode.TranscodeError:
        session.rollback()
        log.exception("동영상 변환 실패 video_id=%s", video_id)
        _cleanup_minio(video_id)
        raise HTTPException(status_code=400, detail="동영상을 처리할 수 없습니다. 파일 형식을 확인해 주세요.")
    except Exception:
        session.rollback()
        log.exception("동영상 업로드 실패 video_id=%s", video_id)
        _cleanup_minio(video_id)
        raise HTTPException(status_code=500, detail="동영상 업로드 중 오류가 발생했습니다.")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    return {
        "message": "업로드 완료",
        "id": video_id,
        "title": video.title,
        "resolutions": [v.resolution for v in variants],
    }


def _cleanup_minio(video_id: str) -> None:
    try:
        minio.delete_video_objects(video_id)
    except Exception:
        log.exception("업로드 실패 후 MinIO 객체 정리 실패 video_id=%s", video_id)
