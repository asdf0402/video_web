import os

# Must be set before app modules are imported — both database_init.py and
# auth.py raise at module level when these are missing.
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("SECRET_KEY", "test-only-secret-key")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from video_web_src.backend.main import app
from video_web_src.backend.data.database_init import get_session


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
