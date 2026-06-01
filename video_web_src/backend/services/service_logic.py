from fastapi import HTTPException
from sqlmodel import Session

from ..data import minio_logic as minio, postgresql_logic as postgresql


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

    variants = postgresql.get_video_variants(session, video_id)
    qualities = [
        {"resolution": v.resolution, "url": minio.get_video_url(v.minio_key)}
        for v in variants
    ]
    # 기본 재생 URL: video.minio_key(최고화질). 없으면 변형 목록 첫 항목으로 대체.
    if video.minio_key:
        default_url = minio.get_video_url(video.minio_key)
    else:
        default_url = qualities[0]["url"] if qualities else None

    # 조회수 증가(가벼운 단일 UPDATE).
    video.view_count += 1
    session.add(video)
    session.commit()

    owner = postgresql.get_user_by_id(session, channel.owner_id) if channel else None
    return {
        "id": video.id,
        "title": video.title,
        "description": video.description,
        "views": video.view_count,
        "uploaded_at": video.uploaded_at,
        "duration_sec": video.duration_sec,
        "channel_id": video.channel_id,
        "channel_name": owner.name if owner else "",
        "channel_avatar": minio.get_avatar_url(owner.avatar_url) if owner and owner.avatar_url else None,
        "default_url": default_url,
        "qualities": qualities,
    }
