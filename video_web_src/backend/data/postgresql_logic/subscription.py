from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from ..postgresql_table.channel_table import Channel
from ..postgresql_table.subscription_table import Subscription


def _subscribe_num(session: Session, channel_id: str) -> int:
    channel = session.get(Channel, channel_id)
    return channel.subscribe_num if channel else 0


def is_subscribed(session: Session, user_id: str | None, channel_id: str) -> bool:
    if not user_id:
        return False
    return session.get(Subscription, (user_id, channel_id)) is not None


def subscribe(session: Session, user_id: str, channel_id: str) -> int:
    """채널을 구독한다(이미 구독 중이면 무시). 구독 행 추가와 Channel.subscribe_num 증가를
    한 트랜잭션으로 묶어 카운터 정합성을 지킨다. 갱신 후 구독자 수를 반환."""
    if session.get(Subscription, (user_id, channel_id)) is None:
        session.add(Subscription(user_id=user_id, channel_id=channel_id))
        session.execute(
            update(Channel)
            .where(Channel.id == channel_id)
            .values(subscribe_num=Channel.subscribe_num + 1)
        )
        try:
            session.commit()
        except IntegrityError:
            # 동시 구독 경합: 다른 요청이 먼저 구독 행을 넣었다 → 무시(이미 구독 상태로 수렴).
            session.rollback()
    return _subscribe_num(session, channel_id)


def unsubscribe(session: Session, user_id: str, channel_id: str) -> int:
    """구독을 취소한다(구독 중이 아니면 무시). 갱신 후 구독자 수를 반환.

    구독 행이 '실제로 삭제됐을 때만'(rowcount) subscribe_num을 감소시킨다. 같은 유저의 동시
    구독취소 두 건이 같은 행을 보고 각각 카운터를 줄여 드리프트가 나던 문제를 막는다 — 삭제는
    한 트랜잭션에서만 성공하고, 나머지는 rowcount 0이라 카운터를 건드리지 않는다. ORM
    session.delete 대신 Core DELETE를 쓰는 이유이기도 하다(이미 지워진 행을 삭제해도 예외
    없이 rowcount 0). subscribe()가 INSERT 성공 시에만 +1 하는 것과 대칭이다."""
    deleted = session.execute(
        delete(Subscription).where(
            Subscription.user_id == user_id,
            Subscription.channel_id == channel_id,
        )
    ).rowcount
    if deleted:
        # subscribe_num이 0 밑으로 내려가지 않도록 가드한다(방어적).
        session.execute(
            update(Channel)
            .where(Channel.id == channel_id, Channel.subscribe_num > 0)
            .values(subscribe_num=Channel.subscribe_num - 1)
        )
    session.commit()
    return _subscribe_num(session, channel_id)
