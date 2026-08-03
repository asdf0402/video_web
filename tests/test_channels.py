"""채널 생성/조회 라우트 — MinIO를 monkeypatch한 mock 통합 테스트."""
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlmodel import Session, select

from video_web_src.backend.data import objects, user_avatar
from video_web_src.backend.data.tables.category import Category
from video_web_src.backend.data.tables.channel import Channel
from video_web_src.backend.data.tables.user import User
from video_web_src.backend.data.tables.video import Video

JSON = {"accept": "application/json"}


def _image_bytes(fmt: str) -> bytes:
    # 아바타 검증이 Pillow 재인코딩을 거치므로 진짜 이미지 바이트가 필요하다.
    buf = io.BytesIO()
    Image.new("RGB", (2, 2), color=(10, 20, 30)).save(buf, format=fmt)
    return buf.getvalue()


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
    monkeypatch.setattr(objects, "get_presigned_url", lambda key, **k: f"signed://{key}")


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
        user_avatar, "upload_user_avatar", lambda user_id, *a, **k: f"avatars/{user_id}.jpg"
    )
    res = client.post(
        "/channel",
        files={"avatar": ("pic.jpg", _image_bytes("JPEG"), "image/jpeg")},
    )
    assert res.status_code == 201
    db_session.expire_all()
    assert db_session.get(User, username).avatar_url == f"avatars/{username}.jpg"


def test_create_channel_avatar_upload_failure_allows_retry(auth_client, db_session, monkeypatch):
    # 아바타 업로드(MinIO)가 실패하면 채널도 생성되지 않아야 한다(단일 트랜잭션).
    # 그래야 사용자가 재시도로 복구할 수 있고 409에 갇히지 않는다.
    client, username = auth_client

    def boom(user_id, *a, **k):
        raise RuntimeError("MinIO down")

    monkeypatch.setattr(user_avatar, "upload_user_avatar", boom)
    # TestClient는 서버 예외를 그대로 재전파한다(실서버에선 500).
    with pytest.raises(RuntimeError):
        client.post(
            "/channel",
            files={"avatar": ("pic.jpg", _image_bytes("JPEG"), "image/jpeg")},
        )
    db_session.expire_all()
    # 채널도 avatar_url도 남아있지 않아야 한다.
    assert db_session.get(User, username).avatar_url is None
    assert db_session.exec(select(Channel).where(Channel.owner_id == username)).first() is None

    # 재시도(아바타 없이)는 409가 아니라 201로 성공해야 한다.
    monkeypatch.setattr(
        user_avatar, "upload_user_avatar", lambda user_id, *a, **k: f"avatars/{user_id}.jpg"
    )
    assert client.post("/channel").status_code == 201


# ── 조회 ─────────────────────────────────────────────────

def test_get_channel_not_found(client: TestClient):
    assert client.get("/channel/does-not-exist", headers=JSON).status_code == 404


def test_get_channel_page_zero_rejected(client: TestClient, db_session, patch_presign):
    # page<=0은 음수 OFFSET(503)이 아니라 422로 선차단돼야 한다.
    channel = _seed_channel_with_video(db_session, "someone")
    assert client.get(f"/channel/{channel.id}?page=0", headers=JSON).status_code == 422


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


def _add_video(db: Session, channel: Channel, title: str, *, visibility="public", status="ready"):
    category = db.exec(select(Category)).first()
    db.add(Video(
        channel_id=channel.id, category_id=category.id, title=title,
        minio_key=f"videos/{title}/1080p.mp4", visibility=visibility, status=status,
    ))
    db.commit()


def _seed_mixed_visibility_channel(db: Session, owner_id: str) -> Channel:
    # 기본 시드(공개+ready 1개)에 비공개·처리중 영상을 더한다.
    channel = _seed_channel_with_video(db, owner_id)
    _add_video(db, channel, "비공개영상", visibility="private")
    _add_video(db, channel, "처리중영상", status="processing")
    return channel


def test_get_channel_hides_nonpublic_videos_from_anonymous(client: TestClient, db_session, patch_presign):
    # 방문자에게는 공개+ready 영상만 — 비공개/처리중 영상의 제목·썸네일 유출 방지.
    channel = _seed_mixed_visibility_channel(db_session, "someone")
    data = client.get(f"/channel/{channel.id}", headers=JSON).json()
    assert [v["title"] for v in data["videos"]] == ["테스트영상"]
    assert data["total"] == 1
    assert data["video_count"] == 1


def test_get_channel_hides_nonpublic_videos_from_stranger(auth_client, db_session, patch_presign):
    client, _ = auth_client
    channel = _seed_mixed_visibility_channel(db_session, "someone")
    data = client.get(f"/channel/{channel.id}", headers=JSON).json()
    assert data["total"] == 1


def test_get_channel_owner_sees_all_videos(auth_client, db_session, patch_presign):
    # 소유자는 채널 관리 탭에서 비공개/처리중 영상도 관리해야 하므로 전체를 본다.
    client, username = auth_client
    channel = _seed_mixed_visibility_channel(db_session, username)
    data = client.get(f"/channel/{channel.id}", headers=JSON).json()
    assert data["total"] == 3
    assert {v["title"] for v in data["videos"]} == {"테스트영상", "비공개영상", "처리중영상"}


# ── 수정 ─────────────────────────────────────────────────

def test_update_channel_owner(auth_client, db_session, patch_presign):
    client, username = auth_client
    channel = _seed_channel_with_video(db_session, username)

    res = client.patch(
        f"/channel/{channel.id}",
        data={"name": "새 채널명", "description": "새 설명"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["name"] == "새 채널명"
    assert data["description"] == "새 설명"

    # 채널명은 소유 유저 User.name(단일 소스) — 채널 조회와 /me 양쪽에 반영된다.
    assert client.get(f"/channel/{channel.id}", headers=JSON).json()["name"] == "새 채널명"
    assert client.get("/me").json()["name"] == "새 채널명"


def test_update_channel_partial_keeps_other_fields(auth_client, db_session, patch_presign):
    client, username = auth_client
    channel = _seed_channel_with_video(db_session, username)
    res = client.patch(f"/channel/{channel.id}", data={"description": "설명만 변경"})
    assert res.status_code == 200
    assert res.json()["name"] == "테스트유저"  # 이름은 유지
    assert res.json()["description"] == "설명만 변경"


def test_update_channel_forbidden_for_stranger(auth_client, db_session):
    client, _ = auth_client
    channel = _seed_channel_with_video(db_session, "someone")
    assert client.patch(f"/channel/{channel.id}", data={"name": "x"}).status_code == 403


def test_update_channel_requires_login(client: TestClient, db_session):
    channel = _seed_channel_with_video(db_session, "someone")
    assert client.patch(f"/channel/{channel.id}", data={"name": "x"}).status_code == 401


def test_update_channel_unknown_404(auth_client):
    client, _ = auth_client
    assert client.patch("/channel/no-such", data={"name": "x"}).status_code == 404


def test_update_channel_blank_name_rejected(auth_client, db_session):
    client, username = auth_client
    channel = _seed_channel_with_video(db_session, username)
    assert client.patch(f"/channel/{channel.id}", data={"name": "   "}).status_code == 422


def test_update_channel_avatar(auth_client, db_session, patch_presign, monkeypatch):
    client, username = auth_client
    channel = _seed_channel_with_video(db_session, username)
    monkeypatch.setattr(
        user_avatar, "upload_user_avatar", lambda user_id, *a, **k: f"avatars/{user_id}.png"
    )
    res = client.patch(
        f"/channel/{channel.id}",
        files={"avatar": ("pic.png", _image_bytes("PNG"), "image/png")},
    )
    assert res.status_code == 200
    assert res.json()["avatar_url"] == f"signed://avatars/{username}.png"
    db_session.expire_all()
    assert db_session.get(User, username).avatar_url == f"avatars/{username}.png"


# ── 아바타 업로드 검증(화이트리스트·크기·재인코딩) ─────────

def test_avatar_rejects_svg(auth_client, monkeypatch):
    # avatars/*는 public-read 버킷 — SVG/HTML이 그대로 저장되면 stored XSS가 된다.
    client, _ = auth_client
    monkeypatch.setattr(
        user_avatar, "upload_user_avatar", lambda user_id, *a, **k: "avatars/x.svg"
    )
    res = client.post(
        "/channel",
        files={"avatar": ("evil.svg", b"<svg onload=alert(1)>", "image/svg+xml")},
    )
    assert res.status_code == 400


def test_avatar_rejects_html_disguised_as_png(auth_client, monkeypatch):
    # content-type만 통과시키고 실제 내용이 이미지가 아니면 Pillow 재인코딩 단계에서 거른다.
    client, _ = auth_client
    monkeypatch.setattr(
        user_avatar, "upload_user_avatar", lambda user_id, *a, **k: "avatars/x.png"
    )
    res = client.post(
        "/channel",
        files={"avatar": ("x.png", b"<html><script>alert(1)</script></html>", "image/png")},
    )
    assert res.status_code == 400


def test_avatar_rejects_oversized_image(auth_client, monkeypatch):
    client, _ = auth_client
    monkeypatch.setattr(
        user_avatar, "upload_user_avatar", lambda user_id, *a, **k: "avatars/x.png"
    )
    monkeypatch.setattr(objects, "MAX_IMAGE_BYTES", 64)  # 테스트용으로 상한을 줄인다
    res = client.post(
        "/channel",
        files={"avatar": ("big.png", _image_bytes("PNG") + b"\x00" * 128, "image/png")},
    )
    assert res.status_code == 413


def test_avatar_upload_reencodes_and_forces_extension(auth_client, monkeypatch):
    # 확장자는 클라이언트 파일명이 아니라 검증된 content-type 맵에서 강제된다.
    client, username = auth_client
    captured = {}

    def fake_upload(user_id, data, content_type, ext):
        captured.update(user_id=user_id, data=data, content_type=content_type, ext=ext)
        return f"avatars/{user_id}{ext}"

    monkeypatch.setattr(user_avatar, "upload_user_avatar", fake_upload)
    res = client.post(
        "/channel",
        files={"avatar": ("이상한이름.exe", _image_bytes("PNG"), "image/png")},
    )
    assert res.status_code == 201
    assert captured["ext"] == ".png"
    assert captured["content_type"] == "image/png"
    # 재인코딩된 바이트는 유효한 PNG여야 한다.
    assert Image.open(io.BytesIO(captured["data"])).format == "PNG"


def test_get_channel_total_views_sums_videos(client: TestClient, db_session, patch_presign):
    # 소개 탭의 '총 조회수' — 채널 영상들의 view_count 합.
    channel = _seed_channel_with_video(db_session, "someone")
    category = db_session.exec(select(Category)).first()
    db_session.add(Video(
        channel_id=channel.id, category_id=category.id, title="두번째",
        minio_key="videos/v2/1080p.mp4", status="ready", view_count=7,
    ))
    db_session.commit()

    res = client.get(f"/channel/{channel.id}", headers=JSON)
    assert res.status_code == 200
    assert res.json()["total_views"] == 7  # 첫 영상 0 + 두번째 7


# ── 채널 관리 화면 접근 권한 ─────────────────────────────
# 관리 화면은 별도 URL이라 프런트에서 버튼을 숨기는 것만으로는 막을 수 없다.
# URL을 직접 입력한 경우까지 서버가 걸러내는지 확인한다.

def test_manage_page_for_owner(auth_client, db_session):
    client, username = auth_client
    channel = _seed_channel_with_video(db_session, username)
    res = client.get(f"/channel/{channel.id}/manage")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]


def test_manage_page_redirects_stranger_to_channel(auth_client, db_session):
    """남의 채널 관리 URL을 직접 쳐도 그 채널 페이지로 돌려보낸다(관리 화면 미노출)."""
    client, _ = auth_client
    channel = _seed_channel_with_video(db_session, "someone")
    res = client.get(f"/channel/{channel.id}/manage", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == f"/channel/{channel.id}"


def test_manage_page_redirects_anonymous_to_login(client: TestClient, db_session):
    channel = _seed_channel_with_video(db_session, "someone")
    res = client.get(f"/channel/{channel.id}/manage", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/login-page"


def test_manage_page_unknown_channel_404(auth_client):
    client, _ = auth_client
    assert client.get("/channel/no-such/manage").status_code == 404
