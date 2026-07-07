"""계정(account) 도메인 비즈니스 로직 — 비밀번호/이메일 변경, 계정 탈퇴.

auth.py가 토큰·세션 발급을 담당하는 것과 분리해, 로그인 이후의 계정 변경
오케스트레이션을 여기에 둔다.
"""

import logging

from fastapi import HTTPException, Response
from fastapi.concurrency import run_in_threadpool
from sqlmodel import Session

from ..data import (
    channel as channel_data,
    objects,
    refresh_token as refresh_token_data,
    user as user_data,
    video as video_data,
)
from ..data.exceptions import AccountDeletionError
from . import security
from .auth import _issue_session
from .video import _feed_cache, _personalized_cache, delete_video_storage

log = logging.getLogger(__name__)


def change_password(session: Session, current_user, form, response: Response) -> dict:
    """비밀번호를 변경하고 다른 기기의 refresh 세션을 전부 폐기한다.

    본인은 같은 응답에서 새 세션을 재발급받아 로그인이 유지된다. 다른 기기의
    access 토큰은 stateless라 최대 30분간 유효하다 — logout과 같은 트레이드오프.
    """
    if not security.verify_password(form.current_password, current_user.password):
        raise HTTPException(status_code=400, detail="현재 비밀번호가 올바르지 않습니다.")
    user_data.update_password(session, current_user, security.hash_password(form.new_password))
    refresh_token_data.delete_user_refresh_sessions(session, current_user.id)
    _issue_session(session, current_user.id, response)
    return {"message": "비밀번호가 변경되었습니다."}


def change_email(session: Session, current_user, form) -> dict:
    """비밀번호 확인 후 이메일을 변경한다. 중복이면 UserAlreadyExists → 409(main.py 핸들러)."""
    if not security.verify_password(form.password, current_user.password):
        raise HTTPException(status_code=400, detail="비밀번호가 올바르지 않습니다.")
    user_data.update_email(session, current_user, form.new_email)
    return {"message": "이메일이 변경되었습니다.", "email": current_user.email}


async def delete_account(session: Session, current_user, form, response: Response) -> None:
    """계정과 딸린 데이터 전부를 저장소 간 조율해 삭제한다.

    순서는 delete_video_owned의 계약을 계정 단위로 확장한 것: idempotent한 외부
    저장소(MinIO/MongoDB)를 먼저 정리하고, 소스 오브 트루스인 PostgreSQL의 User 행을
    마지막에 지운다. 어느 단계가 실패해도 User 행(과 로그인 세션)이 남아 있어 같은
    요청으로 안전하게 재시도할 수 있다.
    """
    if not security.verify_password(form.password, current_user.password):
        raise HTTPException(status_code=400, detail="비밀번호가 올바르지 않습니다.")

    # 1) 본인 채널의 영상별 정리(MinIO → Mongo → PG). 실패 시 단계별 500은
    #    delete_video_storage가 던진다.
    channel = await run_in_threadpool(channel_data.get_channel_by_owner_id, session, current_user.id)
    if channel is not None:
        video_ids = await run_in_threadpool(video_data.get_channel_video_ids, session, channel.id)
        for video_id in video_ids:
            video = await run_in_threadpool(video_data.get_video_by_id, session, video_id)
            if video is not None:
                await delete_video_storage(session, video)

    # 2) 유저가 남긴 Mongo 문서(타인 영상에 단 댓글·시청기록·피드백).
    try:
        await user_data.delete_user_documents(current_user.id)
    except Exception:
        log.exception("계정 삭제 실패 [MongoDB] user_id=%s", current_user.id)
        raise HTTPException(status_code=500, detail="계정 삭제 중 오류가 발생했습니다. (MongoDB)")

    # 3) MinIO 아바타. 정확한 키로 삭제한다 — prefix 삭제는 avatars/user1이
    #    avatars/user10.png에 매치되는 오삭제 위험이 있다.
    if current_user.avatar_url:
        try:
            await run_in_threadpool(objects.delete_object, current_user.avatar_url)
        except Exception:
            log.exception("계정 삭제 실패 [MinIO] user_id=%s", current_user.id)
            raise HTTPException(status_code=500, detail="계정 삭제 중 오류가 발생했습니다. (MinIO)")

    # 4) PostgreSQL 잔여 행 전부(구독·좋아요·채널·세션·User)를 한 트랜잭션으로.
    try:
        await run_in_threadpool(user_data.delete_user_rows, session, current_user)
    except AccountDeletionError:
        raise HTTPException(status_code=500, detail="계정 삭제 중 오류가 발생했습니다. (PostgreSQL)")

    # 삭제된 영상이 캐시된 피드에 남지 않도록 즉시 무효화한다. 개인화 캐시도 함께 비운다 —
    # 탈퇴 유저의 영상 id가 다른 유저의 개인화 리스트에 최대 TTL(18h) 동안 남기 때문
    # (delete_video_owned와 같은 페어).
    _feed_cache.clear()
    _personalized_cache.clear()

    # 5) 인증 쿠키 제거(logout과 동일 — 서버측 세션 행은 위 트랜잭션에서 이미 삭제됨).
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token", path="/refresh")
