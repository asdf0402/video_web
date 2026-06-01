import logging
from datetime import timedelta
from pathlib import Path

from fastapi import UploadFile

from .minio_init import BUCKET_NAME, get_minio_client

log = logging.getLogger(__name__)


def get_avatar_url(object_key: str, expires_hours: int = 1) -> str:
    return get_minio_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": BUCKET_NAME, "Key": object_key},
        ExpiresIn=int(timedelta(hours=expires_hours).total_seconds()),
    )


def get_video_url(object_key: str, expires_hours: int = 6) -> str:
    """재생용 presigned URL. 일시정지/탐색 대비 만료를 길게 둔다."""
    return get_avatar_url(object_key, expires_hours=expires_hours)


def upload_video_variant(video_id: str, resolution: int, local_path: str) -> str:
    """변환된 화질별 mp4(로컬 경로)를 MinIO에 올리고 키를 반환한다."""
    key = f"videos/{video_id}/{resolution}p.mp4"
    get_minio_client().upload_file(
        local_path,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": "video/mp4"},
    )
    return key


def upload_thumbnail_path(video_id: str, local_path: str) -> str:
    """자동 추출한 썸네일(로컬 jpg 경로)을 MinIO에 올리고 키를 반환한다."""
    key = f"videos/{video_id}/thumbnail.jpg"
    get_minio_client().upload_file(
        local_path,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": "image/jpeg"},
    )
    return key


def upload_thumbnail_object(video_id: str, upload_file: UploadFile) -> str:
    ext = Path(upload_file.filename or "").suffix or ".jpg"
    key = f"videos/{video_id}/thumbnail{ext}"
    get_minio_client().upload_fileobj(
        upload_file.file,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": upload_file.content_type or "image/jpeg"},
    )
    return key



def upload_channel_avatar(channel_id: str, upload_file: UploadFile) -> str:
    ext = Path(upload_file.filename or "").suffix or ".jpg"
    key = f"channels/{channel_id}/avatar{ext}"
    get_minio_client().upload_fileobj(
        upload_file.file,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": upload_file.content_type or "image/jpeg"},
    )
    return key


def delete_video_objects(video_id: str) -> None:
    client = get_minio_client()
    prefix = f"videos/{video_id}/"
    paginator = client.get_paginator("list_objects_v2")
    keys = [
        obj["Key"]
        for page in paginator.paginate(Bucket=BUCKET_NAME, Prefix=prefix)
        for obj in page.get("Contents", [])
    ]
    if keys:
        result = client.delete_objects(
            Bucket=BUCKET_NAME,
            Delete={"Objects": [{"Key": k} for k in keys]},
        )
        errors = result.get("Errors", [])
        if errors:
            for err in errors:
                log.error("MinIO 객체 삭제 실패: %s", err)
            raise RuntimeError("MinIO 객체 일부 삭제 실패")
