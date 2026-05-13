from fastapi.testclient import TestClient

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
