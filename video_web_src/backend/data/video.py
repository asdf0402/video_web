"""video 도메인 데이터 접근 — 저장소별 섹션(PostgreSQL/MongoDB/MinIO)으로 구성.

각 함수는 단일 저장소만 다룬다. cross-store 조합(삭제 순서 조율 등)은 services 계층의
책임이다(services.video.delete_video_owned). 함수명이 저장소를 드러낸다:
delete_video_rows(PG) / delete_video_documents(Mongo) / delete_video_objects(MinIO).
"""

import logging

from fastapi import UploadFile
from sqlalchemy import func, update
from sqlmodel import Session, col, select

from .database_init.minio import BUCKET_NAME, get_minio_client
from .database_init.mongodb import get_database
from .exceptions import VideoDeletionError
from .objects import ALLOWED_IMAGE_TYPES, MAX_IMAGE_BYTES, LimitedReader, get_presigned_url
from .tables.channel import Channel
from .tables.playlist_video import PlaylistVideo
from .tables.subscription import Subscription
from .tables.user import User
from .tables.video import Video
from .tables.video_like import VideoLike
from .tables.video_variant import VideoVariant

log = logging.getLogger(__name__)


# ── PostgreSQL: 영상 행(메타데이터) ─────────────────────────

def get_video_by_id(session: Session, video_id: str) -> Video | None:
    return session.get(Video, video_id)


def increment_view_count(video_id: str):
    # 원자적 단일 UPDATE로 갱신 유실(race)을 막는다. 자체 세션을 여는 이유는
    # 요청 세션이 응답 직후 닫혀 BackgroundTask에서 재사용할 수 없기 때문.
    from .database_init.postgresql import postgresql_engine

    with Session(postgresql_engine) as session:
        session.execute(
            update(Video).where(Video.id == video_id).values(view_count=Video.view_count + 1)
        )
        session.commit()


def update_video_fields(session: Session, video: Video, *, title: str | None = None,
                        description: str | None = None, visibility: str | None = None) -> Video:
    """None이 아닌 필드만 갱신한다(PATCH). 커밋 후 갱신된 행을 반환한다."""
    if title is not None:
        video.title = title
    if description is not None:
        video.description = description
    if visibility is not None:
        video.visibility = visibility
    session.add(video)
    session.commit()
    session.refresh(video)
    return video


def get_video_variants(session: Session, video_id: str) -> list[VideoVariant]:
    return session.exec(
        select(VideoVariant)
        .where(VideoVariant.video_id == video_id)
        .order_by(col(VideoVariant.resolution).desc())
    ).all()


def get_channel_videos_page(session: Session, channel_id: str, page: int = 1, page_size: int = 12,
                            *, public_only: bool = False):
    """채널의 영상 한 페이지 + 총 개수(count와 select가 같은 조건을 공유해 total 정합 보장).

    public_only=True면 공개+ready 영상만 노출한다(get_public_videos_page와 같은 기준) —
    채널 페이지를 방문자가 볼 때. 소유자(채널 관리 탭)는 False로 전체를 본다.
    """
    offset = (page - 1) * page_size
    conditions = [Video.channel_id == channel_id]
    if public_only:
        conditions += [Video.visibility == "public", Video.status == "ready"]
    total = session.exec(
        select(func.count(Video.id)).where(*conditions)
    ).one()
    videos = session.exec(
        select(Video)
        .where(*conditions)
        .order_by(Video.uploaded_at.desc())
        .offset(offset)
        .limit(page_size)
    ).all()
    return videos, total


def get_channel_meta(session: Session, channel_ids) -> tuple[dict[str, str], dict[str, str | None]]:
    """채널명·아바타를 Channel⨝User 단일 JOIN으로 한 번에 가져온다(N+1 제거).

    owner_id는 unique FK라 JOIN이 가볍다. 홈 피드(최신순/개인화) 양쪽이 공유한다.
    """
    channel_names: dict[str, str] = {}
    channel_avatars: dict[str, str | None] = {}
    channel_ids = list(channel_ids)
    if channel_ids:
        rows = session.exec(
            select(Channel.id, User.name, User.avatar_url)
            .join(User, col(Channel.owner_id) == col(User.id))
            .where(col(Channel.id).in_(channel_ids))
        ).all()
        for ch_id, name, avatar in rows:
            channel_names[ch_id] = name
            channel_avatars[ch_id] = avatar
    return channel_names, channel_avatars


def get_channel_video_ids(session: Session, channel_id: str) -> list[str]:
    """한 채널의 전체 영상 id 목록(상태 무관 — 계정 탈퇴 시 전수 정리용)."""
    return session.exec(select(Video.id).where(Video.channel_id == channel_id)).all()


def get_channel_total_views(session: Session, channel_id: str) -> int:
    """채널 전체 영상의 조회수 합(채널 소개 탭의 '총 조회수'용)."""
    return session.exec(
        select(func.coalesce(func.sum(Video.view_count), 0))
        .where(Video.channel_id == channel_id)
    ).one()


def get_public_videos_page(session: Session, page: int = 1, page_size: int = 12,
                           category_id: int | None = None, *, subscriber_id: str | None = None):
    offset = (page - 1) * page_size
    # 처리 완료(ready)된 공개 영상만 노출한다(처리중/실패 영상은 홈에서 숨김).
    conditions = [Video.visibility == "public", Video.status == "ready"]
    if category_id is not None:
        conditions.append(Video.category_id == category_id)
    if subscriber_id is not None:
        subscribed_channels = select(Subscription.channel_id).where(
            Subscription.user_id == subscriber_id
        )
        conditions.append(Video.channel_id.in_(subscribed_channels))
    total = session.exec(
        select(func.count(Video.id)).where(*conditions)
    ).one()
    videos = session.exec(
        select(Video)
        .where(*conditions)
        .order_by(Video.uploaded_at.desc(), Video.id.desc())
        .offset(offset)
        .limit(page_size)
    ).all()
    channel_names, channel_avatars = get_channel_meta(session, {v.channel_id for v in videos})
    return videos, channel_names, channel_avatars, total


def get_candidate_pool(session: Session, limit: int = 500) -> list[Video]:
    """개인화 재랭킹용 후보풀 — 공개·ready 영상을 최신순으로 상한까지 가져온다.

    추천 검색/랭킹 비용을 풀 크기로 한정한다. 검색 임베딩이 없는(학습 이후 업로드된)
    영상도 여기 포함되어, 피드 서비스가 랭킹 뒤 최신순 잔여로 노출할 수 있다.
    """
    return session.exec(
        select(Video)
        .where(Video.visibility == "public", Video.status == "ready")
        .order_by(Video.uploaded_at.desc())
        .limit(limit)
    ).all()


def get_videos_by_ids(session: Session, video_ids) -> dict[str, Video]:
    """주어진 id들의 Video를 한 번에 조회해 id→Video dict로 반환한다(개인화 피드 페이지 조립용).

    캐시된 정렬 결과(video_id 리스트)에서 한 페이지를 잘라 실제 행을 채울 때 쓴다. 그 사이
    삭제된 id는 결과 dict에 없으므로 호출자가 건너뛴다.
    """
    video_ids = list(video_ids)
    if not video_ids:
        return {}
    rows = session.exec(select(Video).where(col(Video.id).in_(video_ids))).all()
    return {v.id: v for v in rows}


def get_like_counts(session: Session, video_ids) -> dict[str, int]:
    """video_id → 좋아요 수(is_like=true) 집계. 추천 후보의 item 수치 피처에 쓰인다."""
    video_ids = list(video_ids)
    if not video_ids:
        return {}
    rows = session.exec(
        select(VideoLike.video_id, func.count(VideoLike.id))
        .where(col(VideoLike.video_id).in_(video_ids), col(VideoLike.is_like).is_(True))
        .group_by(col(VideoLike.video_id))
    ).all()
    return {vid: count for vid, count in rows}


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


# ── MongoDB: 영상에 딸린 문서(댓글·시청기록·피드백) ─────────

async def delete_video_documents(video_id: str) -> None:
    db = get_database()
    await db.comments.delete_many({"video_id": video_id})
    await db.watch_history.delete_many({"video_id": video_id})
    await db.user_feedback.delete_many({"video_id": video_id})


# ── MinIO: 영상 객체(원본·화질별 변형·썸네일) ───────────────

RAW_SUFFIX = "raw"


def get_video_url(object_key: str, expires_hours: int = 6) -> str:
    """재생용 presigned URL. 일시정지/탐색 대비 만료를 길게 둔다."""
    return get_presigned_url(object_key, expires_hours=expires_hours)


def raw_key(video_id: str) -> str:
    return f"videos/{video_id}/{RAW_SUFFIX}"


def upload_raw_object(video_id: str, fileobj, content_type: str | None = None) -> str:
    """업로드된 원본을 변환 전 그대로 MinIO에 보존한다(백그라운드 트랜스코딩이 받아감).

    fileobj는 read()를 지원하는 파일류 객체. 크기 제한을 거는 래퍼를 그대로 넘기면
    제한 초과 시 래퍼가 예외를 던지고 boto3가 멀티파트 업로드를 중단한다.
    """
    key = raw_key(video_id)
    get_minio_client().upload_fileobj(
        fileobj,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": content_type or "application/octet-stream"},
    )
    return key


def upload_video_variant(video_id: str, resolution: int, local_path: str) -> str:
    """변환된 화질별 mp4(로컬 경로)를 MinIO에 올리고 키를 반환한다."""
    key = f"videos/{video_id}/{resolution}p.mp4"
    get_minio_client().upload_file(
        local_path,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": "video/mp4"},
    )
    return key


def upload_thumbnail_path(video_id: str, local_path: str) -> str:
    """자동 추출한 썸네일(로컬 jpg 경로)을 MinIO에 올리고 키를 반환한다."""
    key = f"videos/{video_id}/thumbnail.jpg"
    get_minio_client().upload_file(
        local_path,
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": "image/jpeg"},
    )
    return key


def upload_thumbnail_object(video_id: str, upload_file: UploadFile) -> str:
    # 클라이언트 content_type을 화이트리스트로 검증하고, 확장자/ContentType은
    # 클라이언트 파일명이 아니라 검증된 맵에서 정한 값으로 강제한다.
    content_type = upload_file.content_type or ""
    ext = ALLOWED_IMAGE_TYPES.get(content_type)
    if ext is None:
        raise ValueError(f"지원하지 않는 썸네일 형식입니다: {content_type or 'unknown'}")
    key = f"videos/{video_id}/thumbnail{ext}"
    # 크기 상한 초과 시 LimitedReader가 ObjectTooLarge를 던진다(HTTP 매핑은 services).
    get_minio_client().upload_fileobj(
        LimitedReader(upload_file.file, MAX_IMAGE_BYTES),
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": content_type},
    )
    return key


def delete_video_objects(video_id: str) -> None:
    client = get_minio_client()
    prefix = f"videos/{video_id}/"
    paginator = client.get_paginator("list_objects_v2")
    keys = [
        obj["Key"]
        for page in paginator.paginate(Bucket=BUCKET_NAME, Prefix=prefix)
        for obj in page.get("Contents", [])
    ]
    if keys:
        result = client.delete_objects(
            Bucket=BUCKET_NAME,
            Delete={"Objects": [{"Key": k} for k in keys]},
        )
        errors = result.get("Errors", [])
        if errors:
            for err in errors:
                log.error("MinIO 객체 삭제 실패: %s", err)
            raise RuntimeError("MinIO 객체 일부 삭제 실패")
