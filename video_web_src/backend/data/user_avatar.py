from .database_init.minio import BUCKET_NAME, get_minio_client


def upload_user_avatar(user_id: str, data: bytes, content_type: str, ext: str) -> str:
    """검증·재인코딩된 아바타 바이트를 MinIO에 올리고 키를 반환한다.

    검증(화이트리스트·크기 상한·Pillow 재인코딩)은 services.avatar.process_uploaded_image가
    담당하고, 이 함수는 순수 MinIO 쓰기만 한다. 확장자/ContentType은 검증된 값으로
    강제된다(클라이언트 파일명 불신). 키는 역사적 스킴 avatars/{user_id}{ext}를 유지하므로
    사용자가 포맷을 바꾸면 이전 확장자 객체가 남을 수 있다(무해 — 참조가 갱신됨).
    """
    key = f"avatars/{user_id}{ext}"
    get_minio_client().put_object(
        Bucket=BUCKET_NAME,
        Key=key,
        Body=data,
        ContentType=content_type,
        ContentLength=len(data),
    )
    return key
