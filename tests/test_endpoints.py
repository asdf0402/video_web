"""외부 서비스(MinIO/Mongo) 없이 SQLite만으로 도는 엔드포인트 통합 테스트."""
from fastapi.testclient import TestClient

from video_web_src.backend.services import auth


# ── /me ───────────────────────────────────────────────────

def test_me_requires_auth(client: TestClient):
    assert client.get("/me").status_code == 401


def test_me_returns_profile(auth_client):
    client, username = auth_client
    res = client.get("/me")
    assert res.status_code == 200
    data = res.json()
    assert data["username"] == username
    assert data["email"] == "test@example.com"
    assert data["name"] == "테스트유저"
    # 아바타는 기본 None(백그라운드 생성 전), 채널도 아직 없음.
    assert data["avatar_url"] is None
    assert data["channel_id"] is None


# ── /logout ───────────────────────────────────────────────

def test_logout_clears_session(auth_client):
    client, _ = auth_client
    res = client.post("/logout")
    assert res.status_code == 200
    assert res.json()["message"] == "로그아웃 성공"
    # 쿠키가 지워졌으니 보호 라우트는 다시 401.
    assert client.get("/me").status_code == 401


# ── /refresh ──────────────────────────────────────────────

def test_refresh_without_cookie_rejected(client: TestClient):
    assert client.post("/refresh").status_code == 401


def test_refresh_rotates_access_token(auth_client):
    client, _ = auth_client
    res = client.post("/refresh")
    assert res.status_code == 200
    # 새 access_token 쿠키가 발급된다.
    set_cookie = " ".join(res.headers.get_list("set-cookie"))
    assert "access_token=" in set_cookie


def test_refresh_rejects_access_token_type(client: TestClient):
    # access 토큰을 refresh 자리에 넣으면 타입 검증에서 거부(401)된다.
    access = auth.create_access_token("testuser")
    client.cookies.set("refresh_token", access, domain="testserver", path="/")
    assert client.post("/refresh").status_code == 401


# ── /videos ───────────────────────────────────────────────

def test_videos_empty(client: TestClient):
    res = client.get("/videos")
    assert res.status_code == 200
    assert res.json() == {"videos": [], "total": 0, "page": 1}


# ── 인증 가드 ─────────────────────────────────────────────

def test_create_channel_requires_auth(client: TestClient):
    assert client.post("/channel").status_code == 401


def test_delete_video_requires_auth(client: TestClient):
    assert client.delete("/video/whatever").status_code == 401


# ── /sign-in 입력 검증(422) ───────────────────────────────

def _signup_payload(**overrides):
    base = {
        "username": "u1",
        "password": "password123",
        "name": "이름",
        "email": "u1@example.com",
    }
    base.update(overrides)
    return base


def test_signup_blank_name_rejected(client: TestClient):
    assert client.post("/sign-in", json=_signup_payload(name="   ")).status_code == 422


def test_signup_long_password_rejected(client: TestClient):
    assert client.post("/sign-in", json=_signup_payload(password="a" * 73)).status_code == 422


def test_signup_invalid_email_rejected(client: TestClient):
    assert client.post("/sign-in", json=_signup_payload(email="bad")).status_code == 422


# ── HTML 페이지 라우트 ────────────────────────────────────

def test_library_page_serves_html(client: TestClient):
    res = client.get("/library")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]


def test_setting_page_serves_html(client: TestClient):
    res = client.get("/setting")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]
