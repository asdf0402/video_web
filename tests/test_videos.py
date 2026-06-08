"""영상 재생/목록/삭제 라우트 — MinIO/Mongo를 monkeypatch한 mock 통합 테스트."""
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from video_web_src.backend.data import minio_logic, mongodb_logic, postgresql_logic
from video_web_src.backend.data.database_table.category_table import Category
from video_web_src.backend.data.database_table.channel_table import Channel
from video_web_src.backend.data.database_table.user_table import User
from video_web_src.backend.data.database_table.video_table import Video
from video_web_src.backend.data.database_table.video_variant_table import VideoVariant


# GET /video/{id}는 채널처럼 Accept 헤더로 분기한다(JSON 요청만 재생 데이터, 그 외엔 player.html).
JSON = {"accept": "application/json"}


# ── 시드 헬퍼 ─────────────────────────────────────────────

def _ensure_user(db: Session, uid: str):
    if db.get(User, uid) is None:
        db.add(User(id=uid, password="x", name="소유자", email=f"{uid}@example.com"))
        db.commit()


def _seed_video(db: Session, *, owner_id="owner", status="ready",
                visibility="public", thumbnail_key=None, view_count=5):
    """채널 + 카테고리 + 영상을 한 번에 만들어 (channel, video) 반환."""
    _ensure_user(db, owner_id)
    channel = Channel(owner_id=owner_id)
    db.add(channel)
    db.commit()
    db.refresh(channel)

    category = Category(name="cat")
    db.add(category)
    db.commit()
    db.refresh(category)

    video = Video(
        channel_id=channel.id,
        category_id=category.id,
        title="테스트영상",
        minio_key="videos/v/1080p.mp4",
        status=status,
        visibility=visibility,
        thumbnail_key=thumbnail_key,
        view_count=view_count,
    )
    db.add(video)
    db.commit()
    db.refresh(video)
    return channel, video


@pytest.fixture
def patch_external(monkeypatch):
    # presign은 가짜 URL, 조회수 증가 백그라운드 작업은 무력화(별도 엔진/테이블 회피).
    monkeypatch.setattr(minio_logic, "get_video_url", lambda key, **k: f"signed://{key}")
    monkeypatch.setattr(minio_logic, "get_presigned_url", lambda key, **k: f"signed://{key}")
    monkeypatch.setattr(postgresql_logic, "increment_view_count", lambda *a, **k: None)


# ── 재생(playback) ───────────────────────────────────────

def test_playback_ready_returns_qualities(client: TestClient, db_session, patch_external):
    _, video = _seed_video(db_session, status="ready")
    db_session.add(VideoVariant(video_id=video.id, resolution=1080, minio_key=video.minio_key))
    db_session.add(VideoVariant(video_id=video.id, resolution=720, minio_key="videos/v/720p.mp4"))
    db_session.commit()

    res = client.get(f"/video/{video.id}", headers=JSON)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ready"
    assert [q["resolution"] for q in data["qualities"]] == [1080, 720]  # 높은 순
    assert data["default_url"] == f"signed://{video.minio_key}"
    assert data["views"] == 5


def test_playback_processing_returns_minimal(client: TestClient, db_session):
    _, video = _seed_video(db_session, status="processing")
    res = client.get(f"/video/{video.id}", headers=JSON)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "processing"
    assert data["qualities"] == []
    assert data["default_url"] is None


def test_playback_missing_video_404(client: TestClient):
    assert client.get("/video/does-not-exist", headers=JSON).status_code == 404


def test_playback_private_hidden_from_anonymous(client: TestClient, db_session):
    _, video = _seed_video(db_session, owner_id="someone", visibility="private")
    # 비소유자(비로그인)에게는 존재 자체를 숨겨 404.
    assert client.get(f"/video/{video.id}", headers=JSON).status_code == 404


def test_playback_private_visible_to_owner(auth_client, db_session, patch_external):
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username, visibility="private")
    assert client.get(f"/video/{video.id}", headers=JSON).status_code == 200


# ── 목록 ─────────────────────────────────────────────────

def test_videos_lists_ready_public(client: TestClient, db_session, patch_external):
    _, video = _seed_video(db_session, status="ready", visibility="public",
                           thumbnail_key="videos/v/thumbnail.jpg")
    res = client.get("/videos")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    item = data["videos"][0]
    assert item["id"] == video.id
    assert item["title"] == "테스트영상"
    assert item["views"] == 5
    assert item["thumbnail_url"] == "signed://videos/v/thumbnail.jpg"
    assert item["channel_name"] == "소유자"
    # 아바타 없는 소유자는 channel_avatar=None, 업로드 시각은 ISO 문자열로 노출.
    assert item["channel_avatar"] is None
    assert item["uploaded_at"] == video.uploaded_at.isoformat()


def test_videos_includes_signed_channel_avatar(client: TestClient, db_session, patch_external):
    channel, _ = _seed_video(db_session, status="ready", visibility="public")
    owner = db_session.get(User, channel.owner_id)
    owner.avatar_url = "avatars/owner.png"  # MinIO 키
    db_session.add(owner)
    db_session.commit()
    item = client.get("/videos").json()["videos"][0]
    # 키는 presigned URL로 변환되어 노출된다.
    assert item["channel_avatar"] == "signed://avatars/owner.png"


# ── 삭제 ─────────────────────────────────────────────────

@pytest.fixture
def patch_delete(monkeypatch):
    # 외부 저장소 정리 부수효과를 차단한다(MinIO 동기, Mongo 비동기).
    async def _adelete(*a, **k):
        return None
    monkeypatch.setattr(minio_logic, "delete_video_objects", lambda *a, **k: None)
    monkeypatch.setattr(mongodb_logic, "delete_video_documents", _adelete)


def test_delete_video_by_owner(auth_client, db_session, patch_delete, patch_external):
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username)
    # 삭제 전 피드를 캐시에 채운다(영상이 포함된 상태).
    assert any(v["id"] == video.id for v in client.get("/videos").json()["videos"])

    assert client.delete(f"/video/{video.id}").status_code == 204
    # 삭제 후엔 조회 404.
    assert client.get(f"/video/{video.id}", headers=JSON).status_code == 404
    # 삭제가 피드 캐시를 무효화해, 깨진 썸네일 카드로 남지 않는다.
    assert all(v["id"] != video.id for v in client.get("/videos").json()["videos"])


def test_delete_video_by_non_owner_forbidden(auth_client, db_session, patch_delete):
    client, _ = auth_client
    _, video = _seed_video(db_session, owner_id="someone-else")
    assert client.delete(f"/video/{video.id}").status_code == 403
