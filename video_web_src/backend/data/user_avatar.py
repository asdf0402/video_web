from pathlib import Path

from fastapi import UploadFile

from .database_init.minio import BUCKET_NAME, get_minio_client


def upload_user_avatar(user_id: str, upload_file: UploadFile) -> str:
    ext = Path(upload_file.filename or "").suffix or ".jpg"
    key = f"avatars/{user_id}{ext}"
    get_minio_client().upload_fileobj(
        upload_file.file,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": upload_file.content_type or "image/jpeg"},
    )
    return key
