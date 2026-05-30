import logging

from fastapi import HTTPException
from minio.deleteobjects import DeleteObject
from sqlmodel import Session, select
from sqlalchemy.exc import IntegrityError
from ..model.user import UserSignup
from .database_table.user_table import User
from .database_table.video_table import Video
from .exceptions import UserAlreadyExists
from .mongodb_init import get_database
from .minio_init import get_minio_client, BUCKET_NAME

log = logging.getLogger(__name__)


def create_user(session: Session, new: UserSignup, hashed_password: str):
    if session.exec(select(User).where(User.id == new.username)).first():
        raise UserAlreadyExists("username")
    if session.exec(select(User).where(User.email == new.email)).first():
        raise UserAlreadyExists("email")

    user = User(id=new.username, password=hashed_password, name=new.name, email=new.email)
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        # 사전 검사를 통과한 직후 동시 가입으로 UNIQUE 제약이 막힌 경우.
        # 어떤 필드가 충돌했는지는 메시지 문자열이 아니라 재조회로 확정한다.
        session.rollback()
        if session.exec(select(User).where(User.id == new.username)).first():
            raise UserAlreadyExists("username")
        raise UserAlreadyExists("email")

    session.refresh(user)
    return {"username": user.id, "email": user.email}


def get_user_by_id(session: Session, user_id: str) -> User | None:
    return session.exec(select(User).where(User.id == user_id)).first()


async def delete_video(session: Session, video_id: int):
    # SPEC "영상 삭제 시 주의": PostgreSQL → MongoDB → MinIO 순으로 직접 정리.
    # 어느 단계든 실패하면 어떤 단계인지 로그를 남기고 HTTPException 발생.

    # 1. PostgreSQL Video 행 삭제 (주입된 session 사용)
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

    # 2. MongoDB comments / watch_history / user_feedback 문서 삭제
    try:
        db = get_database()
        await db.comments.delete_many({"video_id": video_id})
        await db.watch_history.delete_many({"video_id": video_id})
        await db.user_feedback.delete_many({"video_id": video_id})
    except Exception:
        log.exception("delete_video 실패 [MongoDB] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (MongoDB)")

    # 3. MinIO videos/{video_id}/ prefix 전체 삭제
    try:
        client = get_minio_client()
        prefix = f"videos/{video_id}/"
        objects = client.list_objects(BUCKET_NAME, prefix=prefix, recursive=True)
        delete_list = [DeleteObject(obj.object_name) for obj in objects]
        if delete_list:
            # remove_objects는 제너레이터 반환 → list()로 소비해야 실제 삭제/오류 확인됨
            errors = list(client.remove_objects(BUCKET_NAME, delete_list))
            if errors:
                for err in errors:
                    log.error("MinIO 객체 삭제 실패: %s", err)
                raise RuntimeError("MinIO 객체 일부 삭제 실패")
    except Exception:
        log.exception("delete_video 실패 [MinIO] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (MinIO)")
