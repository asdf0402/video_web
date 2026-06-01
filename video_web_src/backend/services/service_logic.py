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
    return {
        "id": video.id,
        "title": video.title,
        "status": video.status,
        "description": video.description,
        "views": video.view_count + 1,  # 조회수 증가는 응답 후 백그라운드 집계 → 현재 조회 분 반영
        "uploaded_at": video.uploaded_at,
        "duration_sec": video.duration_sec,
        "channel_id": video.channel_id,
        "channel_name": owner.name if owner else "",
        "channel_avatar": minio.get_avatar_url(owner.avatar_url) if owner and owner.avatar_url else None,
        "default_url": default_url,
        "qualities": qualities,
    }


async def delete_video_owned(session: Session, video_id: str, current_user):
    """채널 소유자만 자신의 영상을 삭제할 수 있도록 권한을 검사한 뒤 정리한다."""
    video = postgresql.get_video_by_id(session, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")
    channel = postgresql.get_channel_by_id(session, video.channel_id)
    if channel is None or channel.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="삭제 권한이 없습니다.")
    await postgresql.delete_video(session, video_id)
