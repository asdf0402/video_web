"""좋아요(👍) 라우트 — auth_client + 인메모리 SQLite 통합 테스트."""
from fastapi.testclient import TestClient

from .test_videos import JSON, _seed_video, patch_external  # noqa: F401  (fixture re-export)


# ── 좋아요 추가/취소 ─────────────────────────────────────

def test_like_then_unlike(auth_client, db_session, patch_external):
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id="someone", status="ready")

    res = client.post(f"/video/{video.id}/like")
    assert res.status_code == 200
    data = res.json()
    assert data["liked"] is True
    assert data["like_count"] == 1

    # 같은 유저가 다시 눌러도 멱등(중복 좋아요 없음).
    again = client.post(f"/video/{video.id}/like").json()
    assert again["liked"] is True
    assert again["like_count"] == 1

    # 좋아요 취소 → 0 복귀.
    off = client.delete(f"/video/{video.id}/like").json()
    assert off["liked"] is False
    assert off["like_count"] == 0


def test_like_requires_auth(client: TestClient, db_session):
    _, video = _seed_video(db_session, status="ready")
    assert client.post(f"/video/{video.id}/like").status_code == 401


def test_like_missing_video_404(auth_client):
    client, _ = auth_client
    assert client.post("/video/does-not-exist/like").status_code == 404


# ── 재생 응답에 좋아요 상태 노출 ─────────────────────────

def test_playback_includes_like_state(auth_client, db_session, patch_external):
    client, username = auth_client
    _, video = _seed_video(db_session, owner_id="someone", status="ready")

    # 좋아요 전: like_count=0, liked=False.
    before = client.get(f"/video/{video.id}", headers=JSON).json()
    assert before["like_count"] == 0
    assert before["liked"] is False

    client.post(f"/video/{video.id}/like")

    after = client.get(f"/video/{video.id}", headers=JSON).json()
    assert after["like_count"] == 1
    assert after["liked"] is True


def test_playback_like_count_anonymous(client: TestClient, db_session, patch_external):
    # 비로그인 조회에서도 like_count는 보이고 liked는 항상 False.
    _, video = _seed_video(db_session, status="ready")
    data = client.get(f"/video/{video.id}", headers=JSON).json()
    assert data["like_count"] == 0
    assert data["liked"] is False
