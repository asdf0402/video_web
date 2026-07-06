from fastapi import HTTPException
from sqlmodel import Session

from ..data import (
    channel as channel_data,
    playlist as playlist_data,
    video as video_data,
)
from ..model import PlaylistCreateForm
from .video import _serialize_video_cards


def create_playlist(session: Session, current_user, form: PlaylistCreateForm) -> dict:
    playlist = playlist_data.create_playlist(session, current_user.id, form.name, form.is_public)
    return {
        "id": playlist.id,
        "name": playlist.name,
        "is_public": playlist.is_public,
        "video_count": 0,
    }


def get_my_playlists(session: Session, current_user, video_id: str | None = None) -> dict:
    """내 재생목록 목록. video_id가 있으면(플레이어 저장 모달) 항목별 포함 여부를 함께 내려준다."""
    playlists = playlist_data.get_user_playlists(session, current_user.id)
    counts = playlist_data.get_playlist_video_counts(session, [p.id for p in playlists])
    containing = (
        playlist_data.get_playlist_ids_containing(session, current_user.id, video_id)
        if video_id is not None else None
    )
    return {
        "playlists": [
            {
                "id": p.id,
                "name": p.name,
                "is_public": p.is_public,
                "video_count": counts.get(p.id, 0),
                "contains_video": (p.id in containing) if containing is not None else None,
            }
            for p in playlists
        ]
    }


def _load_owned_playlist(session: Session, playlist_id: int, current_user):
    """소유권 검사 공통 헬퍼 — 없으면 404, 남의 것이면 403 (delete_video_owned 패턴)."""
    playlist = playlist_data.get_playlist_by_id(session, playlist_id)
    if playlist is None:
        raise HTTPException(status_code=404, detail="재생목록을 찾을 수 없습니다.")
    if playlist.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="권한이 없습니다.")
    return playlist


def delete_playlist_owned(session: Session, playlist_id: int, current_user) -> None:
    playlist = _load_owned_playlist(session, playlist_id, current_user)
    playlist_data.delete_playlist_rows(session, playlist)


def set_playlist_video(session: Session, playlist_id: int, video_id: str,
                       current_user, add: bool) -> dict:
    """내 재생목록에 영상을 추가/제거한다(추가는 멱등). 갱신된 포함 상태·개수를 반환한다."""
    _load_owned_playlist(session, playlist_id, current_user)
    if add:
        if video_data.get_video_by_id(session, video_id) is None:
            raise HTTPException(status_code=404, detail="영상을 찾을 수 없습니다.")
        playlist_data.add_video_to_playlist(session, playlist_id, video_id)
    else:
        playlist_data.remove_video_from_playlist(session, playlist_id, video_id)
    counts = playlist_data.get_playlist_video_counts(session, [playlist_id])
    return {
        "playlist_id": playlist_id,
        "video_id": video_id,
        "contains": add,
        "video_count": counts.get(playlist_id, 0),
    }


def get_playlist_detail(session: Session, playlist_id: int, current_user) -> dict:
    """재생목록 상세(+영상 카드). 비공개는 소유자 외에게 존재를 숨긴다(404).

    담긴 영상 중 ready가 아니거나, private인데 열람자가 그 영상 채널의 소유자가 아닌
    것은 카드에서 제외한다(공개 재생목록을 통해 비공개 영상이 새는 것 방지 —
    get_playback_data의 private 규칙과 동일). video_count는 노출 가능한 개수다.
    """
    playlist = playlist_data.get_playlist_by_id(session, playlist_id)
    if playlist is None:
        raise HTTPException(status_code=404, detail="재생목록을 찾을 수 없습니다.")
    is_owner = current_user is not None and playlist.user_id == current_user.id
    if not playlist.is_public and not is_owner:
        raise HTTPException(status_code=404, detail="재생목록을 찾을 수 없습니다.")

    video_ids = playlist_data.get_playlist_video_ids(session, playlist_id)
    videos_by_id = video_data.get_videos_by_ids(session, video_ids)

    viewer_channel = (
        channel_data.get_channel_by_owner_id(session, current_user.id)
        if current_user is not None else None
    )
    viewer_channel_id = viewer_channel.id if viewer_channel else None
    videos = [
        v for vid in video_ids
        if (v := videos_by_id.get(vid)) is not None
        and v.status == "ready"
        and (v.visibility != "private" or v.channel_id == viewer_channel_id)
    ]

    channel_names, channel_avatars = video_data.get_channel_meta(
        session, {v.channel_id for v in videos}
    )
    return {
        "id": playlist.id,
        "name": playlist.name,
        "is_public": playlist.is_public,
        "is_owner": is_owner,
        "video_count": len(videos),
        "videos": _serialize_video_cards(videos, channel_names, channel_avatars),
    }


def get_channel_public_playlists(session: Session, channel_id: str) -> dict:
    """채널 페이지 재생목록 탭 — 채널 소유자의 공개 재생목록만 내려준다."""
    channel = channel_data.get_channel_by_id(session, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail="채널을 찾을 수 없습니다.")
    playlists = playlist_data.get_user_playlists(session, channel.owner_id, public_only=True)
    counts = playlist_data.get_playlist_video_counts(session, [p.id for p in playlists])
    return {
        "playlists": [
            {
                "id": p.id,
                "name": p.name,
                "is_public": p.is_public,
                "video_count": counts.get(p.id, 0),
                "contains_video": None,
            }
            for p in playlists
        ]
    }
