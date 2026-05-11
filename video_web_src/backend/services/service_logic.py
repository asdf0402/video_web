from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session
from passlib.context import CryptContext
from ..data import raw_data_logic as data

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def get_video(video_id: str) -> StreamingResponse:
    # TODO: implement video file streaming from storage
    raise NotImplementedError(
        f"Video streaming not yet implemented (video_id={video_id!r})"
    )


def config_account(session: Session, user_data) -> dict:
    user = data.config_account(session, user_data.username)
    if not user or not pwd_context.verify(user_data.password, user.password):
        raise HTTPException(status_code=401, detail="아이디 또는 비밀번호가 올바르지 않습니다.")
    return {"message": "로그인 성공", "username": user.id}
