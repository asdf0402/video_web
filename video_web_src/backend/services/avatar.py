import hashlib
import io
import logging

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageDraw, ImageFont
from sqlmodel import Session, select

from ..data import objects
from ..data.database_init import BUCKET_NAME, get_minio_client, postgresql_engine

log = logging.getLogger(__name__)

AVATAR_SIZE = 200
FONT_SIZE = 80

# content-type → Pillow 저장 포맷(objects.ALLOWED_IMAGE_TYPES와 키를 공유한다).
_PIL_FORMATS = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
}


def process_uploaded_image(upload_file: UploadFile, *, max_dim: int = 1024) -> tuple[bytes, str, str]:
    """업로드 이미지를 검증·재인코딩한다 → (bytes, content_type, ext).

    아바타는 public-read 버킷(avatars/*)에 저장되므로 클라이언트 파일을 그대로 신뢰하면
    .svg/text/html 위장 업로드로 stored XSS가 가능하다. 3중 방어:
    1) content-type 화이트리스트(objects.ALLOWED_IMAGE_TYPES) → 400
    2) 크기 상한(objects.MAX_IMAGE_BYTES) → 413
    3) Pillow 디코드 + 재인코딩(폴리글랏/위장 파일 무력화, 최대 max_dim으로 축소) → 실패 시 400
    확장자·ContentType은 검증된 맵의 값으로 강제한다(클라이언트 파일명 불신).
    참고: 애니메이션 WEBP는 첫 프레임만 남는다(아바타 용도로 허용).
    """
    content_type = upload_file.content_type or ""
    ext = objects.ALLOWED_IMAGE_TYPES.get(content_type)
    if ext is None:
        raise HTTPException(status_code=400, detail="지원하지 않는 이미지 형식입니다.")

    raw = upload_file.file.read(objects.MAX_IMAGE_BYTES + 1)
    if len(raw) > objects.MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"이미지가 너무 큽니다. (최대 {objects.MAX_IMAGE_BYTES // (1024 * 1024)}MB)",
        )

    pil_format = _PIL_FORMATS[content_type]
    try:
        img = Image.open(io.BytesIO(raw))
        img.thumbnail((max_dim, max_dim))  # 원본이 작으면 그대로 둔다(확대 없음)
        if pil_format == "JPEG" and img.mode not in ("RGB", "L"):
            img = img.convert("RGB")  # JPEG는 알파/팔레트 모드를 지원하지 않는다
        elif pil_format == "WEBP" and img.mode == "P":
            img = img.convert("RGBA")
        buf = io.BytesIO()
        img.save(buf, format=pil_format)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="이미지 파일을 해석할 수 없습니다.")
    return buf.getvalue(), content_type, ext

_PALETTE = [
    (52, 152, 219),
    (46, 204, 113),
    (155, 89, 182),
    (231, 76, 60),
    (230, 126, 34),
    (26, 188, 156),
    (52, 73, 94),
    (241, 196, 15),
]


def _pick_color(user_id: str) -> tuple[int, int, int]:
    index = int(hashlib.md5(user_id.encode()).hexdigest(), 16) % len(_PALETTE)
    return _PALETTE[index]


def _get_initials(name: str) -> str:
    parts = name.split()
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    if not parts:  # 빈/공백 이름 안전망(가입 단계 검증이 1차 방어)
        return "?"
    word = parts[0]
    return word[:2].upper() if len(word) >= 2 else word[0].upper()


def _render_avatar(user_id: str, name: str) -> bytes:
    bg = _pick_color(user_id)
    img = Image.new("RGB", (AVATAR_SIZE, AVATAR_SIZE), color=bg)
    draw = ImageDraw.Draw(img)

    initials = _get_initials(name)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", FONT_SIZE)
    except OSError:
        font = ImageFont.load_default(size=FONT_SIZE)

    bbox = draw.textbbox((0, 0), initials, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    x = (AVATAR_SIZE - text_w) / 2 - bbox[0]
    y = (AVATAR_SIZE - text_h) / 2 - bbox[1]
    draw.text((x, y), initials, fill=(255, 255, 255), font=font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _upload_to_minio(user_id: str, name: str) -> str:
    data = _render_avatar(user_id, name)
    key = f"avatars/{user_id}.png"
    get_minio_client().put_object(
        Bucket=BUCKET_NAME,
        Key=key,
        Body=data,
        ContentType="image/png",
        ContentLength=len(data),
    )
    return key


def upload_avatar_bg(user_id: str, name: str) -> None:
    """백그라운드 태스크: 아바타 생성·업로드 후 DB에 avatar_url 저장. 실패해도 로그만 남긴다."""
    from ..data.tables import User

    try:
        key = _upload_to_minio(user_id, name)
        with Session(postgresql_engine) as session:
            user = session.exec(select(User).where(User.id == user_id)).first()
            if user:
                user.avatar_url = key
                session.add(user)
                session.commit()
    except Exception:
        log.exception("아바타 생성/업로드 실패 user_id=%s", user_id)
