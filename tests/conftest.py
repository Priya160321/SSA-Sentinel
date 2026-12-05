import os

# Tests use an isolated in-memory DB and deterministic signing key regardless
# of a developer's local .env or shell environment.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-only-signing-key-with-at-least-32-characters"
os.environ["CORS_ALLOWED_ORIGINS"] = "http://testserver"
os.environ["SPACETRACK_USERNAME"] = ""
os.environ["SPACETRACK_PASSWORD"] = ""
os.environ["N2YO_API_KEY"] = ""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.db.base import Base, get_db
from app.main import app
from app.models.models import User, UserRole
from app.security.auth import hash_password


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # single shared connection -- otherwise each
                                 # checkout gets its own separate :memory: DB
    )
    TestingSession = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    # Seed the admin directly against the test engine.
    seed_db = TestingSession()
    seed_db.add(User(username="admin", password_hash=hash_password("AdminPass123!"), role=UserRole.ADMIN))
    seed_db.commit()
    seed_db.close()

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


def _login(client, username, password):
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest.fixture()
def admin_token(client):
    return _login(client, "admin", "AdminPass123!")


