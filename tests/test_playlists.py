"""재생목록 CRUD/영상 추가·제거/상세/채널 공개 재생목록 라우트 테스트."""
from fastapi.testclient import TestClient

from .test_videos import _seed_video, patch_external  # noqa: F401  (fixture 재사용)

JSON = {"accept": "application/json"}


def _login_as(client: TestClient, username: str):
    """다른 계정을 만들어 로그인한다(쿠키가 교체돼 이후 요청은 이 계정으로 나간다)."""
    client.post("/sign-in", json={
        "username": username, "name": "다른유저",
        "email": f"{username}@example.com", "password": "password123",
    })
    client.post("/login", json={"username": username, "password": "password123"})


def _create_playlist(client: TestClient, name="내 목록", is_public=False) -> dict:
    res = client.post("/playlist", json={"name": name, "is_public": is_public})
    assert res.status_code == 201
    return res.json()


# ── 생성 ─────────────────────────────────────────────────

def test_create_requires_login(client: TestClient):
    assert client.post("/playlist", json={"name": "x"}).status_code == 401


def test_create_playlist(auth_client):
    client, _ = auth_client
    data = _create_playlist(client, name="즐겨찾기", is_public=True)
    assert data["name"] == "즐겨찾기"
    assert data["is_public"] is True
    assert data["video_count"] == 0


def test_create_blank_name_rejected(auth_client):
    client, _ = auth_client
    assert client.post("/playlist", json={"name": "   "}).status_code == 422


# ── 내 목록 조회 ──────────────────────────────────────────

def test_playlists_requires_login(client: TestClient):
    assert client.get("/playlists").status_code == 401


def test_playlists_lists_only_mine(auth_client):
    client, _ = auth_client
    _create_playlist(client, name="내꺼")
    _login_as(client, "other")
    _create_playlist(client, name="남의꺼")

    names = [p["name"] for p in client.get("/playlists").json()["playlists"]]
    assert names == ["남의꺼"]


def test_playlists_contains_video_flag(auth_client, db_session, patch_external):  # noqa: F811
    client, _ = auth_client
    _, video = _seed_video(db_session)
    p_in = _create_playlist(client, name="담긴 목록")
    p_out = _create_playlist(client, name="빈 목록")
    client.post(f"/playlist/{p_in['id']}/video/{video.id}")

    res = client.get(f"/playlists?video={video.id}")
    flags = {p["id"]: p["contains_video"] for p in res.json()["playlists"]}
    assert flags[p_in["id"]] is True
    assert flags[p_out["id"]] is False


# ── 삭제 ─────────────────────────────────────────────────

def test_delete_playlist_owner(auth_client, db_session, patch_external):  # noqa: F811
    client, _ = auth_client
    _, video = _seed_video(db_session)
    p = _create_playlist(client)
    client.post(f"/playlist/{p['id']}/video/{video.id}")

    assert client.delete(f"/playlist/{p['id']}").status_code == 204
    assert client.get(f"/playlist/{p['id']}", headers=JSON).status_code == 404


def test_delete_playlist_forbidden_for_stranger(auth_client):
    client, _ = auth_client
    p = _create_playlist(client)
    _login_as(client, "other")
    assert client.delete(f"/playlist/{p['id']}").status_code == 403


def test_delete_playlist_unknown_404(auth_client):
    client, _ = auth_client
    assert client.delete("/playlist/99999").status_code == 404


# ── 영상 추가/제거 ────────────────────────────────────────

def test_add_and_remove_video(auth_client, db_session, patch_external):  # noqa: F811
    client, _ = auth_client
    _, video = _seed_video(db_session)
    p = _create_playlist(client)

    res = client.post(f"/playlist/{p['id']}/video/{video.id}")
    assert res.status_code == 200
    assert res.json() == {
        "playlist_id": p["id"], "video_id": video.id, "contains": True, "video_count": 1,
    }

    res = client.delete(f"/playlist/{p['id']}/video/{video.id}")
    assert res.json()["contains"] is False
    assert res.json()["video_count"] == 0


def test_add_video_idempotent(auth_client, db_session, patch_external):  # noqa: F811
    client, _ = auth_client
    _, video = _seed_video(db_session)
    p = _create_playlist(client)
    client.post(f"/playlist/{p['id']}/video/{video.id}")
    res = client.post(f"/playlist/{p['id']}/video/{video.id}")  # 중복 추가
    assert res.status_code == 200
    assert res.json()["video_count"] == 1


def test_add_video_to_others_playlist_forbidden(auth_client, db_session, patch_external):  # noqa: F811
    client, _ = auth_client
    _, video = _seed_video(db_session)
    p = _create_playlist(client)
    _login_as(client, "other")
    assert client.post(f"/playlist/{p['id']}/video/{video.id}").status_code == 403


def test_add_unknown_video_404(auth_client):
    client, _ = auth_client
    p = _create_playlist(client)
    assert client.post(f"/playlist/{p['id']}/video/no-such-video").status_code == 404


# ── 상세 ─────────────────────────────────────────────────

def test_detail_public_anonymous_ok(auth_client, db_session, patch_external):  # noqa: F811
    client, _ = auth_client
    _, video = _seed_video(db_session)
    p = _create_playlist(client, name="공개 목록", is_public=True)
    client.post(f"/playlist/{p['id']}/video/{video.id}")
    client.post("/logout")

    res = client.get(f"/playlist/{p['id']}", headers=JSON)
    assert res.status_code == 200
    data = res.json()
    assert data["is_owner"] is False
    assert data["video_count"] == 1
    assert [v["id"] for v in data["videos"]] == [video.id]


def test_detail_private_hidden_from_stranger(auth_client):
    client, _ = auth_client
    p = _create_playlist(client, is_public=False)
    _login_as(client, "other")
    assert client.get(f"/playlist/{p['id']}", headers=JSON).status_code == 404


def test_detail_private_visible_to_owner(auth_client):
    client, _ = auth_client
    p = _create_playlist(client, is_public=False)
    res = client.get(f"/playlist/{p['id']}", headers=JSON)
    assert res.status_code == 200
    assert res.json()["is_owner"] is True


def test_detail_filters_private_videos(auth_client, db_session, patch_external):  # noqa: F811
    """공개 재생목록에 담긴 남의 private 영상은 카드에서 제외된다(존재 누설 방지)."""
    client, _ = auth_client
    _, pub = _seed_video(db_session, owner_id="someone")
    _, priv = _seed_video(db_session, owner_id="someone2", visibility="private")
    p = _create_playlist(client, is_public=True)
    client.post(f"/playlist/{p['id']}/video/{pub.id}")
    client.post(f"/playlist/{p['id']}/video/{priv.id}")

    data = client.get(f"/playlist/{p['id']}", headers=JSON).json()
    assert [v["id"] for v in data["videos"]] == [pub.id]
    assert data["video_count"] == 1


def test_detail_html_without_accept(auth_client):
    client, _ = auth_client
    p = _create_playlist(client)
    res = client.get(f"/playlist/{p['id']}")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]


# ── 채널 공개 재생목록 ────────────────────────────────────

def test_channel_playlists_public_only(auth_client, db_session, patch_external):  # noqa: F811
    client, username = auth_client
    _, _video = _seed_video(db_session, owner_id=username)  # username 소유 채널 생성
    ch_id = client.get("/me").json()["channel_id"]
    _create_playlist(client, name="공개", is_public=True)
    _create_playlist(client, name="비공개", is_public=False)
    client.post("/logout")

    res = client.get(f"/channel/{ch_id}/playlists")
    assert res.status_code == 200
    names = [p["name"] for p in res.json()["playlists"]]
    assert names == ["공개"]


def test_channel_playlists_unknown_channel_404(client: TestClient):
    assert client.get("/channel/no-such/playlists").status_code == 404
