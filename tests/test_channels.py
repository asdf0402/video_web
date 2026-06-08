"""채널 생성/조회 라우트 — MinIO를 monkeypatch한 mock 통합 테스트."""
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from video_web_src.backend.data import minio_logic
from video_web_src.backend.data.postgresql_table.category_table import Category
from video_web_src.backend.data.postgresql_table.channel_table import Channel
from video_web_src.backend.data.postgresql_table.user_table import User
from video_web_src.backend.data.postgresql_table.video_table import Video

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


def test_create_channel_avatar_upload_failure_allows_retry(auth_client, db_session, monkeypatch):
    # 아바타 업로드(MinIO)가 실패하면 채널도 생성되지 않아야 한다(단일 트랜잭션).
    # 그래야 사용자가 재시도로 복구할 수 있고 409에 갇히지 않는다.
    client, username = auth_client

    def boom(user_id, f):
        raise RuntimeError("MinIO down")

    monkeypatch.setattr(minio_logic, "upload_user_avatar", boom)
    # TestClient는 서버 예외를 그대로 재전파한다(실서버에선 500).
    with pytest.raises(RuntimeError):
        client.post(
            "/channel",
            files={"avatar": ("pic.jpg", b"\xff\xd8\xff", "image/jpeg")},
        )
    db_session.expire_all()
    # 채널도 avatar_url도 남아있지 않아야 한다.
    assert db_session.get(User, username).avatar_url is None
    from sqlmodel import select
    assert db_session.exec(select(Channel).where(Channel.owner_id == username)).first() is None

    # 재시도(아바타 없이)는 409가 아니라 201로 성공해야 한다.
    monkeypatch.setattr(
        minio_logic, "upload_user_avatar", lambda user_id, f: f"avatars/{user_id}.jpg"
    )
    assert client.post("/channel").status_code == 201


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
