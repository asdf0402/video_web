from fastapi import HTTPException
from sqlmodel import Session, select
from sqlalchemy.exc import IntegrityError
from passlib.context import CryptContext
from ..model.user import user_signin
from .database_table.user_table import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def create_user(session: Session, new: user_signin):
    user = User(id=new.username, password=pwd_context.hash(new.password), name=new.name, email=new.email)
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="이미 존재하는 아이디입니다.")
    session.refresh(user)
    return {"username": user.id, "email": user.email}


def config_account(session: Session, user_id: str) -> User | None:
    return session.exec(select(User).where(User.id == user_id)).first()
    