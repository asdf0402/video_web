import os
from datetime import timedelta
from urllib.parse import urlsplit

from minio import Minio
from dotenv import load_dotenv

load_dotenv()

#---------minio_config----------#
raw_endpoint = os.getenv("MINIO_ENDPOINT")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY")

if not raw_endpoint or not MINIO_ACCESS_KEY or not MINIO_SECRET_KEY:
    raise ValueError("MinIO 환경변수가 설정되지 않았습니다.")

# MINIO_ENDPOINT는 "http://host:9000" / "https://host:9000" / "host:9000" 형식을 모두 허용.
# minio 라이브러리는 스킴 없는 host:port를 요구하므로 스킴을 분리하고,
# 스킴이 있으면 그 값으로 secure(https) 여부를 결정한다.
# 스킴이 없으면 MINIO_SECURE 환경변수(기본 false)로 판단한다.
_parsed = urlsplit(raw_endpoint if "://" in raw_endpoint else f"//{raw_endpoint}")
MINIO_ENDPOINT = _parsed.netloc
if _parsed.scheme:
    MINIO_SECURE = _parsed.scheme == "https"
else:
    MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() == "true"

BUCKET_NAME = "media"

minio_client = Minio(
    MINIO_ENDPOINT,
    access_key=MINIO_ACCESS_KEY,
    secret_key=MINIO_SECRET_KEY,
    secure=MINIO_SECURE,
)


def get_minio_client():
    return minio_client


def ensure_bucket():
    client = get_minio_client()
    if not client.bucket_exists(BUCKET_NAME):
        client.make_bucket(BUCKET_NAME)


def get_presigned_url(object_key: str, expires_hours: int = 1) -> str:
    client = get_minio_client()
    return client.presigned_get_object(
        bucket_name=BUCKET_NAME,
        object_name=object_key,
        expires=timedelta(hours=expires_hours),
    )
