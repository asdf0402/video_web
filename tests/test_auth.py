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


# ── 토큰 갱신(회전) ────────────────────────────────────────

def _signup_and_login(client: TestClient):
    client.post("/sign-in", json=VALID_USER)
    client.post("/login", json={
        "username": VALID_USER["username"],
        "password": VALID_USER["password"],
    })


def _set_refresh_cookie(client: TestClient, token: str):
    """jar의 refresh_token 값을 회전 전 토큰으로 되돌린다.

    httpx jar는 TestClient 호스트를 'testserver.local' 도메인으로 저장하므로
    cookies.set(domain='testserver')은 전송되지 않는 별도 항목을 만든다 — 기존
    항목을 직접 수정하고, 없으면(로그아웃 후) 같은 도메인으로 새로 넣는다."""
    for cookie in client.cookies.jar:
        if cookie.name == "refresh_token":
            cookie.value = token
            return
    client.cookies.set("refresh_token", token, domain="testserver.local", path="/refresh")


def test_refresh_without_cookie(client: TestClient):
    res = client.post("/refresh")
    assert res.status_code == 401


def test_refresh_rotates_tokens(client: TestClient):
    _signup_and_login(client)
    old_refresh = client.cookies.get("refresh_token")
    res = client.post("/refresh")
    assert res.status_code == 200
    assert client.cookies.get("refresh_token") != old_refresh


def test_refresh_rejects_reused_token(client: TestClient):
    # 회전 이전 토큰은 서버측 세션이 소비되어 재사용할 수 없어야 한다.
    _signup_and_login(client)
    old_refresh = client.cookies.get("refresh_token")
    assert client.post("/refresh").status_code == 200
    _set_refresh_cookie(client, old_refresh)
    assert client.post("/refresh").status_code == 401


def test_refresh_rejects_access_token(client: TestClient):
    # access 토큰을 refresh 쿠키 자리에 넣어 갱신을 시도하면 거부된다.
    _signup_and_login(client)
    _set_refresh_cookie(client, client.cookies.get("access_token"))
    assert client.post("/refresh").status_code == 401


def test_logout_revokes_refresh_session(client: TestClient):
    # 로그아웃은 쿠키 삭제뿐 아니라 서버측 세션도 폐기해야 한다 —
    # 탈취해 둔 refresh 토큰을 로그아웃 후에 써도 갱신이 안 돼야 한다.
    _signup_and_login(client)
    stolen_refresh = client.cookies.get("refresh_token")
    assert client.post("/logout").status_code == 200
    _set_refresh_cookie(client, stolen_refresh)
    assert client.post("/refresh").status_code == 401


def test_refresh_reuse_revokes_session_family(client: TestClient):
    # 이미 소비된 토큰의 재사용(탈취 정황)은 해당 유저의 세션 패밀리 전체를 폐기한다 —
    # 공격자가 먼저 회전시켜 얻은 최신 토큰(B)까지 함께 무효화돼야 한다.
    _signup_and_login(client)
    stolen = client.cookies.get("refresh_token")        # 탈취된(회전 전) 토큰 A
    assert client.post("/refresh").status_code == 200   # 정상 회전 → 토큰 B 발급
    live = client.cookies.get("refresh_token")          # 현재 유효한 토큰 B

    _set_refresh_cookie(client, stolen)
    assert client.post("/refresh").status_code == 401   # A 재사용 → 거부 + 패밀리 폐기

    _set_refresh_cookie(client, live)
    assert client.post("/refresh").status_code == 401   # B도 함께 무효화됨
