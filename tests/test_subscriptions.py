"""구독/구독취소 라우트 — auth_client + 인메모리 SQLite 통합 테스트."""
from fastapi.testclient import TestClient
from sqlalchemy import Update, text

from video_web_src.backend.data.tables.channel import Channel
from video_web_src.backend.data.tables.subscription import Subscription
from video_web_src.backend.data.tables.user import User
from video_web_src.backend.data.tables.video import Video
from video_web_src.backend.data.subscription import unsubscribe

from .test_channels import JSON, _seed_channel_with_video, patch_presign  # noqa: F401
from .test_videos import _seed_video


def test_subscription_feed_requires_auth(client: TestClient):
    assert client.get("/videos/subscriptions").status_code == 401


def test_subscription_feed_filters_and_paginates(auth_client, db_session, patch_presign):
    client, _ = auth_client
    subscribed, original = _seed_video(db_session, owner_id="subscribed-owner")
    other, _ = _seed_video(db_session, owner_id="other-owner")
    assert client.post(f"/channel/{subscribed.id}/subscribe").status_code == 200
    db_session.add(Subscription(user_id="subscribed-owner", channel_id=other.id))
    for number in range(12):
        db_session.add(Video(
            channel_id=subscribed.id,
            category_id=original.category_id,
            title=f"Video {number}",
            minio_key=f"fixture-{number}",
            status="ready",
        ))
    for visibility, status in [("private", "ready"), ("public", "processing")]:
        db_session.add(Video(
            channel_id=subscribed.id,
            category_id=original.category_id,
            title="Excluded video",
            minio_key=f"{visibility}-{status}",
            visibility=visibility,
            status=status,
        ))
    db_session.commit()

    first_response = client.get("/videos/subscriptions")
    second_response = client.get("/videos/subscriptions?page=2")
    assert first_response.status_code == second_response.status_code == 200
    first, second = first_response.json(), second_response.json()
    assert first["total"] == second["total"] == 13
    assert len(first["videos"]) == 12
    assert len(second["videos"]) == 1
    videos = first["videos"] + second["videos"]
    assert len({video["id"] for video in videos}) == 13
    assert {video["channel_id"] for video in videos} == {subscribed.id}
    assert all(video["title"] != "Excluded video" for video in videos)

    assert client.delete(f"/channel/{subscribed.id}/subscribe").status_code == 200
    assert client.get("/videos/subscriptions").json()["videos"] == []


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


# ── 동시 구독취소 카운터 정합성(회귀) ─────────────────────

def test_unsubscribe_does_not_decrement_when_row_already_deleted(db_session, monkeypatch):
    """회귀: 다른 요청이 먼저 지운 구독 행을 그대로 들고 있는 세션이 구독취소해도
    subscribe_num을 깎으면 안 된다.

    동시 구독취소 두 건이 같은 구독 행을 보면 실제 삭제는 한 번뿐인데, 수정 전 코드는 캐시된
    stale 행을 보고 양쪽 모두 무조건 -1 UPDATE를 실행해 카운터가 두 번 감소(드리프트)했다.
    수정 후엔 '실제로 삭제한 행 수(rowcount)'가 0이면 감소 UPDATE 자체를 실행하지 않는다
    (subscribe()가 INSERT 성공 시에만 +1 하는 것과 대칭).

    인메모리 SQLite(StaticPool)로는 진짜 동시성을 못 내므로, 세션이 구독 행을 캐시한 뒤 그
    행을 ORM 밖(raw SQL)에서 지워 '다른 요청이 먼저 구독취소를 끝낸' 상태를 결정적으로
    만든다. 카운터 최종값은 ORM autoflush 내부 동작에 따라 흔들리므로, 더 단단한 신호인
    '감소 UPDATE가 실행됐는가'를 직접 감시한다."""
    channel = _seed_channel_with_video(db_session, "owner")
    db_session.add(User(id="viewer", password="x", name="뷰어", email="viewer@example.com"))
    db_session.add(Subscription(user_id="viewer", channel_id=channel.id))
    ch = db_session.get(Channel, channel.id)
    ch.subscribe_num = 2
    db_session.add(ch)
    db_session.commit()

    # 세션이 '구독 중'으로 관측해 구독 행을 세션 캐시(identity-map)에 적재한다. identity-map은
    # 약한 참조라 GC되면 evict되므로, stale 상태를 결정적으로 만들려면 강한 참조를 붙들어 둔다.
    cached_sub = db_session.get(Subscription, ("viewer", channel.id))
    assert cached_sub is not None
    # 다른 요청이 먼저 그 행을 지운 상황을 흉내 낸다(이 세션 캐시엔 cached_sub가 그대로 남는다).
    db_session.execute(
        text("DELETE FROM subscription WHERE user_id=:uid AND channel_id=:cid"),
        {"uid": "viewer", "cid": channel.id},
    )

    # subscribe_num을 깎는 UPDATE가 실행되는지 감시한다. 지운 행이 없으면 실행되면 안 된다.
    decrement_updates = []
    real_execute = db_session.execute

    def spy(statement, *args, **kwargs):
        if isinstance(statement, Update):
            decrement_updates.append(statement)
        return real_execute(statement, *args, **kwargs)

    monkeypatch.setattr(db_session, "execute", spy)
    unsubscribe(db_session, "viewer", channel.id)

    assert cached_sub is not None  # GC 방지로 강한 참조를 unsubscribe 호출 시점까지 유지
    assert decrement_updates == [], "지운 구독 행이 없는데 subscribe_num을 감소시켰다(동시 구독취소 드리프트)"
