import json
import os

import boto3
from botocore.exceptions import ClientError
from dotenv import load_dotenv

load_dotenv()

BUCKET_NAME = "media"

# 모듈 임포트 시점이 아니라 첫 사용 시점에 env를 읽어 클라이언트를 만든다.
# 임포트만으로 연결·검증이 일어나지 않게 해 테스트/도구 임포트를 용이하게 한다.
_s3_client = None


def get_minio_client():
    global _s3_client
    if _s3_client is None:
        endpoint = os.getenv("MINIO_ENDPOINT")
        access_key = os.getenv("MINIO_ACCESS_KEY")
        secret_key = os.getenv("MINIO_SECRET_KEY")
        if not endpoint or not access_key or not secret_key:
            raise ValueError("MinIO 환경변수가 설정되지 않았습니다.")
        _s3_client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
        )
    return _s3_client


_AVATARS_PUBLIC_POLICY = json.dumps({
    "Version": "2012-10-17",
    "Statement": [{
        "Effect": "Allow",
        "Principal": "*",
        "Action": "s3:GetObject",
        "Resource": f"arn:aws:s3:::{BUCKET_NAME}/avatars/*",
    }],
})


def ensure_bucket():
    client = get_minio_client()
    try:
        client.head_bucket(Bucket=BUCKET_NAME)
    except ClientError:
        client.create_bucket(Bucket=BUCKET_NAME)
    client.put_bucket_policy(Bucket=BUCKET_NAME, Policy=_AVATARS_PUBLIC_POLICY)


