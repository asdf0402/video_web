from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ..exceptions import ChannelAlreadyExists
from ..postgresql_table.channel_table import Channel


def get_or_create_channel(session: Session, owner_id: str) -> Channel:
    channel = session.exec(select(Channel).where(Channel.owner_id == owner_id)).first()
    if channel is None:
        channel = Channel(owner_id=owner_id)
        session.add(channel)
        session.flush()
    return channel


def create_channel(session: Session, owner_id: str) -> Channel:
    # HTTP는 알지 않는다 — 도메인 예외만 던지고, 409 매핑은 main.py 핸들러가 한다.
    if session.exec(select(Channel).where(Channel.owner_id == owner_id)).first():
        raise ChannelAlreadyExists()
    channel = Channel(owner_id=owner_id)
    session.add(channel)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ChannelAlreadyExists()
    session.refresh(channel)
    return channel


def get_channel_by_id(session: Session, channel_id: str) -> Channel | None:
    return session.get(Channel, channel_id)


def get_channel_by_owner_id(session: Session, owner_id: str) -> Channel | None:
    return session.exec(select(Channel).where(Channel.owner_id == owner_id)).first()
