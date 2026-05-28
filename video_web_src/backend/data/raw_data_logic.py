from sqlmodel import Session, select
from sqlalchemy.exc import IntegrityError
from ..model.user import UserSignup
from .database_table.user_table import User
from .exceptions import UserAlreadyExists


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
