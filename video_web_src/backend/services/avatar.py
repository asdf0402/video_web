import hashlib
import io
import logging

from PIL import Image, ImageDraw, ImageFont
from sqlmodel import Session, select

from ..data.minio_init import BUCKET_NAME, get_minio_client
from ..data.postgresql_init import postgresql_engine

log = logging.getLogger(__name__)

AVATAR_SIZE = 200
FONT_SIZE = 80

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
    from ..data.postgresql_table.user_table import User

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
