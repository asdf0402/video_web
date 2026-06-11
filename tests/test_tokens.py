"""JWT 토큰 생성/검증(services.auth) 순수 단위 테스트."""
import pytest
from fastapi import HTTPException

from video_web_src.backend.services import auth


def test_access_token_roundtrip():
    token = auth.create_access_token("alice")
    payload = auth.decode_token(token)
    assert payload["sub"] == "alice"
    assert payload["type"] == "access"


def test_refresh_token_type():
    token = auth.create_refresh_token("alice")
    payload = auth.decode_token(token)
    assert payload["sub"] == "alice"
    assert payload["type"] == "refresh"


def test_access_and_refresh_tokens_differ():
    assert auth.create_access_token("alice") != auth.create_refresh_token("alice")


def test_refresh_token_carries_jti():
    payload = auth.decode_token(auth.create_refresh_token("alice", jti="session-1"))
    assert payload["jti"] == "session-1"


def test_refresh_token_generates_jti_when_omitted():
    payload = auth.decode_token(auth.create_refresh_token("alice"))
    assert payload["jti"]


def test_access_token_carries_sid():
    payload = auth.decode_token(auth.create_access_token("alice", sid="session-1"))
    assert payload["sid"] == "session-1"


def test_decode_invalid_token_raises_401():
    with pytest.raises(HTTPException) as exc:
        auth.decode_token("not.a.valid.token")
    assert exc.value.status_code == 401
