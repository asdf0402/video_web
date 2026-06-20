import os
from contextlib import asynccontextmanager

# Must be set before app modules are imported — database_init(postgresql/mongodb/
# minio)/auth all raise at module level when their env vars are missing.
# setdefault keeps a real environment/.env winning if present, while letting the
# suite run hermetically without one. All clients/engines build lazily, so these
# dummy values never open a connection.
os.environ.setdefault("POSTGRESQL_URL", "sqlite://")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("MINIO_ENDPOINT", "localhost:9000")
os.environ.setdefault("MINIO_ACCESS_KEY", "test")
os.environ.setdefault("MINIO_SECRET_KEY", "test")
os.environ.setdefault("SECRET_KEY", "test-only-secret-key")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from video_web_src.backend.main import app
from video_web_src.backend.data.database_init import get_session
from video_web_src.backend.limiter import limiter

# slowapi 한도는 IP(여기선 testclient 하나)당 누적되어 테스트 간에 새어 나간다.
# 테스트에서는 비활성화해 회원가입/로그인 반복이 한도에 걸리지 않게 한다.
limiter.enabled = False

# 로그인 필요한 테스트에서 공통으로 쓰는 기본 계정. username == User.id 임에 유의.
DEFAULT_USER = {
    "username": "testuser",
    "name": "테스트유저",
    "email": "test@example.com",
    "password": "password123",
}


@asynccontextmanager
async def _noop_lifespan(app):
    # Skip the app's real Postgres/Mongo/MinIO startup work; tests use their own
    # in-memory SQLite DB and never touch Mongo/MinIO.
    yield


app.router.lifespan_context = _noop_lifespan


@pytest.fixture(autouse=True)
def _clear_feed_cache():
    # /videos 응답은 프로세스 전역에 캐싱된다(글로벌 최신순=page 키, 개인화=user_id 키).
    # 격리하지 않으면 한 테스트의 캐시가 다음 테스트로 새어 들어가므로(같은 page=1 또는
    # 같은 기본 사용자), 매 테스트 전에 둘 다 비운다.
    from video_web_src.backend.services.video import _feed_cache, _personalized_cache
    _feed_cache.clear()
    _personalized_cache.clear()
    yield


@pytest.fixture(name="engine")
def engine_fixture():
    # StaticPool makes every Session.connect() reuse the same in-memory
    # connection, so tables created by create_all() are visible to requests.
    # 같은 엔진을 client·db_session이 공유하므로, 테스트가 직접 넣은 행을 라우트가 본다.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


@pytest.fixture(name="client")
def client_fixture(engine):
    def override_get_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture(name="db_session")
def db_session_fixture(engine):
    # 테스트가 Channel/Video/Category/VideoVariant 행을 직접 삽입할 때 쓰는 세션.
    # client와 동일 엔진이라 같은 in-memory DB를 본다.
    with Session(engine) as session:
        yield session


@pytest.fixture(name="auth_client")
def auth_client_fixture(client):
    # 기본 사용자를 만들고 로그인해 access_token 쿠키가 세팅된 client를 돌려준다.
    # 반환: (client, username) — username은 곧 User.id / 채널 owner_id.
    client.post("/sign-in", json=DEFAULT_USER)
    client.post("/login", json={
        "username": DEFAULT_USER["username"],
        "password": DEFAULT_USER["password"],
    })
    return client, DEFAULT_USER["username"]
