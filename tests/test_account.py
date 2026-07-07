"""계정(account) 라우트 — 비밀번호/이메일 변경, 계정 탈퇴 (MinIO/Mongo monkeypatch 통합 테스트)."""
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from video_web_src.backend.data import (
    objects,
    user as user_data,
    video as video_data,
)
from video_web_src.backend.data.tables.category import Category
from video_web_src.backend.data.tables.channel import Channel
from video_web_src.backend.data.tables.refresh_token import RefreshToken
from video_web_src.backend.data.tables.subscription import Subscription
from video_web_src.backend.data.tables.user import User
from video_web_src.backend.data.tables.video import Video
from video_web_src.backend.data.tables.video_like import VideoLike

# conftest auth_client 기본 계정(testuser)의 비밀번호.
PASSWORD = "password123"


def _set_refresh_cookie(client: TestClient, token: str):
    """jar의 refresh_token 값을 회전 전 토큰으로 되돌린다(test_auth와 같은 패턴)."""
    for cookie in client.cookies.jar:
        if cookie.name == "refresh_token":
            cookie.value = token
            return
    client.cookies.set("refresh_token", token, domain="testserver.local", path="/refresh")


# ── 비밀번호 변경 ─────────────────────────────────────────

def test_password_change_requires_login(client: TestClient):
    res = client.post("/me/password", json={"current_password": "x", "new_password": "y1234567"})
    assert res.status_code == 401


def test_password_change_wrong_current(auth_client):
    client, _ = auth_client
    res = client.post("/me/password", json={"current_password": "wrong", "new_password": "newpass456"})
    assert res.status_code == 400


def test_password_change_rejects_over_bcrypt_limit(auth_client):
    client, _ = auth_client
    res = client.post("/me/password", json={"current_password": PASSWORD, "new_password": "a" * 73})
    assert res.status_code == 422


def test_password_change_rejects_blank(auth_client):
    client, _ = auth_client
    res = client.post("/me/password", json={"current_password": PASSWORD, "new_password": "   "})
    assert res.status_code == 422


def test_password_change_success(auth_client):
    client, username = auth_client
    res = client.post("/me/password", json={"current_password": PASSWORD, "new_password": "newpass456"})
    assert res.status_code == 200

    # 구 비밀번호로는 로그인 불가, 새 비밀번호로는 가능.
    assert client.post("/login", json={"username": username, "password": PASSWORD}).status_code == 401
    assert client.post("/login", json={"username": username, "password": "newpass456"}).status_code == 200


def test_password_change_revokes_other_sessions(auth_client):
    client, _ = auth_client
    stolen_refresh = client.cookies.get("refresh_token")  # 변경 전 세션(다른 기기 가정)

    res = client.post("/me/password", json={"current_password": PASSWORD, "new_password": "newpass456"})
    assert res.status_code == 200
    # 본인은 같은 응답에서 재발급된 세션으로 로그인이 유지된다.
    assert client.get("/me").status_code == 200

    # 변경 전 refresh 토큰은 전부 폐기되어 갱신이 거부된다.
    _set_refresh_cookie(client, stolen_refresh)
    assert client.post("/refresh").status_code == 401


# ── 이메일 변경 ───────────────────────────────────────────

def test_email_change_requires_login(client: TestClient):
    res = client.post("/me/email", json={"new_email": "new@example.com", "password": "x"})
    assert res.status_code == 401


def test_email_change_wrong_password(auth_client):
    client, _ = auth_client
    res = client.post("/me/email", json={"new_email": "new@example.com", "password": "wrong"})
    assert res.status_code == 400


def test_email_change_rejects_malformed_email(auth_client):
    client, _ = auth_client
    res = client.post("/me/email", json={"new_email": "not-an-email", "password": PASSWORD})
    assert res.status_code == 422


def test_email_change_success(auth_client):
    client, _ = auth_client
    res = client.post("/me/email", json={"new_email": "changed@example.com", "password": PASSWORD})
    assert res.status_code == 200
    assert res.json()["email"] == "changed@example.com"
    assert client.get("/me").json()["email"] == "changed@example.com"


def test_email_change_duplicate_conflict(auth_client):
    client, _ = auth_client
    client.post("/sign-in", json={
        "username": "other", "name": "다른유저",
        "email": "taken@example.com", "password": "password123",
    })
    res = client.post("/me/email", json={"new_email": "taken@example.com", "password": PASSWORD})
    assert res.status_code == 409


def test_email_change_to_own_email_is_noop(auth_client):
    client, _ = auth_client
    # 본인이 이미 쓰는 이메일로의 "변경"은 충돌이 아니다.
    res = client.post("/me/email", json={"new_email": "test@example.com", "password": PASSWORD})
    assert res.status_code == 200


# ── 계정 탈퇴 ─────────────────────────────────────────────

@pytest.fixture
def patch_delete_external(monkeypatch):
    """외부 저장소(MinIO/Mongo) 정리를 무력화하고 호출 인자를 캡처한다."""
    calls = {"video_objects": [], "video_documents": [], "user_documents": [], "objects": []}

    async def _video_docs(video_id):
        calls["video_documents"].append(video_id)

    async def _user_docs(user_id):
        calls["user_documents"].append(user_id)

    monkeypatch.setattr(video_data, "delete_video_objects",
                        lambda video_id: calls["video_objects"].append(video_id))
    monkeypatch.setattr(video_data, "delete_video_documents", _video_docs)
    monkeypatch.setattr(user_data, "delete_user_documents", _user_docs)
    monkeypatch.setattr(objects, "delete_object", lambda key: calls["objects"].append(key))
    monkeypatch.setattr(objects, "get_presigned_url", lambda key, **k: f"signed://{key}")
    return calls


def _seed_owned_content(db: Session, username: str):
    """탈퇴 유저의 채널 + 영상 2개와, 양방향 구독·좋아요·타 유저를 시드한다."""
    channel = Channel(owner_id=username)
    db.add(channel)
    other_user = User(id="other", password="x", name="다른유저", email="other@example.com")
    db.add(other_user)
    db.commit()
    db.refresh(channel)
    other_channel = Channel(owner_id="other", subscribe_num=1)
    db.add(other_channel)
    category = Category(name="cat")
    db.add(category)
    db.commit()
    db.refresh(other_channel)
    db.refresh(category)

    videos = []
    for i in (1, 2):
        v = Video(channel_id=channel.id, category_id=category.id, title=f"영상{i}",
                  minio_key=f"videos/v{i}/1080p.mp4", status="ready", visibility="public")
        db.add(v)
        videos.append(v)
    other_video = Video(channel_id=other_channel.id, category_id=category.id, title="남의영상",
                        minio_key="videos/ov/1080p.mp4", status="ready", visibility="public")
    db.add(other_video)
    db.commit()
    for v in videos:
        db.refresh(v)
    db.refresh(other_video)

    # 나가는 구독(→ other_channel, 카운터 1), 들어오는 구독(other → 내 채널).
    db.add(Subscription(user_id=username, channel_id=other_channel.id))
    db.add(Subscription(user_id="other", channel_id=channel.id))
    # 내가 남의 영상에 누른 좋아요 + 남이 내 영상에 누른 좋아요.
    db.add(VideoLike(user_id=username, video_id=other_video.id, is_like=True))
    db.add(VideoLike(user_id="other", video_id=videos[0].id, is_like=True))
    db.commit()
    return channel, videos, other_channel, other_video


def test_account_delete_requires_login(client: TestClient):
    res = client.request("DELETE", "/me", json={"password": "x"})
    assert res.status_code == 401


def test_account_delete_wrong_password(auth_client, db_session, patch_delete_external):
    client, username = auth_client
    res = client.request("DELETE", "/me", json={"password": "wrong"})
    assert res.status_code == 400
    assert db_session.get(User, username) is not None  # 아무것도 지워지지 않는다


def test_account_delete_full_cleanup(auth_client, db_session, patch_delete_external):
    client, username = auth_client
    channel, videos, other_channel, other_video = _seed_owned_content(db_session, username)
    # 삭제 뒤에는 ORM 객체 속성 접근이 불가능하므로 id를 미리 받아둔다.
    channel_id = channel.id
    video_ids = [v.id for v in videos]
    other_channel_id = other_channel.id
    other_video_id = other_video.id
    # 아바타가 있는 유저는 MinIO 객체도 정리돼야 한다.
    user = db_session.get(User, username)
    user.avatar_url = f"avatars/{username}.png"
    db_session.add(user)
    db_session.commit()

    res = client.request("DELETE", "/me", json={"password": PASSWORD})
    assert res.status_code == 204

    db_session.expire_all()
    # PostgreSQL: 유저·채널·영상·구독·좋아요·refresh 세션이 전부 사라진다.
    assert db_session.get(User, username) is None
    assert db_session.get(Channel, channel_id) is None
    for vid in video_ids:
        assert db_session.get(Video, vid) is None
    assert db_session.exec(
        select(Subscription).where(Subscription.user_id == username)
    ).all() == []
    assert db_session.exec(
        select(Subscription).where(Subscription.channel_id == channel_id)
    ).all() == []
    assert db_session.exec(
        select(VideoLike).where(VideoLike.user_id == username)
    ).all() == []
    assert db_session.exec(
        select(RefreshToken).where(RefreshToken.user_id == username)
    ).all() == []
    # 나가던 구독의 상대 채널 카운터가 줄고, 남의 영상은 그대로 남는다.
    assert db_session.get(Channel, other_channel_id).subscribe_num == 0
    assert db_session.get(Video, other_video_id) is not None

    # 외부 저장소: 영상별 객체/문서 + 유저 문서 + 아바타가 정리된다.
    calls = patch_delete_external
    assert sorted(calls["video_objects"]) == sorted(video_ids)
    assert sorted(calls["video_documents"]) == sorted(video_ids)
    assert calls["user_documents"] == [username]
    assert calls["objects"] == [f"avatars/{username}.png"]

    # 쿠키가 비워지고, 더는 인증/로그인/갱신이 안 된다.
    assert not client.cookies.get("access_token")
    assert client.get("/me").status_code == 401
    assert client.post("/login", json={"username": username, "password": PASSWORD}).status_code == 401


def test_account_delete_revokes_refresh(auth_client, db_session, patch_delete_external):
    client, _ = auth_client
    stolen_refresh = client.cookies.get("refresh_token")
    assert client.request("DELETE", "/me", json={"password": PASSWORD}).status_code == 204
    _set_refresh_cookie(client, stolen_refresh)
    assert client.post("/refresh").status_code == 401


def test_account_delete_midway_failure_is_retryable(auth_client, db_session, patch_delete_external, monkeypatch):
    client, username = auth_client
    _seed_owned_content(db_session, username)

    # MinIO 단계가 실패하면 500 — User 행이 남아 세션이 유지되고, 재시도가 가능하다.
    def _boom(video_id):
        raise RuntimeError("minio down")
    monkeypatch.setattr(video_data, "delete_video_objects", _boom)
    assert client.request("DELETE", "/me", json={"password": PASSWORD}).status_code == 500
    db_session.expire_all()
    assert db_session.get(User, username) is not None
    assert client.get("/me").status_code == 200

    # 장애가 해소되면 같은 요청으로 끝까지 정리된다.
    monkeypatch.setattr(video_data, "delete_video_objects", lambda video_id: None)
    assert client.request("DELETE", "/me", json={"password": PASSWORD}).status_code == 204
    db_session.expire_all()
    assert db_session.get(User, username) is None


def test_account_delete_invalidates_feed_cache(auth_client, db_session, patch_delete_external):
    client, username = auth_client
    _, videos, _, _ = _seed_owned_content(db_session, username)
    video_ids = [v.id for v in videos]
    # 삭제 전 피드를 캐시에 채운다(내 영상이 포함된 상태).
    feed_ids = [v["id"] for v in client.get("/videos").json()["videos"]]
    assert video_ids[0] in feed_ids

    assert client.request("DELETE", "/me", json={"password": PASSWORD}).status_code == 204
    feed_ids = [v["id"] for v in client.get("/videos").json()["videos"]]
    assert all(vid not in feed_ids for vid in video_ids)


def test_account_delete_invalidates_personalized_cache(auth_client, db_session, patch_delete_external):
    # 탈퇴 유저의 영상 id가 다른 유저의 개인화 캐시(id 리스트)에 최대 18h 남는 버그 회귀 방지.
    from video_web_src.backend.services import video as video_service

    client, username = auth_client
    _seed_owned_content(db_session, username)
    video_service._personalized_cache.set("someone-else", [("vid", 1.0)])

    assert client.request("DELETE", "/me", json={"password": PASSWORD}).status_code == 204
    assert video_service._personalized_cache.get("someone-else") is None
