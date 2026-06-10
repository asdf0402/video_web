import logging
import os
import shutil
import tempfile
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlmodel import Session, select

from ..data import (
    category as category_data,
    channel as channel_data,
    objects,
    video as video_data,
)
from ..data.database_init import postgresql_engine
from ..data.tables import Video, VideoVariant
from ..model import VideoUploadForm
from . import transcode

log = logging.getLogger(__name__)

_ALLOWED_VISIBILITY = {"public", "unlisted", "private"}

# 업로드 크기 상한(바이트). 초과 시 413으로 거부해 디스크 고갈 DoS를 막는다. .env로 조정 가능.
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(2 * 1024 ** 3)))  # 기본 2GB


class _UploadTooLarge(Exception):
    """스트리밍 중 누적 바이트가 상한을 넘었을 때 발생."""


class _LimitedReader:
    """read()마다 누적 바이트를 세어 상한 초과 시 예외를 던지는 파일류 래퍼.

    boto3 upload_fileobj에 그대로 넘기면, 상한을 넘는 순간 예외가 전파되어
    멀티파트 업로드가 중단되므로 원본 전체를 메모리/디스크에 받지 않는다.
    """

    def __init__(self, fileobj, max_bytes: int):
        self._fileobj = fileobj
        self._max_bytes = max_bytes
        self._read = 0

    def read(self, size=-1):
        chunk = self._fileobj.read(size)
        self._read += len(chunk)
        if self._read > self._max_bytes:
            raise _UploadTooLarge()
        return chunk


def create_video_upload(session: Session, current_user, form: VideoUploadForm,
                        content_length: int | None = None) -> dict:
    """업로드 요청 단계(빠름): 원본만 MinIO에 보존하고 Video(status="processing")를 만든다.

    실제 화질별 변환은 process_video()가 백그라운드(스레드풀)에서 수행한다. 이렇게
    분리해 이벤트 루프 블로킹과 장시간 HTTP 연결 유지를 피한다. 사용자가 직접 올린
    썸네일은 작으므로 여기서 저장하고, 자동 추출 썸네일만 백그라운드로 미룬다.
    """
    if not (form.file.content_type or "").startswith("video/"):
        raise HTTPException(status_code=400, detail="동영상 파일만 업로드할 수 있습니다.")

    # 사용자가 올린 썸네일은 MinIO 쓰기 전에 content-type을 화이트리스트로 선검증한다.
    if form.thumbnail is not None and form.thumbnail.filename:
        if (form.thumbnail.content_type or "") not in video_data.ALLOWED_IMAGE_TYPES:
            raise HTTPException(status_code=400, detail="지원하지 않는 썸네일 형식입니다.")

    # 멀티파트 본문 길이로 빠른 선차단(권위 있는 검사는 아래 스트리밍 래퍼가 수행).
    if content_length is not None and content_length > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="파일이 너무 큽니다.")

    visibility = form.visibility if form.visibility in _ALLOWED_VISIBILITY else "public"
    channel = channel_data.get_or_create_channel(session, current_user.id)
    category = category_data.get_or_create_default_category(session)

    video = Video(
        channel_id=channel.id,
        category_id=category.id,
        title=form.title,
        minio_key="",
        description=form.description,
        visibility=visibility,
        status="processing",
    )
    video_id = video.id  # UUID라 INSERT 전에 확정됨 (MinIO 키 경로에 사용)

    try:
        # 1) 원본을 크기 제한을 걸어 MinIO raw 객체로 스트리밍 저장한다.
        form.file.file.seek(0)
        reader = _LimitedReader(form.file.file, MAX_UPLOAD_BYTES)
        video_data.upload_raw_object(video_id, reader, form.file.content_type)

        # 2) 사용자가 썸네일을 올렸으면 지금 저장한다(작은 파일).
        if form.thumbnail is not None and form.thumbnail.filename:
            video.thumbnail_key = video_data.upload_thumbnail_object(video_id, form.thumbnail)

        # 3) 처리 중 상태로 레코드를 만든다(변환 결과는 백그라운드에서 채움).
        session.add(video)
        session.commit()
    except _UploadTooLarge:
        _cleanup_minio(video_id)
        raise HTTPException(status_code=413, detail="파일이 너무 큽니다.")
    except HTTPException:
        _cleanup_minio(video_id)
        raise
    except Exception:
        session.rollback()
        log.exception("동영상 업로드 접수 실패 video_id=%s", video_id)
        _cleanup_minio(video_id)
        raise HTTPException(status_code=500, detail="동영상 업로드 중 오류가 발생했습니다.")

    return {
        "message": "업로드 접수됨, 처리 중입니다.",
        "id": video_id,
        "title": video.title,
        "status": "processing",
    }


def process_video(video_id: str) -> None:
    """백그라운드 단계: raw 원본을 화질별로 변환해 MinIO/DB에 채우고 status를 갱신한다.

    요청 세션은 응답 후 닫히므로 자체 세션을 새로 연다. 성공 시 status="ready",
    실패/타임아웃 시 status="failed"로 두고 부분 업로드 객체를 정리한다. 동기 함수라
    FastAPI BackgroundTasks가 스레드풀에서 실행해 이벤트 루프를 막지 않는다.

    FUTURE: 동시 업로드가 스레드풀을 점유하고, 워커가 변환 도중 죽으면 해당 영상이
    status="processing"에 영구히 멈추는 한계가 있다. 운영 전에는 Celery 등 외부 큐와
    주기적 좀비 회수 잡으로 옮겨야 한다. reap_stuck_processing_videos()는 그 전까지의
    안전망으로, 시작 시 멈춘 처리중 영상만 회수한다.
    """
    workdir = tempfile.mkdtemp(prefix=f"vw_transcode_{video_id}_")
    with Session(postgresql_engine) as session:
        video = video_data.get_video_by_id(session, video_id)
        if video is None:
            log.warning("처리할 영상을 찾을 수 없음 video_id=%s", video_id)
            _rmtree(workdir)
            return
        try:
            # 1) raw 원본을 내려받아 ffmpeg 입력으로 쓴다.
            src_path = os.path.join(workdir, "source")
            objects.download_object(video_data.raw_key(video_id), src_path)

            # 2) 원본 해상도/길이 파악 → 만들 화질 결정(원본 이하만, 업스케일 방지).
            src_height, duration_sec = transcode.probe(src_path)
            heights = transcode.target_resolutions(src_height)

            # 3) 화질별 변환 → MinIO 업로드 → 변형 레코드.
            variants: list[VideoVariant] = []
            for height in heights:
                out_path = os.path.join(workdir, f"{height}p.mp4")
                transcode.transcode(src_path, height, out_path)
                key = video_data.upload_video_variant(video_id, height, out_path)
                variants.append(VideoVariant(video_id=video_id, resolution=height, minio_key=key))

            # 4) 썸네일: 요청 단계에서 저장되지 않았으면 프레임에서 자동 추출한다.
            if not video.thumbnail_key:
                thumb_path = os.path.join(workdir, "thumbnail.jpg")
                transcode.extract_thumbnail(src_path, thumb_path, at_sec=min(1.0, duration_sec / 2))
                video.thumbnail_key = video_data.upload_thumbnail_path(video_id, thumb_path)

            # 5) 한 트랜잭션으로 변환 결과를 확정한다.
            video.minio_key = variants[0].minio_key  # 가장 높은 화질을 기본 재생 키로
            video.duration_sec = duration_sec
            video.status = "ready"
            session.add(video)
            for variant in variants:
                session.add(variant)
            session.commit()

            # 6) 변환 성공 후 원본 raw는 더 필요 없으므로 정리한다(디스크 절약).
            try:
                objects.delete_object(video_data.raw_key(video_id))
            except Exception:
                log.exception("변환 성공 후 raw 객체 정리 실패 video_id=%s", video_id)
        except Exception:
            log.exception("동영상 변환 실패 video_id=%s", video_id)
            _mark_failed(session, video_id)
            _cleanup_minio(video_id)
        finally:
            _rmtree(workdir)


def reap_stuck_processing_videos() -> None:
    """워커 재시작/크래시로 멈춘 status="processing" 영상을 failed로 회수한다.

    BackgroundTasks는 워커 재시작을 넘기지 못하므로, 처리 중 워커가 죽으면 영상이
    processing에 영구히 멈춘다. 시작 시 uploaded_at이 트랜스코딩 최대 소요 시간
    (FFMPEG_TIMEOUT_SEC) + 여유 마진을 넘긴 processing 영상만 좀비로 보고 정리한다.
    마진 덕에 정상 처리중이거나 방금 업로드된 영상은 건드리지 않는다.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=transcode.FFMPEG_TIMEOUT_SEC + 600)
    with Session(postgresql_engine) as session:
        stuck = session.exec(
            select(Video).where(Video.status == "processing", Video.uploaded_at < cutoff)
        ).all()
        for video in stuck:
            video.status = "failed"
            session.add(video)
            _cleanup_minio(video.id)
        if stuck:
            session.commit()
            log.warning("좀비 처리중 영상 %d건을 failed로 회수", len(stuck))


def _mark_failed(session: Session, video_id: str) -> None:
    """변환 실패한 영상을 status="failed"로 표시한다(부분 트랜잭션은 롤백 후)."""
    session.rollback()
    try:
        video = video_data.get_video_by_id(session, video_id)
        if video is not None:
            video.status = "failed"
            session.add(video)
            session.commit()
    except Exception:
        session.rollback()
        log.exception("실패 상태 표시 실패 video_id=%s", video_id)


def _cleanup_minio(video_id: str) -> None:
    try:
        video_data.delete_video_objects(video_id)
    except Exception:
        log.exception("실패 후 MinIO 객체 정리 실패 video_id=%s", video_id)


def _rmtree(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)
