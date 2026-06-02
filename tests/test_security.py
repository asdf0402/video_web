"""비밀번호 해싱/검증(services.security) 순수 단위 테스트."""
from video_web_src.backend.services import security


def test_hash_password_differs_from_plain():
    hashed = security.hash_password("password123")
    assert hashed != "password123"
    assert hashed.startswith("$2")  # bcrypt 식별자


def test_hash_password_is_salted():
    # 같은 평문이라도 salt 때문에 매번 다른 해시가 나와야 한다.
    assert security.hash_password("same") != security.hash_password("same")


def test_verify_password_correct():
    hashed = security.hash_password("password123")
    assert security.verify_password("password123", hashed) is True


def test_verify_password_wrong():
    hashed = security.hash_password("password123")
    assert security.verify_password("wrongpassword", hashed) is False
