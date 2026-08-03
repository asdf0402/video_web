import logging

from fastapi import HTTPException
from sqlmodel import Session

from ..data import (
    channel as channel_data,
    objects,
    subscription as subscription_data,
    user as user_data,
    user_avatar,
    video as video_data,
)
from ..model import ChannelCreateForm, ChannelUpdateForm
from . import avatar as avatar_service

log = logging.getLogger(__name__)


def create_channel(session: Session, current_user, form: ChannelCreateForm) -> dict:
    """로그인 사용자 소유의 채널을 생성한다. 아바타가 첨부되면 MinIO에 올리고 소유 유저의
    avatar_url(=프로필 아바타)을 갱신한다. 채널 아바타는 유저 아바타와 단일 소스로 공유된다.

    MinIO 업로드를 채널 생성 커밋보다 먼저 수행하고, avatar_url 갱신을 채널 INSERT와
    같은 트랜잭션(아래 create_channel의 단일 commit)에 묶는다. 이렇게 하면 MinIO가
    실패해도 채널이 만들어지지 않으므로(=DB 변경 없음) 사용자가 재시도로 곧장 복구할 수
    있다. 예전처럼 채널을 먼저 커밋한 뒤 아바타를 올리면, 업로드 실패 시 채널만 남아
    재시도가 409로 막혀 사용자가 갇히는 문제가 있었다."""
    if form.avatar and form.avatar.filename:
        # 이미 채널이 있으면 어차피 아래에서 409이므로 불필요한 업로드를 피한다.
        if channel_data.get_channel_by_owner_id(session, current_user.id):
            raise HTTPException(status_code=409, detail="이미 채널이 있습니다.")
        # 검증·재인코딩(400/413은 여기서) 후 검증된 바이트만 MinIO에 쓴다.
        data, content_type, ext = avatar_service.process_uploaded_image(form.avatar)
        key = user_avatar.upload_user_avatar(current_user.id, data, content_type, ext)
        owner = user_data.get_user_by_id(session, current_user.id)
        if owner:
            owner.avatar_url = key
            session.add(owner)  # 커밋은 create_channel이 한 번만 수행한다.
    channel = channel_data.create_channel(session, current_user.id)
    return {"id": channel.id, "name": current_user.name, "owner_id": channel.owner_id}


def manage_access(session: Session, channel_id: str, current_user) -> str:
    """채널 관리 화면 접근 판정을 반환한다: "ok" | "login" | "forbidden" | "missing".

    관리 화면은 별도 URL이라 프런트에서 버튼을 숨기는 것만으로는 막을 수 없다 — URL을
    직접 입력한 사람도 걸러야 하므로 소유권을 서버에서 확인한다. 판정만 돌려주고 응답
    형태(리다이렉트/파일)는 웹 계층이 정한다(데이터·서비스 계층은 HTTP를 모른다).
    """
    channel = channel_data.get_channel_by_id(session, channel_id)
    if channel is None:
        return "missing"
    if current_user is None:
        return "login"
    if channel.owner_id != current_user.id:
        return "forbidden"
    return "ok"


def get_channel_data(session: Session, channel_id: str, page: int, current_user) -> dict:
    """채널 상세 + 동영상 페이지를 조합한 응답 데이터를 만든다. 없는 채널이면 404."""
    channel = channel_data.get_channel_by_id(session, channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="채널을 찾을 수 없습니다.")

    owner = user_data.get_user_by_id(session, channel.owner_id)
    is_owner = current_user is not None and channel.owner_id == current_user.id
    # 방문자에게는 공개+ready 영상만 노출한다(비공개/처리중 영상 메타데이터 유출 방지).
    # 소유자는 채널 관리 탭에서 전체 영상을 관리해야 하므로 필터 없이 본다.
    videos, total = video_data.get_channel_videos_page(
        session, channel.id, page, public_only=not is_owner
    )
    return {
        "id": channel.id,
        "name": owner.name if owner else "",
        "description": channel.description,
        "owner_id": channel.owner_id,
        "created_at": channel.created_at,
        "video_count": total,
        # 총 조회수는 전체 영상 합(필터와 무관 — 소개 탭 통계).
        "total_views": video_data.get_channel_total_views(session, channel.id),
        "avatar_url": objects.get_presigned_url(owner.avatar_url) if owner and owner.avatar_url else None,
        "subscribe_num": channel.subscribe_num,
        "is_owner": is_owner,
        "is_subscribed": subscription_data.is_subscribed(
            session, current_user.id if current_user else None, channel.id
        ),
        "videos": [
            {
                "id": v.id,
                "title": v.title,
                "thumbnail_url": objects.get_presigned_url(v.thumbnail_key) if v.thumbnail_key else None,
                "views": v.view_count,
                "uploaded_at": v.uploaded_at,
                "status": v.status,
                # 채널 관리 탭의 수정 모달 프리필용.
                "description": v.description,
                "visibility": v.visibility,
            }
            for v in videos
        ],
        "total": total,
        "page": page,
    }


def update_channel_owned(session: Session, channel_id: str, current_user,
                         form: ChannelUpdateForm) -> dict:
    """채널 소유자만 채널 정보(이름/설명/아바타)를 수정한다(PATCH).

    채널명은 Channel 컬럼이 아니라 소유 유저의 User.name(단일 소스)이므로 이름 변경은
    피드 카드·댓글 작성자명에도 함께 반영된다. 아바타 업로드(MinIO)는 create_channel과
    같은 이유로 DB 커밋보다 먼저 수행한다 — 업로드가 실패하면 DB 변경이 없어 재시도로
    곧장 복구된다. 피드 캐시는 건드리지 않는다(채널명/아바타는 페이지 조립 때마다
    get_channel_meta로 재조회된다).
    """
    channel = channel_data.get_channel_by_id(session, channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="채널을 찾을 수 없습니다.")
    if channel.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="수정 권한이 없습니다.")

    name = form.name
    if name is not None:
        name = name.strip()
        if not name:
            # dataclass(multipart) form은 pydantic validator가 없어 여기서 검증한다.
            raise HTTPException(status_code=422, detail="이름은 빈 값일 수 없습니다.")

    avatar_key = None
    if form.avatar and form.avatar.filename:
        data, content_type, ext = avatar_service.process_uploaded_image(form.avatar)
        avatar_key = user_avatar.upload_user_avatar(current_user.id, data, content_type, ext)

    owner = user_data.get_user_by_id(session, channel.owner_id)
    channel_data.update_channel_profile(
        session, channel, owner,
        name=name, description=form.description, avatar_key=avatar_key,
    )
    return {
        "id": channel.id,
        "name": owner.name,
        "description": channel.description,
        "avatar_url": objects.get_presigned_url(owner.avatar_url) if owner.avatar_url else None,
    }


def set_subscription(session: Session, channel_id: str, current_user, subscribed: bool) -> dict:
    """현재 유저의 채널 구독을 추가/취소한다. 없는 채널이면 404, 본인 채널이면 400.
    갱신된 구독 상태와 구독자 수를 반환한다."""
    channel = channel_data.get_channel_by_id(session, channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="채널을 찾을 수 없습니다.")
    if channel.owner_id == current_user.id:
        raise HTTPException(status_code=400, detail="자신의 채널은 구독할 수 없습니다.")
    if subscribed:
        count = subscription_data.subscribe(session, current_user.id, channel_id)
    else:
        count = subscription_data.unsubscribe(session, current_user.id, channel_id)
    return {"subscribed": subscribed, "subscribe_num": count}
