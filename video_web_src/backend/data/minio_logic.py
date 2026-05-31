import logging
from datetime import timedelta
from pathlib import Path

from fastapi import UploadFile

from .minio_init import BUCKET_NAME, MINIO_ENDPOINT, get_minio_client

log = logging.getLogger(__name__)


def get_avatar_url(object_key: str) -> str:
    return f"{MINIO_ENDPOINT}/{BUCKET_NAME}/{object_key}"


def upload_video_object(video_id: int, upload_file: UploadFile) -> str:
    ext = Path(upload_file.filename or "").suffix or ".mp4"
    key = f"videos/{video_id}/source{ext}"
    get_minio_client().upload_fileobj(
        upload_file.file,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": upload_file.content_type or "video/mp4"},
    )
    return key


def upload_thumbnail_object(video_id: int, upload_file: UploadFile) -> str:
    ext = Path(upload_file.filename or "").suffix or ".jpg"
    key = f"videos/{video_id}/thumbnail{ext}"
    get_minio_client().upload_fileobj(
        upload_file.file,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": upload_file.content_type or "image/jpeg"},
    )
    return key


def get_presigned_url(object_key: str, expires_hours: int = 1) -> str:
    client = get_minio_client()
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": BUCKET_NAME, "Key": object_key},
        ExpiresIn=int(timedelta(hours=expires_hours).total_seconds()),
    )


def delete_video_objects(video_id: int) -> None:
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
