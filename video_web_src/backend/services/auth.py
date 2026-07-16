import os
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import BackgroundTasks, Cookie, HTTPException, Response, status
from jose import JWTError, jwt
from sqlmodel import Session
from ..data import refresh_token as refresh_token_data, user as user_data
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


def create_access_token(user_id: str, sid: str | None = None) -> str:
    """access 토큰을 만든다. sid는 발급 시점의 refresh 세션 jti — 로그아웃 때
    어느 세션을 폐기할지 찾는 용도다(없어도 인증 자체에는 지장 없음)."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    claims = {"sub": user_id, "type": "access", "exp": expire}
    if sid:
        claims["sid"] = sid
    return jwt.encode(claims, SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(user_id: str, jti: str | None = None) -> str:
    """refresh 토큰을 만든다. jti는 서버측 세션 행(RefreshToken)의 키 — /refresh가
    이 값으로 행을 consume해 회전된(또는 폐기된) 토큰의 재사용을 차단한다."""
    expire = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    claims = {"sub": user_id, "type": "refresh", "exp": expire, "jti": jti or str(uuid.uuid4())}
    return jwt.encode(claims, SECRET_KEY, algorithm=ALGORITHM)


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


def _set_session_cookies(response: Response, user_id: str, jti: str) -> None:
    # httponly=True → JS에서 document.cookie로 읽기 불가 (XSS 방어)
    # samesite="lax" → CSRF 기본 방어
    # secure=IS_PRODUCTION → 운영 환경(HTTPS)에서만 쿠키 전송
    response.set_cookie(
        key="access_token",
        value=create_access_token(user_id, sid=jti),
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,   #초 단위
    )
    response.set_cookie(
        key="refresh_token",
        value=create_refresh_token(user_id, jti=jti),
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,   #초 단위
        path="/refresh",  # refresh 엔드포인트에서만 전송되게 경로 제한
    )


def _issue_session(session: Session, user_id: str, response: Response) -> None:
    """새 refresh 세션 행을 만들고 access/refresh 쿠키를 함께 발급한다."""
    jti = str(uuid.uuid4())
    expires_at = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    refresh_token_data.create_refresh_session(session, jti, user_id, expires_at)
    _set_session_cookies(response, user_id, jti)


def refresh_access_token(session: Session, refresh_token: str | None, response: Response) -> dict:
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh Token이 없습니다.")
    payload = decode_token(refresh_token)  # 서명·만료(exp)는 여기서 검증된다.
    # refresh 토큰만 허용. access 토큰으로 갱신 시도하면 거부한다.
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="올바른 토큰 타입이 아닙니다.")

    # 서버측 세션 행을 원자적으로 소비한다. 행이 없으면 이미 회전됐거나(재사용 시도)
    # 로그아웃으로 폐기된 토큰이므로 거부한다 — JWT는 stateless라 이 단계가 없으면
    # 회전 이전 토큰이 만료까지 계속 유효해 "회전"이 무의미해진다.
    #
    # 서명·만료가 유효한 refresh 토큰인데 세션 행이 없다는 건 이미 소비된 토큰의
    # 재사용(탈취 정황)이다. 이 경우 해당 유저의 세션 패밀리 전체를 폐기해, 공격자가
    # 먼저 회전시켜 얻은 도난 토큰 체인까지 끊는다(reuse detection). 정상 유저가 오래된
    # 토큰을 재제출한 경우에도 전 세션이 로그아웃되지만, 이는 표준적인 트레이드오프다.
    jti = payload.get("jti")
    if not jti or not refresh_token_data.consume_refresh_session(session, jti):
        refresh_token_data.delete_user_refresh_sessions(session, payload["sub"])
        raise HTTPException(status_code=401, detail="이미 사용되었거나 폐기된 토큰입니다.")

    # 탈퇴(삭제)된 계정의 토큰으로는 갱신할 수 없다. 세션 행은 위에서 이미 소비됐다.
    user = user_data.get_user_by_id(session, payload["sub"])
    if user is None:
        raise HTTPException(status_code=401, detail="유효하지 않은 토큰입니다.")

    _issue_session(session, user.id, response)
    return {"message": "토큰 갱신 완료"}


def logout(session: Session, access_token: str | None, response: Response) -> dict:
    """쿠키를 지우고, access 토큰의 sid로 해당 refresh 세션 행을 폐기한다.

    폐기는 best-effort다: access 쿠키가 이미 만료돼 없으면 세션 행은 남지만,
    refresh 쿠키도 함께 지워지므로 클라이언트는 더 쓸 수 없고 행은 exp 후
    purge 대상이 된다. 만료된 access 토큰이라도 서명이 유효하면 sid는 신뢰할
    수 있으므로 exp 검증만 끄고 디코드한다.
    """
    if access_token:
        try:
            payload = jwt.decode(
                access_token, SECRET_KEY, algorithms=[ALGORITHM],
                options={"verify_exp": False},
            )
            sid = payload.get("sid")
            if payload.get("type") == "access" and sid:
                refresh_token_data.delete_refresh_session(session, sid)
        except JWTError:
            pass  # 깨진 토큰이어도 로그아웃(쿠키 삭제)은 항상 성공해야 한다.
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token", path="/refresh")
    return {"message": "로그아웃 성공"}


def login(session: Session, form, response: Response) -> dict:
    # form 매개변수가 user_data 모듈 별칭을 가리지 않도록 이름을 분리해 둔다.
    user = user_data.get_user_by_id(session, form.username)
    # 아이디가 없어도, 비밀번호가 틀려도 같은 메시지를 줘야 한다.
    # "아이디가 없습니다"라고 하면 공격자가 계정 존재 여부를 알 수 있다.
    if not user or not security.verify_password(form.password, user.password):
        raise HTTPException(status_code=401, detail="아이디 또는 비밀번호가 올바르지 않습니다.")

    # 만료로 더는 쓸 수 없는 세션 행을 기회적으로 정리한다(별도 배치 잡 없이 유지).
    refresh_token_data.purge_expired_refresh_sessions(session, user.id, datetime.now(timezone.utc))
    _issue_session(session, user.id, response)

    return {"message": "로그인 성공", "username": user.id}


def register_user(session: Session, new: UserSignup, background_tasks: BackgroundTasks) -> dict:
    result = user_data.create_user(session, new, security.hash_password(new.password))
    background_tasks.add_task(avatar.upload_avatar_bg, new.username, new.name)
    return result
