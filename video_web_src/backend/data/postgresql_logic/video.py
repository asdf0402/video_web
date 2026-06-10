import logging

from sqlalchemy import func, update
from sqlmodel import Session, col, select

from ..exceptions import VideoDeletionError
from ..postgresql_table.channel_table import Channel
from ..postgresql_table.playlist_video_table import PlaylistVideo
from ..postgresql_table.user_table import User
from ..postgresql_table.video_like_table import VideoLike
from ..postgresql_table.video_table import Video
from ..postgresql_table.video_variant_table import VideoVariant

log = logging.getLogger(__name__)


def get_video_by_id(session: Session, video_id: str) -> Video | None:
    return session.get(Video, video_id)


def increment_view_count(video_id: str):
    # 원자적 단일 UPDATE로 갱신 유실(race)을 막는다. 자체 세션을 여는 이유는
    # 요청 세션이 응답 직후 닫혀 BackgroundTask에서 재사용할 수 없기 때문.
    from ..postgresql_init import postgresql_engine

    with Session(postgresql_engine) as session:
        session.execute(
            update(Video).where(Video.id == video_id).values(view_count=Video.view_count + 1)
        )
        session.commit()


def get_video_variants(session: Session, video_id: str) -> list[VideoVariant]:
    return session.exec(
        select(VideoVariant)
        .where(VideoVariant.video_id == video_id)
        .order_by(col(VideoVariant.resolution).desc())
    ).all()


def get_channel_videos_page(session: Session, channel_id: str, page: int = 1, page_size: int = 12):
    offset = (page - 1) * page_size
    total = session.exec(
        select(func.count(Video.id)).where(Video.channel_id == channel_id)
    ).one()
    videos = session.exec(
        select(Video)
        .where(Video.channel_id == channel_id)
        .order_by(Video.uploaded_at.desc())
        .offset(offset)
        .limit(page_size)
    ).all()
    return videos, total


def get_public_videos_page(session: Session, page: int = 1, page_size: int = 12):
    offset = (page - 1) * page_size
    # 처리 완료(ready)된 공개 영상만 노출한다(처리중/실패 영상은 홈에서 숨김).
    total = session.exec(
        select(func.count(Video.id))
        .where(Video.visibility == "public", Video.status == "ready")
    ).one()
    videos = session.exec(
        select(Video)
        .where(Video.visibility == "public", Video.status == "ready")
        .order_by(Video.uploaded_at.desc())
        .offset(offset)
        .limit(page_size)
    ).all()
    channel_ids = {v.channel_id for v in videos}
    channel_names: dict[str, str] = {}
    channel_avatars: dict[str, str | None] = {}
    if channel_ids:
        # Channel⨝User 단일 JOIN으로 채널명·아바타를 한 번에 가져온다(채널마다
        # User를 개별 조회하던 N+1 제거). owner_id는 unique FK라 JOIN이 가볍다.
        rows = session.exec(
            select(Channel.id, User.name, User.avatar_url)
            .join(User, col(Channel.owner_id) == col(User.id))
            .where(col(Channel.id).in_(list(channel_ids)))
        ).all()
        for ch_id, name, avatar in rows:
            channel_names[ch_id] = name
            channel_avatars[ch_id] = avatar
    return videos, channel_names, channel_avatars, total


def delete_video_rows(session: Session, video: Video) -> None:
    """Video와 이를 참조하는 FK 행을 한 트랜잭션으로 삭제한다(순수 PostgreSQL, 동기).

    cross-store 정리(MinIO/MongoDB)와 권한 검사·삭제 순서 조율은 상위 services 계층이
    담당한다(services.video.delete_video_owned). 이 함수는 PostgreSQL 행 삭제만 책임지며,
    실패 시 도메인 예외 VideoDeletionError를 던진다(HTTP는 알지 않는다).
    """
    video_id = video.id
    try:
        # Video를 참조하는 FK 행을 먼저 지운다(캐스케이드 미설정 → 명시 삭제 필요).
        # ORM relationship이 없어 삭제 순서가 자동 보장되지 않으므로 flush로 먼저 확정한다.
        for variant in session.exec(
            select(VideoVariant).where(VideoVariant.video_id == video_id)
        ).all():
            session.delete(variant)
        for like in session.exec(
            select(VideoLike).where(VideoLike.video_id == video_id)
        ).all():
            session.delete(like)
        for pv in session.exec(
            select(PlaylistVideo).where(PlaylistVideo.video_id == video_id)
        ).all():
            session.delete(pv)
        session.flush()
        session.delete(video)
        session.commit()
    except Exception:
        session.rollback()
        # 외부 객체/문서는 이미 삭제된 tombstone 상태. 재시도하면 idempotent하게 정리된다.
        log.exception("영상 행 삭제 실패 [PostgreSQL] video_id=%s", video_id)
        raise VideoDeletionError("PostgreSQL")
