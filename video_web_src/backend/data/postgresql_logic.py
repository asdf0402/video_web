import logging

from fastapi import HTTPException
from sqlmodel import Session, select
from sqlalchemy.exc import IntegrityError
from ..model.user import UserSignup
from .database_table.user_table import User
from .database_table.video_table import Video
from .database_table.channel_table import Channel
from .database_table.category_table import Category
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


def get_or_create_channel(session: Session, owner_id: str, name: str) -> Channel:
    channel = session.exec(select(Channel).where(Channel.owner_id == owner_id)).first()
    if channel is None:
        channel = Channel(owner_id=owner_id, name=name)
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


async def delete_video(session: Session, video_id: int):
    # SPEC "영상 삭제 시 주의": PostgreSQL → MongoDB → MinIO 순으로 직접 정리.
    # 어느 단계든 실패하면 어떤 단계인지 로그를 남기고 HTTPException 발생.
    from .mongodb_logic import delete_video_documents
    from .minio_logic import delete_video_objects

    try:
        video = session.get(Video, video_id)
        if video is None:
            raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")
        session.delete(video)
        session.commit()
    except HTTPException:
        raise
    except Exception:
        log.exception("delete_video 실패 [PostgreSQL] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (PostgreSQL)")

    try:
        await delete_video_documents(video_id)
    except Exception:
        log.exception("delete_video 실패 [MongoDB] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (MongoDB)")

    try:
        delete_video_objects(video_id)
    except Exception:
        log.exception("delete_video 실패 [MinIO] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (MinIO)")
