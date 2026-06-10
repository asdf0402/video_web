from datetime import timedelta

from .database_init.minio import BUCKET_NAME, get_minio_client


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
