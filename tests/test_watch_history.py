"""data/watch_history.py 단위 테스트 — 실제 Mongo 없이 가짜 컬렉션으로 검증.

이 모듈의 함수는 async지만 프로젝트에 pytest-asyncio가 없으므로 asyncio.run으로 구동하고,
watch_history.get_database를 가짜 DB로 monkeypatch한다. 시청기록 문서 형태/기본값이
WatchHistoryDocument를 거쳐 만들어지는지(쓰기), 읽은 문서가 모델로 정규화되는지(읽기) 본다.
"""
import asyncio
from datetime import datetime, timezone

import pytest

from video_web_src.backend.data import watch_history


class _FakeCursor:
    """find().sort().limit() 체이닝 후 to_list로 고정 문서를 돌려주는 stub."""

    def __init__(self, docs):
        self._docs = docs

    def sort(self, *a, **k):
        return self

    def limit(self, *a, **k):
        return self

    async def to_list(self, length=None):
        return self._docs


class _FakeCollection:
    def __init__(self, find_one_doc=None, find_docs=None):
        self._find_one_doc = find_one_doc
        self._find_docs = find_docs or []
        self.update_calls = []

    async def update_one(self, flt, update, upsert=False):
        self.update_calls.append((flt, update, upsert))

    async def find_one(self, flt):
        return self._find_one_doc

    def find(self, flt):
        return _FakeCursor(self._find_docs)


class _FakeDB:
    def __init__(self, collection):
        self.watch_history = collection


@pytest.fixture
def patch_db(monkeypatch):
    """watch_history.get_database를 가짜 컬렉션을 가진 가짜 DB로 바꾼다. 컬렉션을 반환."""
    def _install(collection):
        monkeypatch.setattr(watch_history, "get_database", lambda: _FakeDB(collection))
        return collection
    return _install


# ── 쓰기(upsert) ──────────────────────────────────────────

def test_upsert_without_position_sets_only_watched_at(patch_db):
    coll = patch_db(_FakeCollection())
    asyncio.run(watch_history.upsert_watch_history("u1", "v1"))

    flt, update, upsert = coll.update_calls[0]
    assert flt == {"user_id": "u1", "video_id": "v1"}
    assert upsert is True
    # 위치/메타 미지정: watched_at만 갱신.
    assert set(update["$set"]) == {"watched_at"}
    # 최초 삽입 기본값: created_at + position_sec=0 + 추천 메타(미지정 시 기본값). 필터 키 제외.
    assert set(update["$setOnInsert"]) == {
        "created_at", "position_sec", "channel_id", "category_id", "duration_sec"
    }
    assert update["$setOnInsert"]["position_sec"] == 0
    assert "user_id" not in update["$setOnInsert"]
    assert "video_id" not in update["$setOnInsert"]


def test_upsert_with_position_sets_position_and_not_in_oninsert(patch_db):
    coll = patch_db(_FakeCollection())
    asyncio.run(watch_history.upsert_watch_history("u1", "v1", position_sec=120))

    _, update, _ = coll.update_calls[0]
    assert set(update["$set"]) == {"watched_at", "position_sec"}
    assert update["$set"]["position_sec"] == 120
    # position이 $set에 갔으므로 $setOnInsert엔 created_at + 추천 메타 기본값이 남는다.
    assert set(update["$setOnInsert"]) == {"created_at", "channel_id", "category_id", "duration_sec"}


# ── 읽기 ──────────────────────────────────────────────────

def test_get_position_returns_value(patch_db):
    now = datetime.now(timezone.utc)
    coll = patch_db(_FakeCollection(find_one_doc={
        "_id": "abc", "user_id": "u1", "video_id": "v1",
        "watched_at": now, "created_at": now, "position_sec": 77,
    }))
    assert asyncio.run(watch_history.get_position("u1", "v1")) == 77


def test_get_position_missing_returns_zero(patch_db):
    coll = patch_db(_FakeCollection(find_one_doc=None))
    assert asyncio.run(watch_history.get_position("u1", "v1")) == 0


def test_get_position_malformed_doc_returns_zero(patch_db):
    # 필수 필드(watched_at/created_at)가 빠진 손상 문서 — 500 대신 0(이어보기 없음)으로 처리.
    coll = patch_db(_FakeCollection(find_one_doc={
        "_id": "abc", "user_id": "u1", "video_id": "v1", "position_sec": 77,
    }))
    assert asyncio.run(watch_history.get_position("u1", "v1")) == 0


def test_get_recent_history_validates_and_drops_id(patch_db):
    now = datetime.now(timezone.utc)
    coll = patch_db(_FakeCollection(find_docs=[
        {"_id": "id1", "user_id": "u1", "video_id": "v1",
         "watched_at": now, "created_at": now, "position_sec": 30},
        {"_id": "id2", "user_id": "u1", "video_id": "v2",
         "watched_at": now, "created_at": now, "position_sec": 0},
    ]))
    items = asyncio.run(watch_history.get_recent_history("u1"))

    assert [it["video_id"] for it in items] == ["v1", "v2"]
    # 모델 검증을 거쳐 _id는 빠지고 스키마 필드만 남는다.
    assert all("_id" not in it for it in items)
    assert set(items[0]) == {
        "user_id", "video_id", "watched_at", "created_at", "position_sec",
        "channel_id", "category_id", "duration_sec",
    }
    assert items[0]["position_sec"] == 30


def test_get_recent_history_skips_malformed_docs(patch_db):
    now = datetime.now(timezone.utc)
    coll = patch_db(_FakeCollection(find_docs=[
        {"_id": "id1", "user_id": "u1", "video_id": "v1",
         "watched_at": now, "created_at": now, "position_sec": 30},
        # 필수 필드가 빠진 손상 문서 — 이 문서만 건너뛰고 나머지는 정상 반환돼야 한다.
        {"_id": "id2", "user_id": "u1", "video_id": "v2"},
    ]))
    items = asyncio.run(watch_history.get_recent_history("u1"))
    assert [it["video_id"] for it in items] == ["v1"]
