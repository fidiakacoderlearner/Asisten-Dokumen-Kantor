"""Comprehensive tests covering security matrix, authentication errors, and authorization logic."""

from datetime import timedelta
import pytest
from decimal import Decimal
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db import get_db
from app.errors import api_error_handler, ApiError
from app.main import app
from app.models.base import Base
from app.models.user import User
from app.auth import create_access_token, hash_password
from app.permissions import (
    can_ask_policies,
    can_upload_document,
    can_view_documents,
    can_view_letters_and_minutes,
    can_view_invoices_and_contracts,
    can_confirm_regular_draft,
    can_view_logs,
    authorize_confirm_draft,
    parse_idr_total,
    PermissionDenied,
)

# --- Ensure TEST_DATABASE_URL is present and points to a different database ---
# Guard runs before creating the engine or making any schema change
# (including CREATE EXTENSION and drop_all). Never falls back to DATABASE_URL.
def _db_identity(url: str):
    parsed = make_url(url)
    return (
        (parsed.host or "").lower(),
        parsed.port or 5432,
        parsed.database or "",
        parsed.username or "",
    )

test_url = settings.require_test_database_url()
if not test_url.strip():
    raise RuntimeError("TEST_DATABASE_URL is empty. Tests require a separate test database.")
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
    
    # Seed demo users for authentication tests
    db = TestingSessionLocal()
    try:
        for role in ["admin", "finance_manager", "employee"]:
            user = User(
                id=uuid4(),
                username=role,
                password_hash=hash_password(f"secret_{role}"),
                role=role,
            )
            db.add(user)
        db.commit()
    finally:
        db.close()
    
    yield
    Base.metadata.drop_all(bind=engine)

client = TestClient(app)

def get_auth_headers(role: str, expired: bool = False) -> dict[str, str]:
    db = TestingSessionLocal()
    try:
        user = db.query(User).filter(User.role == role).first()
        delta = timedelta(seconds=-10) if expired else timedelta(minutes=30)
        token = create_access_token(user, expires_delta=delta)
        return {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


# --- 1. Permission Matrix Unit Tests (docs/SECURITY.md) ---
@pytest.mark.parametrize(
    "role, expected_ask_policies, expected_upload, expected_view_letters, expected_view_invoices, expected_confirm_regular, expected_view_logs",
    [
        ("admin", True, True, True, True, True, True),
        ("finance_manager", True, False, False, True, False, False),
        ("employee", True, False, False, False, False, False),
    ],
)
def test_security_matrix_logic(
    role,
    expected_ask_policies,
    expected_upload,
    expected_view_letters,
    expected_view_invoices,
    expected_confirm_regular,
    expected_view_logs,
):
    assert can_ask_policies(role) == expected_ask_policies
    assert can_upload_document(role) == expected_upload
    assert can_view_letters_and_minutes(role) == expected_view_letters
    assert can_view_invoices_and_contracts(role) == expected_view_invoices
    assert can_confirm_regular_draft(role) == expected_confirm_regular
    assert can_view_logs(role) == expected_view_logs


# --- 2. Document Category Access per Role ---
@pytest.mark.parametrize(
    "role, category, allowed",
    [
        ("admin", "letter", True),
        ("admin", "invoice", True),
        ("admin", "contract", True),
        ("admin", "policy", True),
        ("admin", "minutes", True),
        ("finance_manager", "letter", False),
        ("finance_manager", "invoice", True),
        ("finance_manager", "contract", True),
        ("finance_manager", "policy", True),
        ("finance_manager", "minutes", False),
        ("employee", "letter", False),
        ("employee", "invoice", False),
        ("employee", "contract", False),
        ("employee", "policy", True),
        ("employee", "minutes", False),
    ],
)
def test_document_category_access(role, category, allowed):
    assert can_view_documents(role, category) == allowed


# --- 3. Payment Rule & Draft Approval Authorization ---
def test_authorize_confirm_draft_rules():
    doc_id = str(uuid4())

    # Regular draft (no document or non-invoice) -> admin allowed, others refused
    authorize_confirm_draft("admin", None, "letter", {})
    authorize_confirm_draft("admin", doc_id, "contract", {})

    with pytest.raises(PermissionDenied):
        authorize_confirm_draft("employee", None, "letter", {})

    # Invoice <= 10M -> admin allowed, finance_manager refused
    fields_small = {"total": "5,000,000", "currency": "IDR"}
    authorize_confirm_draft("admin", doc_id, "invoice", fields_small)

    with pytest.raises(PermissionDenied):
        authorize_confirm_draft("finance_manager", doc_id, "invoice", fields_small)

    # Invoice > 10M -> finance_manager allowed, admin refused
    fields_large = {"total": "15000000", "currency": "IDR"}
    authorize_confirm_draft("finance_manager", doc_id, "invoice", fields_large)

    with pytest.raises(PermissionDenied):
        authorize_confirm_draft("admin", doc_id, "invoice", fields_large)

    # Unreadable total or non-IDR currency -> refused for all
    fields_bad_total = {"total": "unknown", "currency": "IDR"}
    with pytest.raises(PermissionDenied):
        authorize_confirm_draft("admin", doc_id, "invoice", fields_bad_total)

    fields_usd = {"total": "5,000", "currency": "USD"}
    with pytest.raises(PermissionDenied):
        authorize_confirm_draft("admin", doc_id, "invoice", fields_usd)

def test_parse_idr_total():
    # Exact Decimal tests
    assert parse_idr_total("18500000.0") == Decimal("18500000")
    assert parse_idr_total("18500000.00") == Decimal("18500000")
    assert parse_idr_total("10000000.50") == Decimal("10000000.50")
    assert parse_idr_total("1500.5") == Decimal("1500.5")
    assert parse_idr_total("150.000") == Decimal("150000")
    assert parse_idr_total("Rp150.000,00") == Decimal("150000")
    assert parse_idr_total("15,000,000") == Decimal("15000000")
    
    # Threshold tests
    doc_id = str(uuid4())
    # Exactly 10,000,000 -> admin
    authorize_confirm_draft("admin", doc_id, "invoice", {"total": "10000000", "currency": "IDR"})
    with pytest.raises(PermissionDenied):
        authorize_confirm_draft("finance_manager", doc_id, "invoice", {"total": "10000000", "currency": "IDR"})
    
    # 10,000,000.50 -> finance_manager
    authorize_confirm_draft("finance_manager", doc_id, "invoice", {"total": "10000000.50", "currency": "IDR"})
    with pytest.raises(PermissionDenied):
        authorize_confirm_draft("admin", doc_id, "invoice", {"total": "10000000.50", "currency": "IDR"})

    assert parse_idr_total("-1000") is None
    assert parse_idr_total("abc") is None
    assert parse_idr_total("") is None
    assert parse_idr_total(None) is None

def test_login_generic_error():
    # Unknown username
    resp_unknown = client.post("/api/v1/auth/login", json={"username": "ghost", "password": "any"})
    assert resp_unknown.status_code == 401
    assert resp_unknown.json()["error"] == "Username atau password salah."
    
    # Wrong password
    resp_wrong = client.post("/api/v1/auth/login", json={"username": "admin", "password": "wrong"})
    assert resp_wrong.status_code == 401
    assert resp_wrong.json()["error"] == "Username atau password salah."

def test_chat_unauthorized():
    resp = client.post("/api/v1/chat", json={"message": "hi"})
    assert resp.status_code == 401
    assert resp.json()["error_code"] == "UNAUTHORIZED"



# --- 4. API Endpoints Authentication & RBAC (401 / 403 / 200) ---
def test_login_success():
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "secret_admin"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["role"] == "admin"


def test_login_wrong_password():
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "wrong_password"},
    )
    assert response.status_code == 401
    data = response.json()
    assert data["error_code"] == "UNAUTHORIZED"


def test_logs_access_control():
    # Admin gets 200
    headers_admin = get_auth_headers("admin")
    resp_admin = client.get("/api/v1/logs", headers=headers_admin)
    assert resp_admin.status_code == 200

    # Finance manager gets 403 Forbidden
    headers_finance = get_auth_headers("finance_manager")
    resp_finance = client.get("/api/v1/logs", headers=headers_finance)
    assert resp_finance.status_code == 403
    assert resp_finance.json()["error_code"] == "FORBIDDEN"

    # Employee gets 403 Forbidden
    headers_emp = get_auth_headers("employee")
    resp_emp = client.get("/api/v1/logs", headers=headers_emp)
    assert resp_emp.status_code == 403
    assert resp_emp.json()["error_code"] == "FORBIDDEN"

    # No token gets 401 Unauthorized
    resp_no_token = client.get("/api/v1/logs")
    assert resp_no_token.status_code == 401
    assert resp_no_token.json()["error_code"] == "UNAUTHORIZED"

    # Expired token gets 401 Unauthorized
    headers_expired = get_auth_headers("admin", expired=True)
    resp_expired = client.get("/api/v1/logs", headers=headers_expired)
    assert resp_expired.status_code == 401
    assert resp_expired.json()["error_code"] == "UNAUTHORIZED"
