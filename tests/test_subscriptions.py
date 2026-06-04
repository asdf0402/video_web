"""구독/구독취소 라우트 — auth_client + 인메모리 SQLite 통합 테스트."""
from fastapi.testclient import TestClient

from video_web_src.backend.data.database_table.channel_table import Channel

from .test_channels import JSON, _seed_channel_with_video, patch_presign  # noqa: F401


# ── 구독/구독취소 ────────────────────────────────────────

def test_subscribe_then_unsubscribe(auth_client, db_session):
    client, _ = auth_client
    channel = _seed_channel_with_video(db_session, "someone")

    res = client.post(f"/channel/{channel.id}/subscribe")
    assert res.status_code == 200
    data = res.json()
    assert data["subscribed"] is True
    assert data["subscribe_num"] == 1
    db_session.expire_all()
    assert db_session.get(Channel, channel.id).subscribe_num == 1

    # 멱등: 같은 유저가 다시 구독해도 카운터는 1.
    again = client.post(f"/channel/{channel.id}/subscribe").json()
    assert again["subscribed"] is True
    assert again["subscribe_num"] == 1

    # 구독취소 → 0 복귀.
    off = client.delete(f"/channel/{channel.id}/subscribe").json()
    assert off["subscribed"] is False
    assert off["subscribe_num"] == 0
    db_session.expire_all()
    assert db_session.get(Channel, channel.id).subscribe_num == 0


def test_subscribe_requires_auth(client: TestClient, db_session):
    channel = _seed_channel_with_video(db_session, "someone")
    assert client.post(f"/channel/{channel.id}/subscribe").status_code == 401


def test_subscribe_missing_channel_404(auth_client):
    client, _ = auth_client
    assert client.post("/channel/does-not-exist/subscribe").status_code == 404


def test_cannot_subscribe_own_channel(auth_client, db_session):
    client, username = auth_client
    channel = _seed_channel_with_video(db_session, username)
    assert client.post(f"/channel/{channel.id}/subscribe").status_code == 400


# ── 채널 응답에 구독 상태 노출 ───────────────────────────

def test_channel_data_reflects_is_subscribed(auth_client, db_session, patch_presign):
    client, _ = auth_client
    channel = _seed_channel_with_video(db_session, "someone")

    before = client.get(f"/channel/{channel.id}", headers=JSON).json()
    assert before["is_subscribed"] is False

    client.post(f"/channel/{channel.id}/subscribe")

    after = client.get(f"/channel/{channel.id}", headers=JSON).json()
    assert after["is_subscribed"] is True
    assert after["subscribe_num"] == 1


def test_channel_data_is_subscribed_false_for_anonymous(client: TestClient, db_session, patch_presign):
    channel = _seed_channel_with_video(db_session, "someone")
    data = client.get(f"/channel/{channel.id}", headers=JSON).json()
    assert data["is_subscribed"] is False
