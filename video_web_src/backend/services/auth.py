import os
from datetime import datetime, timedelta, timezone
from fastapi import BackgroundTasks, Cookie, HTTPException, Response, status
from jose import JWTError, jwt
from sqlmodel import Session
from ..data import user as user_data
from ..data.database_init import SessionDep
from ..model.user import UserSignup
from . import avatar, security

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError(".env에 SECRET_KEY가 설정되지 않았습니다.")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 7
IS_PRODUCTION = os.getenv("ENV") == "production"


def create_access_token(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": user_id, "type": "access", "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(user_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    return jwt.encode({"sub": user_id, "type": "refresh", "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="유효하지 않은 토큰입니다.")


def get_current_user(session: SessionDep, token: str = Cookie(None, alias="access_token")):
    if token is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="유효하지 않은 토큰입니다.")
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="유효하지 않은 토큰입니다.")
    user = user_data.get_user_by_id(session, payload["sub"])
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="유효하지 않은 토큰입니다.")
    return user


def get_current_user_optional(session: SessionDep, token: str = Cookie(None, alias="access_token")):
    if token is None:
        return None
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            return None
        return user_data.get_user_by_id(session, payload["sub"])
    except HTTPException:
        return None


def refresh_access_token(refresh_token: str | None, response: Response) -> dict:
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh Token이 없습니다.")
    payload = decode_token(refresh_token)
    # refresh 토큰만 허용. access 토큰으로 갱신 시도하면 거부한다.
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="올바른 토큰 타입이 아닙니다.")

    user_id = payload["sub"]
    response.set_cookie(
        key="access_token",
        value=create_access_token(user_id),
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,   #초 단위
    )
    # refresh 토큰 회전: 이전 토큰을 새 토큰으로 교체해 탈취된 토큰의 재사용을 차단한다.
    response.set_cookie(
        key="refresh_token",
        value=create_refresh_token(user_id),
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,   #초 단위
        path="/refresh",
    )
    return {"message": "토큰 갱신 완료"}


def login(session: Session, form, response: Response) -> dict:
    # form 매개변수가 user_data 모듈 별칭을 가리지 않도록 이름을 분리해 둔다.
    user = user_data.get_user_by_id(session, form.username)
    # 아이디가 없어도, 비밀번호가 틀려도 같은 메시지를 줘야 한다.
    # "아이디가 없습니다"라고 하면 공격자가 계정 존재 여부를 알 수 있다.
    if not user or not security.verify_password(form.password, user.password):
        raise HTTPException(status_code=401, detail="아이디 또는 비밀번호가 올바르지 않습니다.")

    # httponly=True → JS에서 document.cookie로 읽기 불가 (XSS 방어)
    # samesite="lax" → CSRF 기본 방어
    # secure=IS_PRODUCTION → 운영 환경(HTTPS)에서만 쿠키 전송
    response.set_cookie(
        key="access_token",
        value=create_access_token(user.id),
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    response.set_cookie(
        key="refresh_token",
        value=create_refresh_token(user.id),
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path="/refresh",  # refresh 엔드포인트에서만 전송되게 경로 제한
    )

    return {"message": "로그인 성공", "username": user.id}


def register_user(session: Session, new: UserSignup, background_tasks: BackgroundTasks) -> dict:
    result = user_data.create_user(session, new, security.hash_password(new.password))
    background_tasks.add_task(avatar.upload_avatar_bg, new.username, new.name)
    return result
