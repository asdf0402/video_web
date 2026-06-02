"""채널 생성/조회 라우트 — MinIO를 monkeypatch한 mock 통합 테스트."""
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from video_web_src.backend.data import minio_logic
from video_web_src.backend.data.database_table.category_table import Category
from video_web_src.backend.data.database_table.channel_table import Channel
from video_web_src.backend.data.database_table.user_table import User
from video_web_src.backend.data.database_table.video_table import Video

JSON = {"accept": "application/json"}


def _ensure_user(db: Session, uid: str, name: str = "소유자"):
    if db.get(User, uid) is None:
        db.add(User(id=uid, password="x", name=name, email=f"{uid}@example.com"))
        db.commit()


def _seed_channel_with_video(db: Session, owner_id: str, *, thumbnail_key=None) -> Channel:
    _ensure_user(db, owner_id)
    channel = Channel(owner_id=owner_id)
    db.add(channel)
    db.commit()
    db.refresh(channel)

    category = Category(name="cat")
    db.add(category)
    db.commit()
    db.refresh(category)

    db.add(Video(
        channel_id=channel.id, category_id=category.id, title="테스트영상",
        minio_key="videos/v/1080p.mp4", status="ready", thumbnail_key=thumbnail_key,
    ))
    db.commit()
    return channel


@pytest.fixture
def patch_presign(monkeypatch):
    monkeypatch.setattr(minio_logic, "get_presigned_url", lambda key, **k: f"signed://{key}")


# ── 생성 ─────────────────────────────────────────────────

def test_create_channel(auth_client):
    client, username = auth_client
    res = client.post("/channel")
    assert res.status_code == 201
    data = res.json()
    assert data["owner_id"] == username
    assert data["name"] == "테스트유저"
    assert data["id"]


def test_create_channel_duplicate_conflict(auth_client):
    client, _ = auth_client
    assert client.post("/channel").status_code == 201
    # 한 사용자당 채널 1개 제약 → 두 번째는 409.
    assert client.post("/channel").status_code == 409


def test_create_channel_with_avatar_updates_user(auth_client, db_session, monkeypatch):
    # 채널 아바타는 별도 컬럼이 아니라 소유 유저의 avatar_url(단일 소스)에 저장된다.
    client, username = auth_client
    monkeypatch.setattr(
        minio_logic, "upload_user_avatar", lambda user_id, f: f"avatars/{user_id}.jpg"
    )
    res = client.post(
        "/channel",
        files={"avatar": ("pic.jpg", b"\xff\xd8\xff", "image/jpeg")},
    )
    assert res.status_code == 201
    db_session.expire_all()
    assert db_session.get(User, username).avatar_url == f"avatars/{username}.jpg"


# ── 조회 ─────────────────────────────────────────────────

def test_get_channel_not_found(client: TestClient):
    assert client.get("/channel/does-not-exist", headers=JSON).status_code == 404


def test_get_channel_json_for_anonymous(client: TestClient, db_session, patch_presign):
    channel = _seed_channel_with_video(db_session, "someone", thumbnail_key="t.jpg")
    res = client.get(f"/channel/{channel.id}", headers=JSON)
    assert res.status_code == 200
    data = res.json()
    assert data["name"] == "소유자"          # 소유자 User.name
    assert data["video_count"] == 1
    assert data["is_owner"] is False           # 비로그인
    assert data["videos"][0]["thumbnail_url"] == "signed://t.jpg"


def test_get_channel_is_owner_for_logged_in_owner(auth_client, db_session, patch_presign):
    client, username = auth_client
    channel = _seed_channel_with_video(db_session, username)
    res = client.get(f"/channel/{channel.id}", headers=JSON)
    assert res.status_code == 200
    assert res.json()["is_owner"] is True
