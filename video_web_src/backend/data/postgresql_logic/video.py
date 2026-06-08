import logging

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, update
from sqlmodel import Session, col, select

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


async def delete_video(session: Session, video_id: str):
    # SPEC "영상 삭제 시 주의": 외부 저장소(MinIO → MongoDB)를 먼저 정리하고, 소스 오브
    # 트루스인 PostgreSQL을 마지막에 커밋한다. MinIO·MongoDB 삭제는 idempotent(존재하지
    # 않는 객체/문서 삭제는 no-op)하므로, 어느 외부 단계가 실패해도 PG 레코드가 남아 같은
    # video_id로 안전하게 재시도할 수 있다. 마지막 PG 커밋만 실패하면 객체가 이미 지워진
    # tombstone 레코드가 남는데, 이 역시 재시도 시 idempotent 외부 삭제 후 정리된다.
    from .. import minio_logic as minio, mongodb_logic as mongodb

    # 존재 확인은 가장 먼저. 레코드는 권한 검사 및 재시도를 위해 마지막까지 유지한다.
    video = session.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")

    # 동기 boto3 네트워크 호출이라 이벤트 루프를 막지 않도록 스레드풀에서 실행한다
    # (이 라우트는 MongoDB await 때문에 async지만, sync I/O는 다른 라우트와 동일하게 오프로드).
    try:
        await run_in_threadpool(minio.delete_video_objects, video_id)
    except Exception:
        log.exception("delete_video 실패 [MinIO] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (MinIO)")

    try:
        await mongodb.delete_video_documents(video_id)
    except Exception:
        log.exception("delete_video 실패 [MongoDB] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (MongoDB)")

    # 동기 DB 삭제·커밋도 스레드풀에서 실행한다(헬퍼가 자체적으로 rollback/HTTPException 처리).
    await run_in_threadpool(_delete_video_rows, session, video)


def _delete_video_rows(session: Session, video: Video) -> None:
    """Video와 이를 참조하는 FK 행을 한 트랜잭션으로 삭제한다(동기 — 스레드풀에서 호출)."""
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
        log.exception("delete_video 실패 [PostgreSQL] video_id=%s", video_id)
        raise HTTPException(status_code=500, detail="영상 삭제 중 오류가 발생했습니다. (PostgreSQL)")
