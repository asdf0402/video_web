"""user 도메인 데이터 접근 — 저장소별 섹션(PostgreSQL/MongoDB)으로 구성.

video.py와 같은 멀티 스토어 모듈: 각 함수는 단일 저장소만 다루고, cross-store
조합(탈퇴 시 삭제 순서 조율 등)은 services 계층의 책임이다(services.account.delete_account).
"""

import logging

from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from ..model.user import UserSignup
from .database_init.mongodb import get_database
from .tables.channel import Channel
from .tables.playlist import Playlist
from .tables.playlist_video import PlaylistVideo
from .tables.recommend import CategoryWeight, RecommendProfile
from .tables.refresh_token import RefreshToken
from .tables.subscription import Subscription
from .tables.user import User
from .tables.video_like import VideoLike
from .exceptions import AccountDeletionError, UserAlreadyExists

log = logging.getLogger(__name__)


# ── PostgreSQL: 유저 행 ─────────────────────────────────────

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


def update_password(session: Session, user: User, hashed_password: str) -> None:
    user.password = hashed_password
    session.add(user)
    session.commit()


def update_email(session: Session, user: User, new_email: str) -> None:
    # 다른 유저가 쓰는 이메일이면 거부. 본인 이메일로의 "변경"은 no-op으로 허용한다.
    if session.exec(select(User).where(User.email == new_email, User.id != user.id)).first():
        raise UserAlreadyExists("email")
    user.email = new_email
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        # pre-check와 commit 사이의 동시 가입/변경 경합.
        session.rollback()
        raise UserAlreadyExists("email")


def delete_user_rows(session: Session, user: User) -> None:
    """User와 이를 참조하는 FK 행 전부를 한 트랜잭션으로 삭제한다(순수 PostgreSQL, 동기).

    호출 시점에 유저의 영상은 이미 정리되어 있어야 한다(services.account가
    delete_video_storage로 선행 처리) — 영상이 남아 있으면 Channel 삭제가 FK에 막힌다.
    실패 시 rollback 후 AccountDeletionError를 던진다(delete_video_rows와 같은 계약).
    """
    user_id = user.id
    try:
        # 나가는 구독: 행 삭제가 확정될 때만 상대 채널 카운터를 줄인다
        # (unsubscribe와 같은 가드 — 0 밑으로 내려가지 않게).
        outgoing = session.exec(
            select(Subscription.channel_id).where(Subscription.user_id == user_id)
        ).all()
        for channel_id in outgoing:
            session.execute(
                update(Channel)
                .where(Channel.id == channel_id, Channel.subscribe_num > 0)
                .values(subscribe_num=Channel.subscribe_num - 1)
            )
        session.execute(delete(Subscription).where(Subscription.user_id == user_id))

        # 좋아요(타인 영상 포함 — 카운트는 COUNT 집계라 보정 불필요).
        session.execute(delete(VideoLike).where(VideoLike.user_id == user_id))

        # 재생목록·추천 프로필(아직 만드는 코드는 없지만 FK가 User 삭제를 막으므로 방어적 정리).
        playlist_ids = select(Playlist.id).where(Playlist.user_id == user_id)
        session.execute(delete(PlaylistVideo).where(col(PlaylistVideo.playlist_id).in_(playlist_ids)))
        session.execute(delete(Playlist).where(Playlist.user_id == user_id))
        profile_ids = select(RecommendProfile.id).where(RecommendProfile.user_id == user_id)
        session.execute(delete(CategoryWeight).where(col(CategoryWeight.profile_id).in_(profile_ids)))
        session.execute(delete(RecommendProfile).where(RecommendProfile.user_id == user_id))

        # 본인 채널: 들어오는 구독을 먼저 지우고 채널 행을 지운다(영상은 이미 정리됨).
        channel = session.exec(select(Channel).where(Channel.owner_id == user_id)).first()
        if channel is not None:
            session.execute(delete(Subscription).where(Subscription.channel_id == channel.id))
            session.delete(channel)

        # 서버측 refresh 세션 전부 폐기 → 마지막으로 User 행.
        session.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id))
        session.flush()
        session.delete(user)
        session.commit()
    except Exception:
        session.rollback()
        # 외부 저장소(MinIO/Mongo)는 이미 정리된 상태. 재시도하면 idempotent하게 수렴한다.
        log.exception("계정 행 삭제 실패 [PostgreSQL] user_id=%s", user_id)
        raise AccountDeletionError("PostgreSQL")


# ── MongoDB: 유저에 딸린 문서(댓글·시청기록·피드백) ─────────

async def delete_user_documents(user_id: str) -> None:
    """유저가 남긴 문서를 전 컬렉션에서 삭제한다(타인 영상에 단 댓글 포함).

    본인 영상에 딸린 문서는 영상 삭제(delete_video_documents)가 video_id 기준으로
    이미 지웠을 수 있다 — delete_many는 idempotent라 중복 호출이 안전하다.
    """
    db = get_database()
    await db.comments.delete_many({"user_id": user_id})
    await db.watch_history.delete_many({"user_id": user_id})
    await db.user_feedback.delete_many({"user_id": user_id})
