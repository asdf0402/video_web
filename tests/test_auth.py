import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from video_web_src.backend.main import app
from video_web_src.backend.data.database_init import postgresql_engine
from video_web_src.backend.data.database_table.user_table import User


@pytest.fixture(name="client")
def client_fixture():
    client = TestClient(app)
    yield client
    # 테스트에서 생성한 유저 정리
    with Session(postgresql_engine) as session:
        for username in ["testuser"]:
            user = session.get(User, username)
            if user:
                session.delete(user)
        session.commit()


VALID_USER = {
    "username": "testuser",
    "name": "테스트유저",
    "email": "test@example.com",
    "password": "password123",
}


# ── 회원가입 ──────────────────────────────────────────────

def test_signup_success(client: TestClient):
    res = client.post("/sign-in", json=VALID_USER)
    assert res.status_code == 200
    data = res.json()
    assert data["username"] == VALID_USER["username"]
    assert data["email"] == VALID_USER["email"]


def test_signup_duplicate(client: TestClient):
    client.post("/sign-in", json=VALID_USER)
    res = client.post("/sign-in", json=VALID_USER)
    assert res.status_code == 409


# ── 로그인 ────────────────────────────────────────────────

def test_login_success(client: TestClient):
    client.post("/sign-in", json=VALID_USER)
    res = client.post("/login", json={
        "username": VALID_USER["username"],
        "password": VALID_USER["password"],
    })
    assert res.status_code == 200
    assert res.json()["username"] == VALID_USER["username"]


def test_login_wrong_password(client: TestClient):
    client.post("/sign-in", json=VALID_USER)
    res = client.post("/login", json={
        "username": VALID_USER["username"],
        "password": "wrongpassword",
    })
    assert res.status_code == 401


def test_login_nonexistent_user(client: TestClient):
    res = client.post("/login", json={
        "username": "nobody",
        "password": "password123",
    })
    assert res.status_code == 401
