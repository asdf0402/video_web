"""요청 모델 검증(model.user.UserSignup) 단위 테스트."""
import pytest
from pydantic import ValidationError

from video_web_src.backend.model.user import UserSignup

VALID = {
    "username": "testuser",
    "password": "password123",
    "name": "테스트유저",
    "email": "test@example.com",
}


def test_valid_signup():
    user = UserSignup(**VALID)
    assert user.username == "testuser"
    assert user.email == "test@example.com"


def test_password_over_72_bytes_rejected():
    # bcrypt는 72바이트 초과분을 조용히 잘라내므로 입력 단계에서 막는다.
    with pytest.raises(ValidationError):
        UserSignup(**{**VALID, "password": "a" * 73})


def test_blank_username_rejected():
    with pytest.raises(ValidationError):
        UserSignup(**{**VALID, "username": "   "})


def test_blank_name_rejected():
    with pytest.raises(ValidationError):
        UserSignup(**{**VALID, "name": "   "})


def test_invalid_email_rejected():
    with pytest.raises(ValidationError):
        UserSignup(**{**VALID, "email": "not-an-email"})


def test_name_is_stripped():
    user = UserSignup(**{**VALID, "name": "  홍길동  "})
    assert user.name == "홍길동"
