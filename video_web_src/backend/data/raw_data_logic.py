from fastapi import HTTPException
from sqlmodel import Session, select
from sqlalchemy.exc import IntegrityError
from ..model.user import UserSignup
from .database_table.user_table import User


def create_user(session: Session, new: UserSignup, hashed_password: str):
    user = User(id=new.username, password=hashed_password, name=new.name, email=new.email)
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        msg = str(exc.orig)
        if "email" in msg:
            raise HTTPException(status_code=409, detail="이미 사용 중인 이메일입니다.")
        raise HTTPException(status_code=409, detail="이미 존재하는 아이디입니다.")
    session.refresh(user)
    return {"username": user.id, "email": user.email}


def get_user_by_id(session: Session, user_id: str) -> User | None:
    return session.exec(select(User).where(User.id == user_id)).first()
