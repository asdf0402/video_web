"""카테고리 목록(GET /categories) + 홈 피드 카테고리 필터(GET /videos?category=) 테스트."""
from fastapi.testclient import TestClient

from video_web_src.backend.data.category import seed_categories
from video_web_src.backend.recommend_system.core.config import DEFAULT_CATEGORIES

from .test_videos import _seed_video, patch_external  # noqa: F401  (fixture 재사용)


# ── GET /categories ───────────────────────────────────────

def test_categories_lists_seeded(client: TestClient, db_session):
    seed_categories(db_session)
    res = client.get("/categories")
    assert res.status_code == 200
    data = res.json()
    names = [c["name"] for c in data["categories"]]
    assert names == list(DEFAULT_CATEGORIES)
    assert all(isinstance(c["id"], int) for c in data["categories"])


def test_categories_empty_ok(client: TestClient):
    # 시드 전이라도 500 없이 빈 목록을 내려준다.
    res = client.get("/categories")
    assert res.status_code == 200
    assert res.json()["categories"] == []


# ── GET /videos?category= ─────────────────────────────────

def test_videos_filters_by_category(client: TestClient, db_session, patch_external):  # noqa: F811
    _, v_game = _seed_video(db_session, category_name="게임")
    _, v_music = _seed_video(db_session, owner_id="owner2", category_name="음악")

    res = client.get(f"/videos?category={v_game.category_id}")
    assert res.status_code == 200
    ids = [v["id"] for v in res.json()["videos"]]
    assert ids == [v_game.id]
    assert res.json()["total"] == 1

    res = client.get(f"/videos?category={v_music.category_id}")
    assert [v["id"] for v in res.json()["videos"]] == [v_music.id]


def test_videos_category_excludes_unready(client: TestClient, db_session, patch_external):  # noqa: F811
    _, video = _seed_video(db_session, status="processing", category_name="게임")
    res = client.get(f"/videos?category={video.category_id}")
    assert res.status_code == 200
    assert res.json()["videos"] == []


def test_videos_unknown_category_empty(client: TestClient, db_session, patch_external):  # noqa: F811
    _seed_video(db_session, category_name="게임")
    res = client.get("/videos?category=99999")
    assert res.status_code == 200
    assert res.json()["videos"] == []


def test_videos_category_cache_isolated_from_global(client: TestClient, db_session, patch_external):  # noqa: F811
    """전역 피드(page 캐시)와 카테고리 필터 피드가 캐시 키를 공유하지 않는다."""
    _, v_game = _seed_video(db_session, category_name="게임")
    _, v_music = _seed_video(db_session, owner_id="owner2", category_name="음악")

    # 전역 피드를 먼저 요청해 캐시를 채운다(2개 전부).
    res = client.get("/videos")
    assert res.json()["total"] == 2

    # 카테고리 필터가 전역 캐시를 그대로 돌려주지 않는지 확인.
    res = client.get(f"/videos?category={v_game.category_id}")
    assert res.json()["total"] == 1
    assert [v["id"] for v in res.json()["videos"]] == [v_game.id]

    # 반대로 필터 요청 후에도 전역 피드는 그대로다.
    res = client.get("/videos")
    assert res.json()["total"] == 2
