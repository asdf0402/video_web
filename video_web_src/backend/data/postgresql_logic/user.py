from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ...model.user import UserSignup
from ..postgresql_table.user_table import User
from ..exceptions import UserAlreadyExists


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
