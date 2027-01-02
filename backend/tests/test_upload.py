"""Tests for POST /api/v1/upload and GET /api/v1/documents/{document_id}."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app import routers
from app.auth import create_access_token, hash_password
from app.config import settings
from app.db import get_db
from app.errors import ApiError, api_error_handler
from app.main import app
from app.models.base import Base
from app.models.document import Document
from app.models.user import User

# Use TEST_DATABASE_URL only; never fall back to DATABASE_URL.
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

client = TestClient(app)


@pytest.fixture(autouse=True)
def init_test_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # Redirect uploads to a temporary folder so the real upload folder stays clean.
    monkeypatch.setattr(routers.documents, "UPLOAD_DIR", tmp_path / "uploads")
    # TestClient runs BackgroundTasks; stub pipeline and inject test session factory
    # so no test ever touches DATABASE_URL or real Gemini.
    monkeypatch.setattr(routers.documents, "PIPELINE_SESSION_FACTORY", TestingSessionLocal)
    monkeypatch.setattr(routers.documents, "PROCESS_DOCUMENT_PIPELINE", lambda *args, **kwargs: None)

    Base.metadata.drop_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    try:
        for role in ("admin", "finance_manager", "employee"):
            db.add(
                User(
                    id=uuid4(),
                    username=role,
                    password_hash=hash_password(f"secret_{role}"),
                    role=role,
                )
            )
        db.commit()
    finally:
        db.close()

    yield
    Base.metadata.drop_all(bind=engine)


def auth_headers(role: str, expired: bool = False) -> dict[str, str]:
    db = TestingSessionLocal()
    try:
        user = db.query(User).filter(User.role == role).first()
        delta = timedelta(seconds=-10) if expired else timedelta(minutes=30)
        token = create_access_token(user, expires_delta=delta)
        return {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


def _pdf_bytes() -> bytes:
    return b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def _png_bytes() -> bytes:
    return b"\x89PNG\r\n\x1a\n" + b"fake-png-content"


def _upload(
    headers: dict[str, str],
    content: bytes = _pdf_bytes(),
    filename: str = "sample.pdf",
    category: str = "policy",
    language: str = "id",
):
    return client.post(
        "/api/v1/upload",
        headers=headers,
        files={"file": (filename, content, "application/octet-stream")},
        data={"category": category, "language": language},
    )


def _insert_document(monkeypatch: pytest.MonkeyPatch, category: str) -> tuple[str, Path]:
    upload_dir = routers.documents.UPLOAD_DIR
    upload_dir.mkdir(parents=True, exist_ok=True)
    doc_id = uuid4()
    path = upload_dir / f"{doc_id}.pdf"
    path.write_bytes(_pdf_bytes())
    db = TestingSessionLocal()
    try:
        db.add(
            Document(
                id=doc_id,
                filename="kebijakan.pdf",
                file_type="pdf",
                category=category,
                language="id",
                status="queued",
                file_path=str(path),
                doc_metadata={"secret": "do-not-expose"},
            )
        )
        db.commit()
    finally:
        db.close()
    return str(doc_id), path


# --- Auth / RBAC on POST /api/v1/upload ---

def test_upload_requires_auth():
    resp = _upload({})
    assert resp.status_code == 401
    assert resp.json()["error_code"] == "UNAUTHORIZED"


def test_upload_rejects_expired_token():
    resp = _upload(auth_headers("admin", expired=True))
    assert resp.status_code == 401
    assert resp.json()["error_code"] == "UNAUTHORIZED"


@pytest.mark.parametrize("role", ["finance_manager", "employee"])
def test_upload_forbidden_for_non_admin(role: str):
    resp = _upload(auth_headers(role))
    assert resp.status_code == 403
    assert resp.json()["error_code"] == "FORBIDDEN"


# --- Validation on POST /api/v1/upload ---

@pytest.mark.parametrize(
    "content, filename",
    [
        (b"not a document", "answer_key.json"),
        (b"# Kasus Uji", "TEST_CASES.md"),
        (b"PK\x03\x04fake zip content", "archive.zip"),
        (b"\xff\xd8\x00not-a-valid-jpeg", "bad.jpg"),
        (b"%PDF", "short.pdf"),
    ],
)
def test_upload_rejects_invalid_or_disallowed_files(content: bytes, filename: str):
    resp = _upload(auth_headers("admin"), content=content, filename=filename)
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "VALIDATION_ERROR"


def test_upload_rejects_empty_file():
    resp = _upload(auth_headers("admin"), content=b"", filename="empty.pdf")
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "VALIDATION_ERROR"


def test_upload_rejects_missing_file():
    resp = client.post(
        "/api/v1/upload",
        headers=auth_headers("admin"),
        data={"category": "policy", "language": "id"},
    )
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "VALIDATION_ERROR"


def test_upload_rejects_oversized_file():
    oversized = b"%PDF-1.4\n" + (b"A" * (10 * 1024 * 1024))
    resp = _upload(auth_headers("admin"), content=oversized, filename="big.pdf")
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("category", ["unknown", "letters", "more"])
def test_upload_rejects_invalid_category(category: str):
    resp = _upload(auth_headers("admin"), category=category)
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "VALIDATION_ERROR"


def test_upload_rejects_missing_category():
    resp = client.post(
        "/api/v1/upload",
        headers=auth_headers("admin"),
        files={"file": ("sample.pdf", _pdf_bytes(), "application/pdf")},
        data={"language": "id"},
    )
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("language", ["unknown", "fr", "english"])
def test_upload_rejects_invalid_language(language: str):
    resp = _upload(auth_headers("admin"), language=language)
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "VALIDATION_ERROR"


def test_upload_rejects_missing_language():
    resp = client.post(
        "/api/v1/upload",
        headers=auth_headers("admin"),
        files={"file": ("sample.pdf", _pdf_bytes(), "application/pdf")},
        data={"category": "policy"},
    )
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "VALIDATION_ERROR"


# --- Successful uploads ---

def test_upload_pdf_returns_queued_and_stays_queued(tmp_path: Path):
    headers = auth_headers("admin")
    resp = _upload(headers, filename="../../secret.pdf")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {"document_id", "status"}
    assert body["status"] == "queued"

    db = TestingSessionLocal()
    try:
        doc = db.scalar(select(Document))
        assert doc is not None
        assert str(doc.id) == body["document_id"]
        assert doc.status == "queued"
        assert doc.file_type == "pdf"
        assert doc.category == "policy"
        assert doc.language == "id"
        assert doc.filename == "secret.pdf"
        assert Path(doc.file_path).parent == tmp_path / "uploads"
        assert Path(doc.file_path).name.startswith(str(doc.id))
        assert Path(doc.file_path).read_bytes() == _pdf_bytes()
    finally:
        db.close()

    get_resp = client.get(f"/api/v1/documents/{body['document_id']}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json() == {
        "document_id": body["document_id"],
        "filename": "secret.pdf",
        "file_type": "pdf",
        "category": "policy",
        "language": "id",
        "status": "queued",
        "extracted_fields": [],
    }


@pytest.mark.parametrize(
    "content, filename, expected_type",
    [
        (b"\xff\xd8\xff\xe0jpg-bytes", "scan.jpg", "photo"),
        (b"\x89PNG\r\n\x1a\npng-bytes", "photo.png", "photo"),
    ],
)
def test_upload_images_stored_as_photo(content: bytes, filename: str, expected_type: str):
    resp = _upload(auth_headers("admin"), content=content, filename=filename)
    assert resp.status_code == 200
    assert resp.json()["status"] == "queued"

    db = TestingSessionLocal()
    try:
        doc = db.scalar(select(Document))
        assert doc.file_type == expected_type
        assert doc.status == "queued"
    finally:
        db.close()


def test_upload_deletes_saved_file_when_db_insert_fails(monkeypatch: pytest.MonkeyPatch):
    from sqlalchemy.exc import IntegrityError

    def failing_commit(self):
        raise IntegrityError("INSERT", {}, Exception("simulated db failure"))

    monkeypatch.setattr(TestingSessionLocal.class_, "commit", failing_commit)
    original_dir = routers.documents.UPLOAD_DIR
    resp = _upload(auth_headers("admin"))
    assert resp.status_code == 500
    assert resp.json()["error_code"] == "INTERNAL_ERROR"
    assert list(original_dir.iterdir()) == []


# --- GET /api/v1/documents/{document_id} ---

def test_get_document_requires_auth(monkeypatch: pytest.MonkeyPatch):
    doc_id, _ = _insert_document(monkeypatch, "policy")
    resp = client.get(f"/api/v1/documents/{doc_id}")
    assert resp.status_code == 401
    assert resp.json()["error_code"] == "UNAUTHORIZED"


def test_get_document_unknown_returns_404():
    resp = client.get(f"/api/v1/documents/{uuid4()}", headers=auth_headers("admin"))
    assert resp.status_code == 404
    assert resp.json()["error_code"] == "NOT_FOUND"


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
def test_get_document_role_category_access(
    monkeypatch: pytest.MonkeyPatch, role: str, category: str, allowed: bool
):
    doc_id, _ = _insert_document(monkeypatch, category)
    resp = client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers(role))
    if allowed:
        assert resp.status_code == 200
        assert resp.json()["document_id"] == doc_id
    else:
        assert resp.status_code == 403
        assert resp.json()["error_code"] == "FORBIDDEN"


def test_get_document_never_exposes_metadata_or_file_path(monkeypatch: pytest.MonkeyPatch):
    doc_id, path = _insert_document(monkeypatch, "policy")
    resp = client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers("employee"))
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {
        "document_id",
        "filename",
        "file_type",
        "category",
        "language",
        "status",
        "extracted_fields",
    }
    assert "file_path" not in body
    assert "metadata" not in body
    assert "secret" not in resp.text
    assert str(path) not in resp.text
