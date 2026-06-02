import logging

from fastapi import HTTPException
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select
from ..model.user import UserSignup
from .database_table.category_table import Category
from .database_table.channel_table import Channel
from .database_table.user_table import User
from .database_table.video_table import Video
from .database_table.video_variant_table import VideoVariant
from .database_table.video_like_table import VideoLike
from .database_table.playlist_video_table import PlaylistVideo
from .exceptions import UserAlreadyExists

log = logging.getLogger(__name__)


def create_user(session: Session, new: UserSignup, hashed_password: str, avatar_url: str | None = None):
    if session.exec(select(User).where(User.id == new.username)).first():
        raise UserAlreadyExists("username")
    if session.exec(select(User).where(User.email == new.email)).first():
        raise UserAlreadyExists("email")

    user = User(id=new.username, password=hashed_password, name=new.name, email=new.email, avatar_url=avatar_url)
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        if session.exec(select(User).where(User.id == new.username)).first():
            raise UserAlreadyExists("username")
        raise UserAlreadyExists("email")

    session.refresh(user)
    return {"username": user.id, "email": user.email}


def get_user_by_id(session: Session, user_id: str) -> User | None:
    return session.exec(select(User).where(User.id == user_id)).first()


def get_or_create_channel(session: Session, owner_id: str) -> Channel:
    channel = session.exec(select(Channel).where(Channel.owner_id == owner_id)).first()
    if channel is None:
        channel = Channel(owner_id=owner_id)
        session.add(channel)
        session.flush()
    return channel


def get_or_create_default_category(session: Session, name: str = "미분류") -> Category:
    category = session.exec(select(Category).where(Category.name == name)).first()
    if category is None:
        category = Category(name=name)
        session.add(category)
        session.flush()
    return category


def create_channel(session: Session, owner_id: str) -> Channel:
    if session.exec(select(Channel).where(Channel.owner_id == owner_id)).first():
        raise HTTPException(status_code=409, detail="이미 채널이 있습니다.")
    channel = Channel(owner_id=owner_id)
    session.add(channel)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="이미 채널이 있습니다.")
    session.refresh(channel)
    return channel


def get_channel_by_id(session: Session, channel_id: str) -> Channel | None:
    return session.get(Channel, channel_id)


def get_channel_by_owner_id(session: Session, owner_id: str) -> Channel | None:
    return session.exec(select(Channel).where(Channel.owner_id == owner_id)).first()


def get_video_by_id(session: Session, video_id: str) -> Video | None:
    return session.get(Video, video_id)


def increment_view_count(video_id: str):
    # 원자적 단일 UPDATE로 갱신 유실(race)을 막는다. 자체 세션을 여는 이유는
    # 요청 세션이 응답 직후 닫혀 BackgroundTask에서 재사용할 수 없기 때문.
    from .postgresql_init import postgresql_engine

    with Session(postgresql_engine) as session:
        session.execute(
            update(Video).where(Video.id == video_id).values(view_count=Video.view_count + 1)
        )
        session.commit()


def get_video_variants(session: Session, video_id: str) -> list[VideoVariant]:
    return session.exec(
        select(VideoVariant)
        .where(VideoVariant.video_id == video_id)
        .order_by(col(VideoVariant.resolution).desc())
    ).all()


def get_channel_videos_page(session: Session, channel_id: str, page: int = 1, page_size: int = 12):
    offset = (page - 1) * page_size
    total = session.exec(
        select(func.count(Video.id)).where(Video.channel_id == channel_id)
    ).one()
    videos = session.exec(
        select(Video)
        .where(Video.channel_id == channel_id)
        .order_by(Video.uploaded_at.desc())
        .offset(offset)
        .limit(page_size)
    ).all()
    return videos, total


def get_public_videos_page(session: Session, page: int = 1, page_size: int = 12):
    offset = (page - 1) * page_size
    # 처리 완료(ready)된 공개 영상만 노출한다(처리중/실패 영상은 홈에서 숨김).
    total = session.exec(
        select(func.count(Video.id))
        .where(Video.visibility == "public", Video.status == "ready")
    ).one()
    videos = session.exec(
        select(Video)
        .where(Video.visibility == "public", Video.status == "ready")
        .order_by(Video.uploaded_at.desc())
        .offset(offset)
        .limit(page_size)
    ).all()
    channel_ids = {v.channel_id for v in videos}
    channel_names: dict[str, str] = {}
    if channel_ids:
        for ch in session.exec(select(Channel).where(col(Channel.id).in_(list(channel_ids)))).all():
            owner = session.get(User, ch.owner_id)
            if owner:
                channel_names[ch.id] = owner.name
    return videos, channel_names, total


async def delete_video(session: Session, video_id: str):
    # SPEC "영상 삭제 시 주의": 외부 저장소(MinIO → MongoDB)를 먼저 정리하고, 소스 오브
    # 트루스인 PostgreSQL을 마지막에 커밋한다. MinIO·MongoDB 삭제는 idempotent(존재하지
    # 않는 객체/문서 삭제는 no-op)하므로, 어느 외부 단계가 실패해도 PG 레코드가 남아 같은
    # video_id로 안전하게 재시도할 수 있다. 마지막 PG 커밋만 실패하면 객체가 이미 지워진
    # tombstone 레코드가 남는데, 이 역시 재시도 시 idempotent 외부 삭제 후 정리된다.
    from . import minio_logic as minio, mongodb_logic as mongodb

    # 존재 확인은 가장 먼저. 레코드는 권한 검사 및 재시도를 위해 마지막까지 유지한다.
    video = session.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")

    try:
        minio.delete_video_objects(video_id)
    except Exception:
        log.exception("delete_video 실패 [MinIO] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (MinIO)")

    try:
        await mongodb.delete_video_documents(video_id)
    except Exception:
        log.exception("delete_video 실패 [MongoDB] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (MongoDB)")

    try:
        # Video를 참조하는 FK 행을 먼저 지운다(캐스케이드 미설정 → 명시 삭제 필요).
        # ORM relationship이 없어 삭제 순서가 자동 보장되지 않으므로 flush로 먼저 확정한다.
        for variant in session.exec(
            select(VideoVariant).where(VideoVariant.video_id == video_id)
        ).all():
            session.delete(variant)
        for like in session.exec(
            select(VideoLike).where(VideoLike.video_id == video_id)
        ).all():
            session.delete(like)
        for pv in session.exec(
            select(PlaylistVideo).where(PlaylistVideo.video_id == video_id)
        ).all():
            session.delete(pv)
        session.flush()
        session.delete(video)
        session.commit()
    except Exception:
        session.rollback()
        # 외부 객체/문서는 이미 삭제된 tombstone 상태. 재시도하면 idempotent하게 정리된다.
        log.exception("delete_video 실패 [PostgreSQL] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (PostgreSQL)")
