from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class RefreshToken(SQLModel, table=True):
    """발급된 refresh 토큰의 서버측 세션 레코드.

    JWT 자체는 stateless라 서명만으로는 폐기가 불가능하다. 발급 시 토큰의 jti를
    여기에 저장하고, /refresh에서 행을 원자적으로 삭제(consume)한 뒤 새 행을 만든다.
    행이 없는 jti는 이미 사용(회전)됐거나 로그아웃으로 폐기된 토큰이므로 거부한다.
    expires_at은 검증용이 아니라(만료는 JWT exp가 보장) 만료 행 정리용이다.
    """

    jti: str = Field(primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    expires_at: datetime
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
