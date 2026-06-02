import logging

from fastapi import HTTPException
from sqlmodel import Session

from ..data import minio_logic as minio, postgresql_logic as postgresql
from ..model import ChannelCreateForm

log = logging.getLogger(__name__)


def create_channel(session: Session, current_user, form: ChannelCreateForm) -> dict:
    """로그인 사용자 소유의 채널을 생성한다. 아바타가 첨부되면 MinIO에 올리고 소유 유저의
    avatar_url(=프로필 아바타)을 갱신한다. 채널 아바타는 유저 아바타와 단일 소스로 공유된다."""
    channel = postgresql.create_channel(session, current_user.id)
    if form.avatar and form.avatar.filename:
        key = minio.upload_user_avatar(current_user.id, form.avatar)
        owner = postgresql.get_user_by_id(session, current_user.id)
        if owner:
            owner.avatar_url = key
            session.add(owner)
            session.commit()
    return {"id": channel.id, "name": current_user.name, "owner_id": channel.owner_id}


def get_channel_data(session: Session, channel_id: str, page: int, current_user) -> dict:
    """채널 상세 + 동영상 페이지를 조합한 응답 데이터를 만든다. 없는 채널이면 404."""
    channel = postgresql.get_channel_by_id(session, channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="채널을 찾을 수 없습니다.")

    owner = postgresql.get_user_by_id(session, channel.owner_id)
    videos, total = postgresql.get_channel_videos_page(session, channel.id, page)
    return {
        "id": channel.id,
        "name": owner.name if owner else "",
        "description": channel.description,
        "owner_id": channel.owner_id,
        "created_at": channel.created_at,
        "video_count": total,
        "avatar_url": minio.get_presigned_url(owner.avatar_url) if owner and owner.avatar_url else None,
        "subscribe_num": channel.subscribe_num,
        "is_owner": current_user is not None and channel.owner_id == current_user.id,
        "videos": [
            {
                "id": v.id,
                "title": v.title,
                "thumbnail_url": minio.get_presigned_url(v.thumbnail_key) if v.thumbnail_key else None,
                "views": v.view_count,
                "uploaded_at": v.uploaded_at,
                "status": v.status,
            }
            for v in videos
        ],
        "total": total,
        "page": page,
    }
