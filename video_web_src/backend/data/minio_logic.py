import logging
from datetime import timedelta
from pathlib import Path

from fastapi import UploadFile

from .minio_init import BUCKET_NAME, get_minio_client

log = logging.getLogger(__name__)

# 사용자 업로드 썸네일에 허용하는 content-type → 저장 확장자.
# 클라이언트가 보낸 파일명 확장자는 신뢰하지 않고 이 맵으로 강제한다.
ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def get_presigned_url(object_key: str, expires_hours: int = 1) -> str:
    """MinIO 객체에 대한 presigned GET URL을 만든다(아바타·썸네일·영상 공용)."""
    return get_minio_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": BUCKET_NAME, "Key": object_key},
        ExpiresIn=int(timedelta(hours=expires_hours).total_seconds()),
    )


def get_video_url(object_key: str, expires_hours: int = 6) -> str:
    """재생용 presigned URL. 일시정지/탐색 대비 만료를 길게 둔다."""
    return get_presigned_url(object_key, expires_hours=expires_hours)


RAW_SUFFIX = "raw"


def raw_key(video_id: str) -> str:
    return f"videos/{video_id}/{RAW_SUFFIX}"


def upload_raw_object(video_id: str, fileobj, content_type: str | None = None) -> str:
    """업로드된 원본을 변환 전 그대로 MinIO에 보존한다(백그라운드 트랜스코딩이 받아감).

    fileobj는 read()를 지원하는 파일류 객체. 크기 제한을 거는 래퍼를 그대로 넘기면
    제한 초과 시 래퍼가 예외를 던지고 boto3가 멀티파트 업로드를 중단한다.
    """
    key = raw_key(video_id)
    get_minio_client().upload_fileobj(
        fileobj,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": content_type or "application/octet-stream"},
    )
    return key


def download_object(object_key: str, local_path: str) -> None:
    """MinIO 객체를 로컬 경로로 내려받는다(백그라운드에서 ffmpeg 입력 파일 준비용)."""
    get_minio_client().download_file(BUCKET_NAME, object_key, local_path)


def delete_object(object_key: str) -> None:
    """단일 객체를 삭제한다(예: 변환 성공 후 원본 raw 정리)."""
    get_minio_client().delete_object(Bucket=BUCKET_NAME, Key=object_key)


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
    # 클라이언트 content_type을 화이트리스트로 검증하고, 확장자/ContentType은
    # 클라이언트 파일명이 아니라 검증된 맵에서 정한 값으로 강제한다.
    content_type = upload_file.content_type or ""
    ext = ALLOWED_IMAGE_TYPES.get(content_type)
    if ext is None:
        raise ValueError(f"지원하지 않는 썸네일 형식입니다: {content_type or 'unknown'}")
    key = f"videos/{video_id}/thumbnail{ext}"
    get_minio_client().upload_fileobj(
        upload_file.file,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": content_type},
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
