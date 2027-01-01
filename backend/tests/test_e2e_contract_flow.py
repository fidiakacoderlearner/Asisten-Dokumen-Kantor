"""End-to-end test (stubs only) for foundation."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from uuid import uuid4

from app.config import settings
from app.db import get_db
from app.errors import ApiError, api_error_handler
from app.main import app
from app.models.base import Base
from app.models.user import User
from app.auth import hash_password, create_access_token

# --- DB setup (TEST_DATABASE_URL only, no fallback) ---
def _db_identity(url: str):
    parsed = make_url(url)
    return ((parsed.host or "").lower(), parsed.port or 5432, parsed.database or "", parsed.username or "")

test_url = settings.require_test_database_url()
if not test_url.strip():
    raise RuntimeError("TEST_DATABASE_URL is empty.")
if settings.DATABASE_URL and _db_identity(test_url) == _db_identity(settings.DATABASE_URL):
    raise RuntimeError("TEST_DATABASE_URL must not point to the same database as DATABASE_URL.")
if make_url(test_url).get_backend_name() != "postgresql":
    raise RuntimeError("TEST_DATABASE_URL must be a PostgreSQL URL.")

engine = create_engine(test_url)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

app.add_exception_handler(ApiError, api_error_handler)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def init_test_db():
    Base.metadata.drop_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        db.add(User(id=uuid4(), username="admin", password_hash=hash_password("secret_admin"), role="admin"))
        db.commit()
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=engine)


client = TestClient(app)


def _auth_headers():
    login_resp = client.post("/api/v1/auth/login", json={"username": "admin", "password": "secret_admin"})
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_chat_stub_flow():
    """
    Test POST /api/v1/chat returns a structure matching specs.
    Uses stubs, no live DB or LLM.
    """
    payload = {
        "message": "Bisa dibayar?",
        "document_ids": ["00000000-0000-0000-0000-000000000001"]
    }
    response = client.post("/api/v1/chat", json=payload, headers=_auth_headers())
    
    assert response.status_code == 200
    data = response.json()
    
    # Check shape
    assert "thread_id" in data
    assert "message_id" in data
    assert "answer" in data
    assert "sources" in data
    assert "drafts" in data
    
    # Check STUB markers
    assert "STUB:" in data["answer"]
    assert len(data["sources"]) > 0
    assert "STUB:" in data["sources"][0]["snippet"]
    
    # Check draft shape (includes department from decision)
    assert len(data["drafts"]) > 0
    draft = data["drafts"][0]
    assert draft["department"] == "finance"
    assert "STUB:" in draft["content"]
    assert draft["status"] == "pending"
    assert draft["requires_confirmation"] is True

def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
