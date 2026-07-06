"""playlist 도메인 데이터 접근 — PostgreSQL 전용(Playlist/PlaylistVideo).

권한 검사·HTTP 매핑은 services 계층(services.playlist)의 책임이다.
"""

import logging

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from .tables.playlist import Playlist
from .tables.playlist_video import PlaylistVideo

log = logging.getLogger(__name__)


def create_playlist(session: Session, user_id: str, name: str, is_public: bool = False) -> Playlist:
    playlist = Playlist(user_id=user_id, name=name, is_public=is_public)
    session.add(playlist)
    session.commit()
    session.refresh(playlist)
    return playlist


def get_playlist_by_id(session: Session, playlist_id: int) -> Playlist | None:
    return session.get(Playlist, playlist_id)


def get_user_playlists(session: Session, user_id: str, public_only: bool = False) -> list[Playlist]:
    stmt = select(Playlist).where(Playlist.user_id == user_id)
    if public_only:
        stmt = stmt.where(col(Playlist.is_public).is_(True))
    return session.exec(stmt.order_by(col(Playlist.id).desc())).all()


def get_playlist_video_counts(session: Session, playlist_ids) -> dict[int, int]:
    """playlist_id → 담긴 영상 수. 목록 카드의 'N개 영상' 표기용(단일 GROUP BY)."""
    playlist_ids = list(playlist_ids)
    if not playlist_ids:
        return {}
    rows = session.exec(
        select(PlaylistVideo.playlist_id, func.count(PlaylistVideo.video_id))
        .where(col(PlaylistVideo.playlist_id).in_(playlist_ids))
        .group_by(col(PlaylistVideo.playlist_id))
    ).all()
    return {pid: count for pid, count in rows}


def get_playlist_video_ids(session: Session, playlist_id: int) -> list[str]:
    return session.exec(
        select(PlaylistVideo.video_id)
        .where(PlaylistVideo.playlist_id == playlist_id)
        .order_by(col(PlaylistVideo.sort_order))
    ).all()


def get_playlist_ids_containing(session: Session, user_id: str, video_id: str) -> set[int]:
    """해당 유저의 재생목록 중 video_id를 담고 있는 id 집합(저장 모달 체크 상태를 단일 쿼리로)."""
    rows = session.exec(
        select(PlaylistVideo.playlist_id)
        .join(Playlist, col(PlaylistVideo.playlist_id) == col(Playlist.id))
        .where(Playlist.user_id == user_id, PlaylistVideo.video_id == video_id)
    ).all()
    return set(rows)


def add_video_to_playlist(session: Session, playlist_id: int, video_id: str) -> bool:
    """재생목록 끝(sort_order 최댓값+1)에 영상을 추가한다. 이미 있으면 False(멱등 no-op)."""
    max_order = session.exec(
        select(func.coalesce(func.max(PlaylistVideo.sort_order), -1))
        .where(PlaylistVideo.playlist_id == playlist_id)
    ).one()
    try:
        session.add(PlaylistVideo(playlist_id=playlist_id, video_id=video_id,
                                  sort_order=max_order + 1))
        session.commit()
        return True
    except IntegrityError:
        session.rollback()
        return False


def remove_video_from_playlist(session: Session, playlist_id: int, video_id: str) -> bool:
    row = session.get(PlaylistVideo, (playlist_id, video_id))
    if row is None:
        return False
    session.delete(row)
    session.commit()
    return True


def delete_playlist_rows(session: Session, playlist: Playlist) -> None:
    """PlaylistVideo → Playlist 순으로 한 트랜잭션 삭제(PG 전용이라 cross-store 정리 없음)."""
    try:
        for pv in session.exec(
            select(PlaylistVideo).where(PlaylistVideo.playlist_id == playlist.id)
        ).all():
            session.delete(pv)
        session.flush()
        session.delete(playlist)
        session.commit()
    except Exception:
        session.rollback()
        log.exception("재생목록 삭제 실패 [PostgreSQL] playlist_id=%s", playlist.id)
        raise
