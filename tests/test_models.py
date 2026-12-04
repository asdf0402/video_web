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


@pytest.mark.parametrize("password", ["", "   ", "1", "short"])
def test_short_or_blank_password_rejected(password):
    # 빈/사소한 비밀번호는 자격증명 추측·크리덴셜 스터핑에 취약하므로 막는다.
    with pytest.raises(ValidationError):
        UserSignup(**{**VALID, "password": password})


def test_min_length_password_accepted():
    # 최소 길이(8자) 경계는 통과한다.
    user = UserSignup(**{**VALID, "password": "12345678"})
    assert user.password == "12345678"


@pytest.mark.parametrize("username", [
    "ab",              # 3자 미만
    "a" * 33,          # 32자 초과
    "bad user",        # 공백
    "bad/user",        # 슬래시(MinIO 키 조작 벡터)
    "../etc",          # 경로 문자
    "한글아이디",        # 허용 문자셋 밖
])
def test_invalid_username_rejected(username):
    with pytest.raises(ValidationError):
        UserSignup(**{**VALID, "username": username})


@pytest.mark.parametrize("username", ["abc", "user_1", "a.b-c", "A" * 32])
def test_valid_username_accepted(username):
    user = UserSignup(**{**VALID, "username": username})
    assert user.username == username
