"""MinIO 객체 스토리지 접근 로직.

도메인별 모듈(objects/video/user_avatar)로 나뉘어 있으며, 기존 호출부
(`from ..data import minio_logic as minio` → `minio.xxx()`) 호환을 위해
여기서 전부 re-export 한다.
"""

from .objects import delete_object, download_object, get_presigned_url
from .user_avatar import upload_user_avatar
from .video import (
    ALLOWED_IMAGE_TYPES,
    RAW_SUFFIX,
    delete_video_objects,
    get_video_url,
    raw_key,
    upload_raw_object,
    upload_thumbnail_object,
    upload_thumbnail_path,
    upload_video_variant,
)

__all__ = [
    "ALLOWED_IMAGE_TYPES",
    "RAW_SUFFIX",
    "delete_object",
    "delete_video_objects",
    "download_object",
    "get_presigned_url",
    "get_video_url",
    "raw_key",
    "upload_raw_object",
    "upload_thumbnail_object",
    "upload_thumbnail_path",
    "upload_user_avatar",
    "upload_video_variant",
]
