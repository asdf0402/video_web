import os
from contextlib import asynccontextmanager

# Must be set before app modules are imported — postgresql_init/mongodb_init/
# minio_init/auth all raise at module level when their env vars are missing.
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
from video_web_src.backend.data.postgresql_init import get_session


@asynccontextmanager
async def _noop_lifespan(app):
    # Skip the app's real Postgres/Mongo/MinIO startup work; tests use their own
    # in-memory SQLite DB and never touch Mongo/MinIO.
    yield


app.router.lifespan_context = _noop_lifespan


@pytest.fixture(name="client")
def client_fixture():
    # StaticPool makes every Session.connect() reuse the same in-memory
    # connection, so tables created by create_all() are visible to requests.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def override_get_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
