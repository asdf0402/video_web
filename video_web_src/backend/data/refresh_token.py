from datetime import datetime

from sqlalchemy import delete
from sqlmodel import Session

from .tables.refresh_token import RefreshToken


def create_refresh_session(session: Session, jti: str, user_id: str, expires_at: datetime) -> None:
    """발급한 refresh 토큰의 세션 행을 저장한다."""
    session.add(RefreshToken(jti=jti, user_id=user_id, expires_at=expires_at))
    session.commit()


def consume_refresh_session(session: Session, jti: str) -> bool:
    """jti 세션 행을 삭제하고 실제로 존재했는지 반환한다.

    원자적 단일 DELETE의 rowcount로 판정하므로(unsubscribe와 같은 패턴), 같은 토큰이
    동시에 두 번 들어와도 한 요청만 True를 받는다 — 회전된 토큰의 재사용 차단이
    경합 상황에서도 유지된다.
    """
    deleted = session.execute(delete(RefreshToken).where(RefreshToken.jti == jti)).rowcount
    session.commit()
    return deleted > 0


def delete_refresh_session(session: Session, jti: str) -> None:
    """세션 행을 폐기한다(로그아웃). 이미 없으면 no-op."""
    session.execute(delete(RefreshToken).where(RefreshToken.jti == jti))
    session.commit()


def delete_user_refresh_sessions(session: Session, user_id: str) -> None:
    """한 유저의 refresh 세션을 전부 폐기한다(비밀번호 변경 시 다른 기기 로그아웃용)."""
    session.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id))
    session.commit()


def purge_expired_refresh_sessions(session: Session, user_id: str, now: datetime) -> None:
    """만료 시각이 지난 세션 행을 정리한다(로그인 시 기회적 호출).

    만료 검증은 JWT exp가 담당하므로 이 행들은 더는 쓰일 수 없는 찌꺼기다.
    """
    session.execute(
        delete(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.expires_at < now,
        )
    )
    session.commit()
