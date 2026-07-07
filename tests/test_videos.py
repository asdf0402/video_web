"""영상 재생/목록/삭제 라우트 — MinIO/Mongo를 monkeypatch한 mock 통합 테스트."""
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from video_web_src.backend.data import comment as comment_data, objects, video as video_data, watch_history as watch_history_data
from video_web_src.backend.data.tables.category import Category
from video_web_src.backend.data.tables.channel import Channel
from video_web_src.backend.data.tables.user import User
from video_web_src.backend.data.tables.video import Video
from video_web_src.backend.data.tables.video_variant import VideoVariant


# GET /video/{id}는 채널처럼 Accept 헤더로 분기한다(JSON 요청만 재생 데이터, 그 외엔 player.html).
JSON = {"accept": "application/json"}


# ── 시드 헬퍼 ─────────────────────────────────────────────

def _ensure_user(db: Session, uid: str):
    if db.get(User, uid) is None:
        db.add(User(id=uid, password="x", name="소유자", email=f"{uid}@example.com"))
        db.commit()


def _seed_video(db: Session, *, owner_id="owner", status="ready",
                visibility="public", thumbnail_key=None, view_count=5,
                category_name="cat"):
    """채널 + 카테고리 + 영상을 한 번에 만들어 (channel, video) 반환.

    Category.name은 unique라 같은 이름은 재사용한다(여러 번 시드해도 안전).
    """
    _ensure_user(db, owner_id)
    channel = Channel(owner_id=owner_id)
    db.add(channel)
    db.commit()
    db.refresh(channel)

    category = db.exec(select(Category).where(Category.name == category_name)).first()
    if category is None:
        category = Category(name=category_name)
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
    monkeypatch.setattr(video_data, "get_video_url", lambda key, **k: f"signed://{key}")
    monkeypatch.setattr(objects, "get_presigned_url", lambda key, **k: f"signed://{key}")
    monkeypatch.setattr(video_data, "increment_view_count", lambda *a, **k: None)
    # 로그인 사용자의 ready 영상 재생은 시청기록(Mongo)을 읽고/쓰므로 무력화한다.
    async def _azero(*a, **k):
        return 0
    async def _anoop(*a, **k):
        return None
    monkeypatch.setattr(watch_history_data, "get_position", _azero)
    monkeypatch.setattr(watch_history_data, "upsert_watch_history", _anoop)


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


# ── 수정 ─────────────────────────────────────────────────

def test_update_video_owner(auth_client, db_session, patch_external):
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username)

    res = client.patch(f"/video/{video.id}", json={"title": "새 제목", "description": "새 설명"})
    assert res.status_code == 200
    data = res.json()
    assert data["title"] == "새 제목"
    assert data["description"] == "새 설명"
    assert data["visibility"] == "public"  # 안 보낸 필드는 유지

    # 재생 JSON에도 반영된다.
    playback = client.get(f"/video/{video.id}", headers=JSON).json()
    assert playback["title"] == "새 제목"


def test_update_video_forbidden_for_stranger(auth_client, db_session):
    client, _ = auth_client
    _, video = _seed_video(db_session, owner_id="someone")
    assert client.patch(f"/video/{video.id}", json={"title": "x"}).status_code == 403


def test_update_video_requires_login(client: TestClient, db_session):
    _, video = _seed_video(db_session)
    assert client.patch(f"/video/{video.id}", json={"title": "x"}).status_code == 401


def test_update_video_unknown_404(auth_client):
    client, _ = auth_client
    assert client.patch("/video/no-such", json={"title": "x"}).status_code == 404


def test_update_video_validation(auth_client, db_session):
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username)
    assert client.patch(f"/video/{video.id}", json={"title": "   "}).status_code == 422
    assert client.patch(f"/video/{video.id}", json={"visibility": "secret"}).status_code == 422


def test_update_visibility_private_clears_feed(auth_client, db_session, patch_external):
    """public→private 전환은 캐시된 피드(전역/개인화)에서 즉시 사라져야 한다."""
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username)

    # 전역 최신순 캐시를 데운다.
    assert video.id in [v["id"] for v in client.get("/videos").json()["videos"]]

    res = client.patch(f"/video/{video.id}", json={"visibility": "private"})
    assert res.status_code == 200

    # 캐시가 비워져 다음 요청은 DB에서 다시 조회 → 비공개 영상이 빠진다.
    assert video.id not in [v["id"] for v in client.get("/videos").json()["videos"]]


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
    monkeypatch.setattr(video_data, "delete_video_objects", lambda *a, **k: None)
    monkeypatch.setattr(video_data, "delete_video_documents", _adelete)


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


# ── 시청기록(watch history) ───────────────────────────────

def test_playback_includes_resume_position(auth_client, db_session, patch_external, monkeypatch):
    # get_position이 내려준 저장 위치가 재생 응답의 resume_position_sec로 노출된다.
    async def _pos(*a, **k):
        return 42
    monkeypatch.setattr(watch_history_data, "get_position", _pos)
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username, status="ready")
    data = client.get(f"/video/{video.id}", headers=JSON).json()
    assert data["resume_position_sec"] == 42


def test_playback_records_watch_history_for_logged_in(auth_client, db_session, patch_external, monkeypatch):
    calls = []
    async def _capture(user_id, video_id, position_sec=None, channel_id=None,
                       category_id=None, duration_sec=None):
        calls.append((user_id, video_id, position_sec, channel_id, category_id))
    monkeypatch.setattr(watch_history_data, "upsert_watch_history", _capture)
    client, username = auth_client
    channel, video = _seed_video(db_session, owner_id=username, status="ready")
    assert client.get(f"/video/{video.id}", headers=JSON).status_code == 200
    # 로드 시 background task가 위치 없이("봤다"만) + 추천 메타(채널/카테고리)를 기록한다.
    assert calls == [(username, video.id, None, channel.id, video.category_id)]


def test_playback_count_zero_skips_view_and_history(auth_client, db_session, patch_external, monkeypatch):
    # ?count=0(presigned 만료 복구·처리상태 폴링)은 조회수 증가·시청기록 기록을 모두 건너뛴다.
    view_calls, history_calls = [], []
    async def _capture(*a, **k):
        history_calls.append(a)
    monkeypatch.setattr(watch_history_data, "upsert_watch_history", _capture)
    monkeypatch.setattr(video_data, "increment_view_count", lambda *a, **k: view_calls.append(a))
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username, status="ready")

    assert client.get(f"/video/{video.id}?count=0", headers=JSON).status_code == 200
    assert view_calls == []
    assert history_calls == []

    # 파라미터 없는 일반 재조회는 그대로 집계된다.
    assert client.get(f"/video/{video.id}", headers=JSON).status_code == 200
    assert len(view_calls) == 1
    assert len(history_calls) == 1


def test_playback_no_history_for_anonymous(client: TestClient, db_session, patch_external, monkeypatch):
    calls = []
    async def _capture(*a, **k):
        calls.append(a)
    monkeypatch.setattr(watch_history_data, "upsert_watch_history", _capture)
    _, video = _seed_video(db_session, status="ready")
    assert client.get(f"/video/{video.id}", headers=JSON).status_code == 200
    assert calls == []  # 비로그인은 시청기록을 남기지 않는다.


def test_save_progress_requires_login(client: TestClient, db_session):
    _, video = _seed_video(db_session, status="ready")
    assert client.post(f"/video/{video.id}/progress", json={"position_sec": 10}).status_code == 401


def test_save_progress_rejects_negative(auth_client):
    client, _ = auth_client
    assert client.post("/video/v1/progress", json={"position_sec": -1}).status_code == 422


def test_save_progress_persists(auth_client, monkeypatch):
    calls = []
    async def _capture(user_id, video_id, position_sec=None):
        calls.append((user_id, video_id, position_sec))
    monkeypatch.setattr(watch_history_data, "upsert_watch_history", _capture)
    client, username = auth_client
    assert client.post("/video/v1/progress", json={"position_sec": 120}).status_code == 204
    assert calls == [(username, "v1", 120)]


def test_history_requires_login(client: TestClient):
    assert client.get("/history").status_code == 401


def test_history_lists_recent_with_meta(auth_client, db_session, patch_external, monkeypatch):
    client, username = auth_client
    channel, v1 = _seed_video(db_session, owner_id=username, status="ready",
                              thumbnail_key="videos/v1/thumbnail.jpg")
    # 두 번째 영상은 같은 채널/카테고리에 직접 추가(채널 owner·카테고리 name 유니크 회피).
    v2 = Video(channel_id=channel.id, category_id=v1.category_id, title="둘째영상",
               minio_key="videos/v2/1080p.mp4", status="ready")
    db_session.add(v2)
    db_session.commit()
    db_session.refresh(v2)

    async def _recent(user_id, limit=50):
        # 최근 본 순. 삭제된 영상(없는 id)은 응답에서 빠져야 한다.
        return [
            {"video_id": v1.id, "position_sec": 30, "watched_at": "2026-06-08T00:00:00+00:00"},
            {"video_id": "deleted-id", "position_sec": 0, "watched_at": "2026-06-07T00:00:00+00:00"},
            {"video_id": v2.id, "position_sec": 0, "watched_at": "2026-06-06T00:00:00+00:00"},
        ]
    monkeypatch.setattr(watch_history_data, "get_recent_history", _recent)

    items = client.get("/history").json()["history"]
    assert [it["id"] for it in items] == [v1.id, v2.id]  # 없는 영상은 누락, 순서 보존
    assert items[0]["position_sec"] == 30
    assert items[0]["thumbnail_url"] == "signed://videos/v1/thumbnail.jpg"
    assert items[0]["watched_at"] == "2026-06-08T00:00:00+00:00"
    assert items[0]["channel_name"] == "테스트유저"  # auth 유저(채널 소유자) 이름


# ── 쿼리 파라미터 검증 ────────────────────────────────────

def test_videos_page_zero_rejected(client: TestClient):
    # page<=0은 음수 OFFSET(503)이 아니라 422로 선차단돼야 한다.
    assert client.get("/videos?page=0").status_code == 422
    assert client.get("/videos?page=-1").status_code == 422


def test_videos_category_zero_rejected(client: TestClient):
    assert client.get("/videos?category=0").status_code == 422


# ── 댓글(comment) ─────────────────────────────────────────

def test_add_comment_requires_login(client: TestClient, db_session):
    _, video = _seed_video(db_session, status="ready")
    assert client.post(f"/video/{video.id}/comments", json={"text": "안녕"}).status_code == 401


def test_add_comment_rejects_blank(auth_client, db_session):
    client, _ = auth_client
    _, video = _seed_video(db_session, status="ready")
    assert client.post(f"/video/{video.id}/comments", json={"text": "   "}).status_code == 422


def test_add_comment_missing_video_404(auth_client, monkeypatch):
    async def _add(*a, **k):  # 호출되면 안 되지만 안전망으로 무력화
        return {}
    monkeypatch.setattr(comment_data, "add_comment", _add)
    client, _ = auth_client
    assert client.post("/video/no-such/comments", json={"text": "안녕"}).status_code == 404


def test_add_comment_success(auth_client, db_session, patch_external, monkeypatch):
    calls = []
    async def _add(video_id, user_id, text):
        calls.append((video_id, user_id, text))
        return {"_id": "c1", "video_id": video_id, "user_id": user_id, "text": text,
                "likes": 0, "created_at": "2026-06-08T00:00:00+00:00"}
    monkeypatch.setattr(comment_data, "add_comment", _add)
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username, status="ready")

    res = client.post(f"/video/{video.id}/comments", json={"text": "좋은 영상"})
    assert res.status_code == 201
    assert calls == [(video.id, username, "좋은 영상")]
    item = res.json()
    assert item["id"] == "c1"
    assert item["text"] == "좋은 영상"
    assert item["author_name"] == "테스트유저"  # 작성자(auth 유저) 이름이 결합된다


def test_get_comments_lists_with_meta(auth_client, db_session, patch_external, monkeypatch):
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username, status="ready")

    async def _get(video_id, limit=50):
        return [
            {"_id": "c1", "user_id": username, "text": "첫 댓글", "likes": 2,
             "created_at": "2026-06-08T00:00:00+00:00"},
            {"_id": "c2", "user_id": "ghost", "text": "탈퇴유저 댓글", "likes": 0,
             "created_at": "2026-06-07T00:00:00+00:00"},
        ]
    monkeypatch.setattr(comment_data, "get_comments", _get)

    data = client.get(f"/video/{video.id}/comments").json()
    assert data["total"] == 2
    assert [c["id"] for c in data["comments"]] == ["c1", "c2"]
    assert data["comments"][0]["author_name"] == "테스트유저"
    assert data["comments"][0]["likes"] == 2
    # 존재하지 않는 작성자는 빈 이름/아바타 없음으로 둔다(목록에서 빠지지는 않는다).
    assert data["comments"][1]["author_name"] == ""
    assert data["comments"][1]["author_avatar"] is None


def test_get_comments_allows_anonymous(client: TestClient, db_session, monkeypatch):
    async def _get(video_id, limit=50):
        return []
    monkeypatch.setattr(comment_data, "get_comments", _get)
    _, video = _seed_video(db_session, status="ready")
    res = client.get(f"/video/{video.id}/comments")
    assert res.status_code == 200
    assert res.json() == {"comments": [], "total": 0}


# ── 댓글·좋아요 visibility 가드 ───────────────────────────
# private/비ready 영상은 id를 알아도 소유자 외에는 댓글·좋아요에 접근 불가(404).

def test_get_comments_missing_video_404(client: TestClient, monkeypatch):
    async def _get(video_id, limit=50):
        return []  # 호출되면 안 되지만 안전망으로 무력화
    monkeypatch.setattr(comment_data, "get_comments", _get)
    assert client.get("/video/no-such/comments").status_code == 404


def test_get_comments_private_hidden_from_anonymous(client: TestClient, db_session, monkeypatch):
    async def _get(video_id, limit=50):
        return []
    monkeypatch.setattr(comment_data, "get_comments", _get)
    _, video = _seed_video(db_session, owner_id="someone", visibility="private")
    assert client.get(f"/video/{video.id}/comments").status_code == 404


def test_get_comments_private_visible_to_owner(auth_client, db_session, monkeypatch):
    async def _get(video_id, limit=50):
        return []
    monkeypatch.setattr(comment_data, "get_comments", _get)
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username, visibility="private")
    assert client.get(f"/video/{video.id}/comments").status_code == 200


def test_add_comment_private_video_forbidden_for_stranger(auth_client, db_session, monkeypatch):
    async def _add(*a, **k):
        raise AssertionError("가드가 막아야 하므로 호출되면 안 된다")
    monkeypatch.setattr(comment_data, "add_comment", _add)
    client, _ = auth_client
    _, video = _seed_video(db_session, owner_id="someone", visibility="private")
    assert client.post(f"/video/{video.id}/comments", json={"text": "안녕"}).status_code == 404


def test_add_comment_processing_video_forbidden_for_stranger(auth_client, db_session, monkeypatch):
    async def _add(*a, **k):
        raise AssertionError("가드가 막아야 하므로 호출되면 안 된다")
    monkeypatch.setattr(comment_data, "add_comment", _add)
    client, _ = auth_client
    _, video = _seed_video(db_session, owner_id="someone", status="processing")
    assert client.post(f"/video/{video.id}/comments", json={"text": "안녕"}).status_code == 404


def test_add_comment_processing_video_allowed_for_owner(auth_client, db_session, patch_external, monkeypatch):
    async def _add(video_id, user_id, text):
        return {"_id": "c1", "video_id": video_id, "user_id": user_id, "text": text,
                "likes": 0, "created_at": "2026-06-08T00:00:00+00:00"}
    monkeypatch.setattr(comment_data, "add_comment", _add)
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username, status="processing")
    assert client.post(f"/video/{video.id}/comments", json={"text": "내 영상"}).status_code == 201


def test_like_private_video_forbidden_for_stranger(auth_client, db_session):
    client, _ = auth_client
    _, video = _seed_video(db_session, owner_id="someone", visibility="private")
    assert client.post(f"/video/{video.id}/like").status_code == 404


def test_like_processing_video_forbidden_for_stranger(auth_client, db_session):
    client, _ = auth_client
    _, video = _seed_video(db_session, owner_id="someone", status="processing")
    assert client.post(f"/video/{video.id}/like").status_code == 404


def test_like_private_video_allowed_for_owner(auth_client, db_session, patch_external):
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id=username, visibility="private")
    res = client.post(f"/video/{video.id}/like")
    assert res.status_code == 200
    assert res.json()["liked"] is True


def test_delete_comment_requires_login(client: TestClient):
    assert client.delete("/video/v1/comments/c1").status_code == 401


def test_delete_comment_not_found_404(auth_client, monkeypatch):
    async def _del(video_id, comment_id, user_id):
        return False  # 없거나, 해당 영상의 댓글이 아니거나, 본인 것이 아님
    monkeypatch.setattr(comment_data, "delete_comment", _del)
    client, _ = auth_client
    assert client.delete("/video/v1/comments/c1").status_code == 404


def test_delete_comment_success(auth_client, monkeypatch):
    calls = []
    async def _del(video_id, comment_id, user_id):
        calls.append((video_id, comment_id, user_id))
        return True
    monkeypatch.setattr(comment_data, "delete_comment", _del)
    client, username = auth_client
    assert client.delete("/video/v1/comments/c1").status_code == 204
    # URL 경로의 video_id까지 그대로 전달돼 삭제 필터에 쓰인다.
    assert calls == [("v1", "c1", username)]
