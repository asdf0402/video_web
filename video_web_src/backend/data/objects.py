import os
from datetime import timedelta

from .database_init.minio import BUCKET_NAME, get_minio_client
from .exceptions import ObjectTooLarge

# 업로드 이미지에 허용하는 content-type → 저장 확장자(아바타·썸네일 공용).
# 클라이언트가 보낸 파일명 확장자는 신뢰하지 않고 이 맵으로 강제한다.
ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

# 이미지 업로드 크기 상한(바이트). 아바타·썸네일 공용, .env로 조정 가능.
MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_BYTES", str(5 * 1024 * 1024)))  # 기본 5MB


class LimitedReader:
    """read()마다 누적 바이트를 세어 상한 초과 시 ObjectTooLarge를 던지는 파일류 래퍼.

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
            raise ObjectTooLarge()
        return chunk


def get_presigned_url(object_key: str, expires_hours: int = 1) -> str:
    """MinIO 객체에 대한 presigned GET URL을 만든다(아바타·썸네일·영상 공용)."""
    return get_minio_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": BUCKET_NAME, "Key": object_key},
        ExpiresIn=int(timedelta(hours=expires_hours).total_seconds()),
    )


def download_object(object_key: str, local_path: str) -> None:
    """MinIO 객체를 로컬 경로로 내려받는다(백그라운드에서 ffmpeg 입력 파일 준비용)."""
    get_minio_client().download_file(BUCKET_NAME, object_key, local_path)


def delete_object(object_key: str) -> None:
    """단일 객체를 삭제한다(예: 변환 성공 후 원본 raw 정리)."""
    get_minio_client().delete_object(Bucket=BUCKET_NAME, Key=object_key)
