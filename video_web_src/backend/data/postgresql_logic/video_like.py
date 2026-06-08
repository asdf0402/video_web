from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from ..postgresql_table.video_like_table import VideoLike


def _count_likes(session: Session, video_id: str) -> int:
    return session.exec(
        select(func.count(col(VideoLike.id)))
        .where(VideoLike.video_id == video_id, col(VideoLike.is_like).is_(True))
    ).one()


def get_like_state(session: Session, video_id: str, user_id: str | None) -> tuple[int, bool]:
    """(좋아요 수, 현재 유저의 좋아요 여부)를 반환한다. 비로그인(user_id=None)이면 liked=False."""
    like_count = _count_likes(session, video_id)
    liked = False
    if user_id:
        liked = session.exec(
            select(VideoLike).where(
                VideoLike.user_id == user_id,
                VideoLike.video_id == video_id,
                col(VideoLike.is_like).is_(True),
            )
        ).first() is not None
    return like_count, liked


def set_like(session: Session, user_id: str, video_id: str, liked: bool) -> int:
    """liked=True면 좋아요 추가(이미 있으면 무시), False면 제거한다. 갱신 후 좋아요 수를 반환.

    (user_id, video_id) 유니크 제약이 있으므로 동시 좋아요 경합은 IntegrityError로
    걸러내고 무시한다(이미 좋아요가 있는 상태와 동일하게 수렴)."""
    existing = session.exec(
        select(VideoLike).where(VideoLike.user_id == user_id, VideoLike.video_id == video_id)
    ).first()
    if liked:
        if existing is None:
            session.add(VideoLike(user_id=user_id, video_id=video_id, is_like=True))
        elif not existing.is_like:
            existing.is_like = True
            session.add(existing)
    elif existing is not None:
        session.delete(existing)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
    return _count_likes(session, video_id)
