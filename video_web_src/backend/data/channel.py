from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from .exceptions import ChannelAlreadyExists
from .tables.channel import Channel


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


def update_channel_profile(session: Session, channel: Channel, owner, *,
                           name: str | None = None, description: str | None = None,
                           avatar_key: str | None = None) -> None:
    """채널 정보(소유자 User.name / Channel.description / User.avatar_url)를 단일 커밋으로
    갱신한다. 채널명·아바타는 별도 컬럼이 아니라 소유 유저와 단일 소스를 공유한다
    (create_channel과 동일한 설계 — services.channel 참조)."""
    if name is not None:
        owner.name = name
    if description is not None:
        channel.description = description
    if avatar_key is not None:
        owner.avatar_url = avatar_key
    session.add(channel)
    session.add(owner)
    session.commit()
    session.refresh(channel)
    session.refresh(owner)


def get_channel_by_id(session: Session, channel_id: str) -> Channel | None:
    return session.get(Channel, channel_id)


def get_channel_by_owner_id(session: Session, owner_id: str) -> Channel | None:
    return session.exec(select(Channel).where(Channel.owner_id == owner_id)).first()
