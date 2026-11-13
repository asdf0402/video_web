"""추천 카테고리 가중치 — softmax 헬퍼, 인덱스 매핑, 데이터/서비스, API, 개인화 피드.

torch/추천 모델 산출물이 없으므로 기본적으로 서빙은 _NullRecommender로 폴백한다(피드=최신순).
개인화 경로는 get_recommender를 스텁으로 monkeypatch해 검증한다.
"""
import asyncio

from sqlmodel import Session, select

from video_web_src.backend.data import category as category_data
from video_web_src.backend.data import recommend as recommend_data
from video_web_src.backend.data.tables.category import Category
from video_web_src.backend.data.tables.channel import Channel
from video_web_src.backend.data.tables.user import User
from video_web_src.backend.data.tables.video import Video
from video_web_src.backend.recommend_system.core import config
from video_web_src.backend.services import recommend as recommend_service
from video_web_src.backend.services import video as video_service

N = config.ACTIVE_CATEGORY_COUNT


# ── softmax 곱셈자 ────────────────────────────────────────
def test_softmax_uniform_is_neutral():
    mults = recommend_service.softmax_category_multipliers([config.WEIGHT_DEFAULT] * N)
    assert abs(sum(mults) - 1.0) < 1e-9
    for m in mults:
        assert abs(m - 1.0 / N) < 1e-9


def test_softmax_monotonic_and_temperature():
    weights = [0] * N
    weights[0] = 10
    weights[1] = 5
    mults = recommend_service.softmax_category_multipliers(weights, T=3.0)
    assert abs(sum(mults) - 1.0) < 1e-9
    assert mults[0] > mults[1] > mults[2]            # 가중치 높을수록 큰 곱셈자
    # 낮은 온도는 더 뾰족하다(상위 점유율 ↑).
    sharp = recommend_service.softmax_category_multipliers(weights, T=1.0)
    assert sharp[0] > mults[0]


# ── 카테고리 인덱스 매핑 ──────────────────────────────────
def test_category_index_by_id(db_session: Session):
    category_data.seed_categories(db_session)
    foreign = Category(name="외계카테고리")     # DEFAULT_CATEGORIES에 없는 이름
    db_session.add(foreign)
    db_session.commit()
    db_session.refresh(foreign)

    mapping = category_data.category_index_by_id(db_session)
    unclassified_id = db_session.exec(
        select(Category).where(Category.name == "미분류")
    ).first().id
    assert mapping[unclassified_id] == config.DEFAULT_CATEGORIES.index("미분류")
    assert mapping[unclassified_id] == N - 1
    assert mapping[foreign.id] == N - 1            # 미지 카테고리 → 미분류 인덱스


# ── softmax 온도(T) 파싱 ─────────────────────────────────
# T=0이 softmax의 w/T에서 ZeroDivisionError → 개인화 피드 전체 500이 되는 회귀 방지.

def test_load_temperature_valid(monkeypatch):
    monkeypatch.setenv("RECOMMEND_TEMPERATURE", "2.5")
    assert recommend_service._load_temperature() == 2.5


def test_load_temperature_unset_uses_default(monkeypatch):
    monkeypatch.delenv("RECOMMEND_TEMPERATURE", raising=False)
    assert recommend_service._load_temperature() == config.DEFAULT_RERANK_TEMPERATURE


def test_load_temperature_invalid_falls_back(monkeypatch):
    for bad in ("0", "-1", "abc", "nan", "inf"):
        monkeypatch.setenv("RECOMMEND_TEMPERATURE", bad)
        assert recommend_service._load_temperature() == config.DEFAULT_RERANK_TEMPERATURE


def test_get_recommender_returns_same_singleton():
    # 이중 검사 잠금 싱글턴 — 연속 호출이 같은 객체를 돌려줘야 한다.
    from video_web_src.backend.recommend_system.inference import serving

    assert serving.get_recommender() is serving.get_recommender()


# ── 데이터/서비스 레이어 ──────────────────────────────────
def test_get_or_create_profile_defaults_uniform(db_session: Session):
    db_session.add(User(id="u1", password="x", name="u", email="u1@e.com"))
    db_session.commit()
    profile = recommend_data.get_or_create_active_profile(db_session, "u1")
    assert profile.weights == [config.WEIGHT_DEFAULT] * N
    # 두 번째 호출은 같은 프로필을 재사용한다.
    again = recommend_data.get_or_create_active_profile(db_session, "u1")
    assert again.id == profile.id


def test_set_weights_persists_through_json_column(db_session: Session):
    db_session.add(User(id="u2", password="x", name="u", email="u2@e.com"))
    db_session.commit()
    new = list(range(N))                            # 0..14
    recommend_data.set_weights(db_session, "u2", new)
    # 새 세션 효과를 흉내내 expire 후 다시 읽어 JSON 라운드트립 확인.
    db_session.expire_all()
    assert recommend_data.get_active_profile(db_session, "u2").weights == new


# ── API ───────────────────────────────────────────────────
def test_get_weights_anonymous_returns_uniform(client):
    data = client.get("/me/category-weights").json()
    assert data["weights"] == [config.WEIGHT_DEFAULT] * N
    assert len(data["categories"]) == N
    assert data["categories"][0]["category_name"] == config.DEFAULT_CATEGORIES[0]
    assert data["temperature"] == recommend_service.RECOMMEND_TEMPERATURE


def test_put_weights_requires_login(client):
    assert client.put("/me/category-weights", json={"weights": [5] * N}).status_code == 401


def test_put_weights_validation(auth_client):
    client, _ = auth_client
    assert client.put("/me/category-weights", json={"weights": [5] * (N - 1)}).status_code == 422
    bad = [5] * N
    bad[0] = 11
    assert client.put("/me/category-weights", json={"weights": bad}).status_code == 422
    neg = [5] * N
    neg[0] = -1
    assert client.put("/me/category-weights", json={"weights": neg}).status_code == 422


def test_put_then_get_weights_roundtrip(auth_client):
    client, _ = auth_client
    new = [10] + [0] * (N - 1)
    assert client.put("/me/category-weights", json={"weights": new}).status_code == 200
    assert client.get("/me/category-weights").json()["weights"] == new


# ── 개인화 피드 ────────────────────────────────────────────
def _seed_video(db: Session, *, owner_id, category: Category, view_count=0):
    if db.get(User, owner_id) is None:
        db.add(User(id=owner_id, password="x", name="소유자", email=f"{owner_id}@e.com"))
        db.commit()
    channel = Channel(owner_id=owner_id)
    db.add(channel)
    db.commit()
    db.refresh(channel)
    video = Video(channel_id=channel.id, category_id=category.id, title="v",
                  minio_key="k", status="ready", visibility="public", view_count=view_count)
    db.add(video)
    db.commit()
    db.refresh(video)
    return video


def test_personalized_feed_applies_category_multiplier(auth_client, db_session, monkeypatch):
    client, username = auth_client
    category_data.seed_categories(db_session)
    cats = {c.name: c for c in db_session.exec(select(Category)).all()}
    music = cats["음악"]      # index 1
    game = cats["게임"]       # index 2
    music_idx = config.DEFAULT_CATEGORIES.index("음악")
    game_idx = config.DEFAULT_CATEGORIES.index("게임")

    v_music = _seed_video(db_session, owner_id="o1", category=music)
    v_game = _seed_video(db_session, owner_id="o2", category=game)

    # 가중치: 게임을 강하게 부스트(10), 음악 0. → 게임 카테고리 곱셈자가 훨씬 크다.
    weights = [0] * N
    weights[game_idx] = 10
    assert client.put("/me/category-weights", json={"weights": weights}).status_code == 200

    # 스텁 추천기: 음악에 더 높은 raw 점수(2.0), 게임 1.0 — 곱셈자가 순서를 뒤집는지 본다.
    class _Stub:
        def available(self):
            return True

        def rank(self, seed, watch_history, user_base, weights, candidates):
            out = []
            for c in candidates:
                base = 2.0 if c["category_index"] == music_idx else 1.0
                out.append((c["video_id"], base))
            return out

    monkeypatch.setattr(video_service, "get_recommender", lambda: _Stub())
    # presign 부수효과 차단.
    from video_web_src.backend.services import video as vs
    monkeypatch.setattr(vs.objects, "get_presigned_url", lambda key, **k: f"signed://{key}")
    # 개인화 경로는 시청기록(Mongo)을 읽으므로 빈 기록으로 스텁(실제 Mongo 불필요).
    from video_web_src.backend.data import watch_history as wh_data

    async def _empty_history(*a, **k):
        return []
    monkeypatch.setattr(wh_data, "get_recent_history", _empty_history)

    data = client.get("/videos").json()
    ids = [v["id"] for v in data["videos"]]
    # raw 점수는 음악이 높지만(2.0 vs 1.0), 게임 가중치(10)의 softmax 곱셈자가 더 커서 게임이 1위.
    assert ids[0] == v_game.id
    assert set(ids) == {v_game.id, v_music.id}


def test_personalized_feed_warmed_on_watch_and_weight_change(auth_client, db_session, engine, monkeypatch):
    # 개인화 피드는 정렬 결과가 유저별로 캐시된다. 페이지를 내려도(스크롤/페이지네이션) 추천
    # 모델을 다시 돌리지 않는다. 추천 입력이 바뀌면(영상 시청·가중치 변경) 캐시를 비우는 게
    # 아니라 즉시 재계산해 새로 채우므로(warm), 그 직후 /videos는 재계산 없이 캐시 hit이다.
    client, username = auth_client
    category_data.seed_categories(db_session)
    cat = db_session.exec(select(Category)).first()
    _seed_video(db_session, owner_id="o1", category=cat)
    _seed_video(db_session, owner_id="o2", category=cat)

    calls = {"rank": 0}

    class _CountingStub:
        def available(self):
            return True

        def rank(self, seed, watch_history, user_base, weights, candidates):
            calls["rank"] += 1
            return [(c["video_id"], 1.0) for c in candidates]

    monkeypatch.setattr(video_service, "get_recommender", lambda: _CountingStub())
    monkeypatch.setattr(video_service.objects, "get_presigned_url", lambda key, **k: f"signed://{key}")
    # 요청 밖 워밍은 자체 세션을 여는데, 테스트에서는 client와 같은 in-memory 엔진을 쓰게 한다.
    monkeypatch.setattr(video_service, "_open_session", lambda: Session(engine))
    from video_web_src.backend.data import watch_history as wh_data

    async def _empty_history(*a, **k):
        return []
    monkeypatch.setattr(wh_data, "get_recent_history", _empty_history)

    # 첫 요청: 캐시 miss(콜드) → 그 자리에서 1회 계산.
    assert client.get("/videos").status_code == 200
    assert calls["rank"] == 1
    # 같은 페이지 재요청·다음 페이지(스크롤): 캐시 hit → 추가 계산 없음.
    client.get("/videos")
    client.get("/videos?page=2")
    assert calls["rank"] == 1
    # 영상 시청 → 재계산해 캐시를 새로 채움(warm). 이어지는 /videos는 hit.
    asyncio.run(video_service.refresh_personalized_feed(username))
    assert calls["rank"] == 2
    client.get("/videos")
    assert calls["rank"] == 2
    # 카테고리 가중치 변경도 동기로 재계산해 캐시를 채움(warm). 이어지는 /videos는 hit.
    assert client.put("/me/category-weights", json={"weights": [5] * N}).status_code == 200
    assert calls["rank"] == 3
    client.get("/videos")
    assert calls["rank"] == 3


def test_personalized_feed_seed_shuffle(auth_client, db_session, monkeypatch):
    # seed로 점수 비례 샘플링: 같은 seed면 순서 일관(무한스크롤), 다른 seed면 순서가 바뀐다.
    # 모델은 한 번만 돌고(캐시), 셔플만 매 요청 수행한다.
    client, username = auth_client
    category_data.seed_categories(db_session)
    cat = db_session.exec(select(Category)).first()
    vids = {_seed_video(db_session, owner_id=f"o{i}", category=cat).id for i in range(8)}

    calls = {"rank": 0}

    class _Stub:
        def available(self):
            return True

        def rank(self, seed, watch_history, user_base, weights, candidates):
            calls["rank"] += 1
            return [(c["video_id"], float(i + 1)) for i, c in enumerate(candidates)]

    monkeypatch.setattr(video_service, "get_recommender", lambda: _Stub())
    from video_web_src.backend.services import video as vs
    monkeypatch.setattr(vs.objects, "get_presigned_url", lambda key, **k: f"signed://{key}")
    from video_web_src.backend.data import watch_history as wh_data

    async def _empty_history(*a, **k):
        return []
    monkeypatch.setattr(wh_data, "get_recent_history", _empty_history)

    def ids_for(seed):
        return [v["id"] for v in client.get(f"/videos?seed={seed}").json()["videos"]]

    # 같은 seed → 같은 순서(무한스크롤 일관성).
    assert ids_for("alpha") == ids_for("alpha")
    # 모든 영상이 빠짐없이 포함(중복/누락 없음).
    assert set(ids_for("alpha")) == vids
    # 여러 seed 중 최소 둘은 순서가 다르다(셔플 동작).
    orders = {tuple(ids_for(s)) for s in ["a", "b", "c", "d", "e"]}
    assert len(orders) > 1
    # 점수 계산(rank)은 캐시되어 한 번만 — 셔플은 모델 재호출 없이 이뤄진다.
    assert calls["rank"] == 1


def test_feed_falls_back_to_recency_without_model(auth_client, db_session, monkeypatch):
    # 모델 산출물이 없으면(_NullRecommender) 로그인 유저도 최신순 피드를 받는다.
    client, username = auth_client
    category_data.seed_categories(db_session)
    cat = db_session.exec(select(Category)).first()
    from video_web_src.backend.services import video as vs
    monkeypatch.setattr(vs.objects, "get_presigned_url", lambda key, **k: f"signed://{key}")
    v = _seed_video(db_session, owner_id="o3", category=cat)
    data = client.get("/videos").json()
    assert any(item["id"] == v.id for item in data["videos"])
