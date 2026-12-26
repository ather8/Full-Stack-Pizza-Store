"""Shared fixtures.

The app reads its configuration (database URLs, JWT secret, FreeModel key) at
import time, so the environment is set up BEFORE anything from the app is
imported. Tests run against a throwaway SQLite file, never the real database,
and never call the real FreeModel API.
"""
import os
import tempfile

_tmp_dir = tempfile.mkdtemp(prefix="pizzastore-tests-")
_db_url = f"sqlite:///{_tmp_dir}/test.db"

os.environ["DATABASE_URL"] = _db_url
os.environ["LLM_DATABASE_URL"] = _db_url
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["FREEMODEL_API_KEY"] = "test-key"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import model  # noqa: E402
from auth import hash_password  # noqa: E402
from database import Base, SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402
from schema import Roles  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_database():
    """Every test starts with empty tables."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    # Not used as a context manager on purpose: that would run the app's
    # lifespan and start the weekly-retrain scheduler during tests.
    return TestClient(app)


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def make_user(db):
    """Insert a user straight into the DB (bypasses the bootstrap rule)."""

    def _make(role: Roles, email: str | None = None, password: str = "pw12345"):
        email = email or f"{role.value.lower()}@test.com"
        user = model.User(
            name=role.value,
            email=email,
            hashed_password=hash_password(password),
            role=role,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    return _make


@pytest.fixture
def auth_headers(client, make_user):
    """Create a user with the given role, log in, return Bearer headers."""

    def _headers(role: Roles):
        email = f"{role.value.lower()}@test.com"
        make_user(role, email=email, password="pw12345")
        resp = client.post("/login", data={"username": email, "password": "pw12345"})
        assert resp.status_code == 200, resp.text
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    return _headers


@pytest.fixture
def make_product(db):
    def _make(name="Margherita", size="Medium", price=10.0, quantity=20):
        product = model.Product(
            name=name, size=size, price=price, quantity=quantity, category="Classic"
        )
        db.add(product)
        db.commit()
        db.refresh(product)
        return product

    return _make
