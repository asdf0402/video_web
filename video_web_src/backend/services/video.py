from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlmodel import Session

from ..cache import TTLCache
from ..data import minio_logic as minio, postgresql_logic as postgresql

# 홈 글로벌 피드는 누가 보든 내용이 같으므로 모든 유저가 공유하는 캐시에 담는다.
# 키는 page(page_size는 항상 12 고정). presigned URL 만료(1h)보다 TTL이 짧아
# 캐시된 URL이 만료될 일은 없다. 새 업로드는 최대 TTL 뒤 자연 반영된다.
_feed_cache = TTLCache(ttl_seconds=30)


def get_videos_feed(session: Session, page: int = 1) -> dict:
    """홈 글로벌 피드 한 페이지를 직렬화 가능한 dict로 반환한다. 누가 보든 동일한
    피드이므로 page 키로 모든 유저가 공유하는 캐시에 담는다(read-through)."""
    cached = _feed_cache.get(page)
    if cached is not None:
        return cached
    videos, channel_names, channel_avatars, total = postgresql.get_public_videos_page(session, page)
    result = {
        "videos": [
            {
                "id": v.id,
                "title": v.title,
                "channel_id": v.channel_id,
                "channel_name": channel_names.get(v.channel_id, ""),
                "channel_avatar": (
                    minio.get_presigned_url(channel_avatars[v.channel_id])
                    if channel_avatars.get(v.channel_id)
                    else None
                ),
                "thumbnail_url": minio.get_presigned_url(v.thumbnail_key) if v.thumbnail_key else None,
                "views": v.view_count,
                "uploaded_at": v.uploaded_at.isoformat(),
            }
            for v in videos
        ],
        "total": total,
        "page": page,
    }
    _feed_cache.set(page, result)
    return result


def get_playback_data(session: Session, video_id: str, current_user) -> dict:
    """재생에 필요한 메타데이터와 화질별 presigned URL을 반환한다.

    브라우저 <video>가 MinIO에서 직접 받도록 presigned URL을 내려준다(MinIO가
    Range 요청을 처리하므로 구간 탐색이 가능). private 영상은 채널 소유자에게만
    노출하고, 그 외에는 존재 자체를 숨기려고 404를 돌려준다.
    """
    video = postgresql.get_video_by_id(session, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")

    channel = postgresql.get_channel_by_id(session, video.channel_id)

    if video.visibility == "private":
        if current_user is None or channel is None or channel.owner_id != current_user.id:
            raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")

    # 아직 변환 전/중이거나 실패한 영상은 재생할 변형이 없으므로 상태만 알려준다.
    # (프론트는 processing이면 안내 후 폴링, failed면 실패 메시지를 띄운다.)
    if video.status != "ready":
        return {
            "id": video.id,
            "title": video.title,
            "status": video.status,
            "default_url": None,
            "qualities": [],
        }

    variants = postgresql.get_video_variants(session, video_id)
    qualities = [
        {"resolution": v.resolution, "url": minio.get_video_url(v.minio_key)}
        for v in variants
    ]
    # 기본 재생 URL: video.minio_key(최고화질)는 이미 qualities에 포함된 동일 객체이므로
    # 그 presign을 재사용한다(서명 1회 절약). 매칭이 없을 때만 따로 서명한다.
    url_by_key = {v.minio_key: q["url"] for v, q in zip(variants, qualities)}
    if video.minio_key:
        default_url = url_by_key.get(video.minio_key) or minio.get_video_url(video.minio_key)
    else:
        default_url = qualities[0]["url"] if qualities else None

    owner = postgresql.get_user_by_id(session, channel.owner_id) if channel else None
    like_count, liked = postgresql.get_like_state(
        session, video_id, current_user.id if current_user else None
    )
    return {
        "id": video.id,
        "title": video.title,
        "status": video.status,
        "description": video.description,
        "views": video.view_count,  # DB에 저장된 실제값. 증가분은 응답 후 백그라운드에서 집계.
        "uploaded_at": video.uploaded_at,
        "duration_sec": video.duration_sec,
        "channel_id": video.channel_id,
        "channel_name": owner.name if owner else "",
        "channel_avatar": minio.get_presigned_url(owner.avatar_url) if owner and owner.avatar_url else None,
        "default_url": default_url,
        "qualities": qualities,
        "like_count": like_count,
        "liked": liked,
    }


def set_video_like(session: Session, video_id: str, current_user, liked: bool) -> dict:
    """현재 유저의 좋아요를 추가/제거한다. 없는 영상이면 404. 갱신된 상태를 반환한다."""
    if postgresql.get_video_by_id(session, video_id) is None:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")
    like_count = postgresql.set_like(session, current_user.id, video_id, liked)
    return {"liked": liked, "like_count": like_count}


async def delete_video_owned(session: Session, video_id: str, current_user):
    """채널 소유자만 자신의 영상을 삭제할 수 있도록 권한을 검사한 뒤 정리한다."""
    # 권한 검사용 동기 DB 읽기는 한 번의 스레드풀 hop으로 묶어 이벤트 루프를 막지 않는다.
    video, channel = await run_in_threadpool(_load_video_and_channel, session, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")
    if channel is None or channel.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="삭제 권한이 없습니다.")
    await postgresql.delete_video(session, video_id)
    # 삭제된 영상이 캐시된 피드에 깨진 썸네일 카드로 남지 않도록 즉시 무효화한다.
    _feed_cache.clear()


def _load_video_and_channel(session: Session, video_id: str):
    """삭제 권한 검사에 필요한 video·channel을 함께 조회한다(동기 — 스레드풀에서 호출)."""
    video = postgresql.get_video_by_id(session, video_id)
    if video is None:
        return None, None
    channel = postgresql.get_channel_by_id(session, video.channel_id)
    return video, channel
