"""Tests for contract adapter factory and search function.
Uses TEST_DATABASE_URL for real database, mocks Gemini/embedding calls."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from unittest.mock import patch

import pytest
from google.genai.errors import APIError
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.agents.search_utils import _contains_amount, create_contract_adapter
from app.config import settings
from app.models.base import Base
from app.models.document import Document, DocumentChunk, ExtractedField

# --- DB setup (TEST_DATABASE_URL only) ---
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


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def init_test_db():
    """Create tables before each test, drop after."""
    Base.metadata.drop_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db():
    """Provide a fresh database session."""
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def finance_manager_user(db):
    """Create a finance_manager user for role-based tests."""
    from app.models.user import User
    from app.auth import hash_password
    user = User(
        id=uuid.uuid4(),
        username="finance_test",
        password_hash=hash_password("secret_finance"),
        role="finance_manager",
    )
    db.add(user)
    db.commit()
    return user


@pytest.fixture
def employee_user(db):
    """Create an employee user for role-based tests."""
    from app.models.user import User
    from app.auth import hash_password
    user = User(
        id=uuid.uuid4(),
        username="employee_test",
        password_hash=hash_password("secret_employee"),
        role="employee",
    )
    db.add(user)
    db.commit()
    return user


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _make_api_error_429():
    return APIError(429, {"error": {"message": "Resource exhausted"}})


def _make_api_error_500():
    return APIError(500, {"error": {"message": "Internal server error"}})


def create_invoice(db, contract_number: str = "INV-123", status: str = "parsed"):
    """Create an invoice document with extracted fields."""
    invoice_id = uuid.uuid4()
    doc = Document(
        id=invoice_id,
        filename="invoice.pdf",
        file_type="pdf",
        category="invoice",
        language="id",
        status=status,
        uploaded_by=None,
        uploaded_at=datetime.utcnow(),
        file_path="/tmp/invoice.pdf",
        doc_metadata=None,
    )
    db.add(doc)
    db.commit()

    # Add extracted fields
    db.add(ExtractedField(
        id=uuid.uuid4(),
        document_id=invoice_id,
        field_name="contract_number",
        value=contract_number,
        confidence=0.95,
        source_page=1,
    ))
    db.commit()
    return doc


def create_contract(db, contract_number: str, contract_limit: str):
    """Create a contract document with extracted fields."""
    contract_id = uuid.uuid4()
    doc = Document(
        id=contract_id,
        filename="contract.pdf",
        file_type="pdf",
        category="contract",
        language="id",
        status="parsed",
        uploaded_by=None,
        uploaded_at=datetime.utcnow(),
        file_path="/tmp/contract.pdf",
        doc_metadata=None,
    )
    db.add(doc)
    db.commit()

    db.add(ExtractedField(
        id=uuid.uuid4(),
        document_id=contract_id,
        field_name="contract_number",
        value=contract_number,
        confidence=0.95,
        source_page=1,
    ))
    db.add(ExtractedField(
        id=uuid.uuid4(),
        document_id=contract_id,
        field_name="contract_limit",
        value=contract_limit,
        confidence=0.95,
        source_page=1,
    ))
    db.commit()
    return doc


def create_policy(db):
    """Create a policy document."""
    policy_id = uuid.uuid4()
    doc = Document(
        id=policy_id,
        filename="policy.pdf",
        file_type="pdf",
        category="policy",
        language="id",
        status="parsed",
        uploaded_by=None,
        uploaded_at=datetime.utcnow(),
        file_path="/tmp/policy.pdf",
        doc_metadata=None,
    )
    db.add(doc)
    db.commit()
    return doc


def create_chunk(db, document_id: uuid.UUID, text: str, page: int = 1):
    """Create a document chunk with a dummy embedding."""
    chunk = DocumentChunk(
        document_id=document_id,
        chunk_index=0,
        text=text,
        embedding=[0.1] * 768,
        page=page,
        source_snippet=text[:200] if len(text) > 200 else text,
    )
    db.add(chunk)
    db.commit()
    return chunk


# ---------------------------------------------------------------------------
# Factory basic tests
# ---------------------------------------------------------------------------

def test_create_contract_adapter_returns_callable(db, finance_manager_user):
    """Factory should return a search_fn callable."""
    search_fn = create_contract_adapter(db, "finance_manager")
    assert callable(search_fn)


def test_invalid_doc_id_returns_error(db, finance_manager_user):
    """Invalid UUID doc_id returns error envelope."""
    search_fn = create_contract_adapter(db, "finance_manager")
    result = search_fn("contract limit", "not-a-uuid")
    assert result.status == "error"


def test_document_not_found_returns_error(db, finance_manager_user):
    """Non-existent doc_id returns error envelope."""
    search_fn = create_contract_adapter(db, "finance_manager")
    result = search_fn("contract limit", str(uuid.uuid4()))
    assert result.status == "error"


def test_non_invoice_doc_id_returns_error(db, finance_manager_user):
    """Document that is not an invoice returns error."""
    contract = create_contract(db, "CON-001", "Rp17.000.000")
    search_fn = create_contract_adapter(db, "finance_manager")
    result = search_fn("contract limit", str(contract.id))
    assert result.status == "error"


def test_unparsed_document_returns_error(db, finance_manager_user):
    """Document with status != parsed returns error."""
    from app.models.document import Document
    doc_id = uuid.uuid4()
    db.add(Document(
        id=doc_id,
        filename="err.pdf",
        file_type="pdf",
        category="invoice",
        language="id",
        status="error",
        uploaded_by=None,
        uploaded_at=datetime.utcnow(),
        file_path="/tmp/err.pdf",
        doc_metadata=None,
    ))
    db.commit()
    db.add(ExtractedField(
        document_id=doc_id,
        field_name="contract_number",
        value="INV-ERR",
        confidence=0.9,
        source_page=1,
    ))
    db.commit()

    search_fn = create_contract_adapter(db, "finance_manager")
    result = search_fn("contract limit", str(doc_id))
    assert result.status == "error"


def test_employee_role_returns_error(db, employee_user):
    """Employee role cannot view invoice documents."""
    invoice = create_invoice(db)
    search_fn = create_contract_adapter(db, "employee")
    result = search_fn("contract limit", str(invoice.id))
    assert result.status == "error"


# ---------------------------------------------------------------------------
# Success path tests
# ---------------------------------------------------------------------------

def test_success_path_contract_limit_attached(db, finance_manager_user):
    """Invoice with contract_number -> contract found with limit in chunk -> limit attached."""
    invoice = create_invoice(db, "INV-123")
    contract = create_contract(db, "INV-123", "Rp17.000.000")

    # Need to patch embed_query to avoid calling real Gemini
    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        create_chunk(db, contract.id, "Limit kontrak adalah 17.000.000 rupiah")
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice.id))

    assert result.status == "success"
    assert len(result.payload.results) >= 1

    # Find the contract result
    contract_results = [r for r in result.payload.results if r.extracted_limit_idr is not None]
    assert len(contract_results) >= 1
    assert contract_results[0].extracted_limit_idr == 17000000


def test_two_different_limits_both_returned(db, finance_manager_user):
    """Two contracts with different limits -> both returned with different extracted_limit_idr."""
    invoice = create_invoice(db, "INV-123")
    contract_1 = create_contract(db, "INV-123", "Rp17.000.000")
    contract_2 = create_contract(db, "INV-123", "Rp20.000.000")

    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        create_chunk(db, contract_1.id, "Limit kontrak 1: 17.000.000")
        create_chunk(db, contract_2.id, "Limit kontrak 2: 20.000.000")
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice.id))

    assert result.status == "success"
    assert len(result.payload.results) >= 2

    limits = [r.extracted_limit_idr for r in result.payload.results if r.extracted_limit_idr is not None]
    assert 17000000 in limits
    assert 20000000 in limits


def test_invalid_limit_skipped(db, finance_manager_user):
    """Contract with invalid limit (negative, zero, non-numeric) -> skipped."""
    invoice = create_invoice(db, "INV-123")
    # Rp0 is invalid (not > 0)
    contract = create_contract(db, "INV-123", "Rp0")

    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        create_chunk(db, contract.id, "Limit kontrak adalah 0")
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice.id))

    assert result.status == "success"
    for r in result.payload.results:
        assert r.extracted_limit_idr is None


def test_amount_not_found_in_chunk_no_limit_attached(db, finance_manager_user):
    """Contract with valid limit but chunk text doesn't contain the amount -> no limit attached."""
    invoice = create_invoice(db, "INV-123")
    contract = create_contract(db, "INV-123", "Rp17.000.000")

    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        create_chunk(db, contract.id, "Limit kontrak adalah sepuluh juta")  # No 17.000.000
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice.id))

    assert result.status == "success"
    for r in result.payload.results:
        assert r.extracted_limit_idr is None


def test_contract_limit_does_not_match_inside_longer_number(db, finance_manager_user):
    """7.000.000 must not match 17.000.000 in chunk text."""
    invoice = create_invoice(db, "INV-123")
    contract = create_contract(db, "INV-123", "Rp7.000.000")

    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        create_chunk(db, contract.id, "Limit kontrak adalah 17.000.000 rupiah")
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice.id))

    assert result.status == "success"
    assert all(r.extracted_limit_idr is None for r in result.payload.results)


def test_contract_limit_matches_with_comma_zero_suffix(db, finance_manager_user):
    """17.000.000 matches chunk text with ,00 suffix."""
    invoice = create_invoice(db, "INV-123")
    contract = create_contract(db, "INV-123", "Rp17.000.000")

    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        create_chunk(db, contract.id, "Limit kontrak adalah 17.000.000,00 rupiah")
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice.id))

    contract_results = [r for r in result.payload.results if r.extracted_limit_idr is not None]
    assert len(contract_results) == 1
    assert contract_results[0].extracted_limit_idr == 17000000


# ---------------------------------------------------------------------------
# Policy chunk tests
# ---------------------------------------------------------------------------

def test_missing_contract_number_with_policy_docs_returns_policy_chunks(db, finance_manager_user):
    """Invoice without contract_number, but policy docs exist -> returns policy chunks."""
    # Create invoice without contract_number
    invoice_id = uuid.uuid4()
    db.add(Document(
        id=invoice_id,
        filename="invoice.pdf",
        file_type="pdf",
        category="invoice",
        language="id",
        status="parsed",
        uploaded_by=None,
        uploaded_at=datetime.utcnow(),
        file_path="/tmp/invoice.pdf",
        doc_metadata=None,
    ))
    db.commit()
    # No ExtractedField for contract_number

    policy = create_policy(db)
    policy_chunk = create_chunk(db, policy.id, "Persetujuan pembayaran di atas 10.000.000")

    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice_id))

    assert result.status == "success"
    # Should have policy chunk
    policy_results = [r for r in result.payload.results if r.extracted_limit_idr is None]
    assert len(policy_results) >= 1


def test_contract_not_found_returns_policy_chunks(db, finance_manager_user):
    """No contracts with matching contract_number -> returns policy chunks only."""
    invoice = create_invoice(db, "INV-999")
    policy = create_policy(db)

    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        create_chunk(db, policy.id, "Persetujuan di atas 10.000.000")
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice.id))

    assert result.status == "success"
    policy_results = [r for r in result.payload.results if r.extracted_limit_idr is None]
    assert len(policy_results) >= 1


def test_no_policy_chunk_returns_contract_results(db, finance_manager_user):
    """No policy chunks found -> continue, return contract results only."""
    invoice = create_invoice(db, "INV-123")
    contract = create_contract(db, "INV-123", "Rp17.000.000")

    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        create_chunk(db, contract.id, "Limit kontrak adalah 17.000.000 rupiah")
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice.id))

    assert result.status == "success"
    contract_results = [r for r in result.payload.results if r.extracted_limit_idr is not None]
    assert len(contract_results) == 1
    assert contract_results[0].extracted_limit_idr == 17000000


def test_policy_chunk_included_without_limit(db, finance_manager_user):
    """Policy chunk stating 10.000.000 is returned as source with no extracted_limit_idr."""
    invoice = create_invoice(db, "INV-123")
    contract = create_contract(db, "INV-123", "Rp17.000.000")
    policy = create_policy(db)

    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        create_chunk(db, contract.id, "Limit kontrak adalah 17.000.000 rupiah")
        create_chunk(db, policy.id, "Persetujuan pembayaran di atas 10.000.000")
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice.id))

    assert result.status == "success"
    assert len(result.payload.results) >= 2

    policy_results = [r for r in result.payload.results if r.extracted_limit_idr is None]
    assert len(policy_results) >= 1
    assert "10.000.000" in policy_results[0].snippet or "10,000,000" in policy_results[0].snippet


# ---------------------------------------------------------------------------
# Embedding error tests
# ---------------------------------------------------------------------------

def test_embedding_error_429_returns_rate_limited(db, finance_manager_user):
    """Embedding failure with 429 -> ErrorEnvelope with RATE_LIMITED."""
    invoice = create_invoice(db, "INV-123")
    policy = create_policy(db)
    create_chunk(db, policy.id, "Limit 10.000.000")

    with patch("app.agents.search_utils.embed_query", side_effect=_make_api_error_429()):
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice.id))

    assert result.status == "error"
    assert result.payload.error_code == "RATE_LIMITED"
    assert result.payload.retryable is True


def test_embedding_error_500_returns_provider_error(db, finance_manager_user):
    """Embedding failure with 500 -> ErrorEnvelope with PROVIDER_ERROR."""
    invoice = create_invoice(db, "INV-123")
    policy = create_policy(db)
    create_chunk(db, policy.id, "Limit 10.000.000")

    with patch("app.agents.search_utils.embed_query", side_effect=_make_api_error_500()):
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice.id))

    assert result.status == "error"
    assert result.payload.error_code == "PROVIDER_ERROR"
    assert result.payload.retryable is True


def test_policy_amount_does_not_match_inside_longer_number(db, finance_manager_user):
    """10.000.000 must not match 110.000.000 in policy chunk snippet."""
    invoice_id = uuid.uuid4()
    db.add(Document(
        id=invoice_id,
        filename="invoice.pdf",
        file_type="pdf",
        category="invoice",
        language="id",
        status="parsed",
        uploaded_by=None,
        uploaded_at=datetime.utcnow(),
        file_path="/tmp/invoice.pdf",
        doc_metadata=None,
    ))
    db.commit()
    policy = create_policy(db)
    create_chunk(db, policy.id, "Persetujuan pembayaran di atas 110.000.000")

    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice_id))

    assert result.status == "success"
    assert result.payload.results == []


def test_policy_amount_matches_with_comma_zero_suffix(db, finance_manager_user):
    """10.000.000 matches policy chunk snippet with ,00 suffix."""
    invoice_id = uuid.uuid4()
    db.add(Document(
        id=invoice_id,
        filename="invoice.pdf",
        file_type="pdf",
        category="invoice",
        language="id",
        status="parsed",
        uploaded_by=None,
        uploaded_at=datetime.utcnow(),
        file_path="/tmp/invoice.pdf",
        doc_metadata=None,
    ))
    db.commit()
    policy = create_policy(db)
    create_chunk(db, policy.id, "Persetujuan pembayaran di atas 10.000.000,00")

    with patch("app.agents.search_utils.embed_query", return_value=[0.1] * 768):
        search_fn = create_contract_adapter(db, "finance_manager")
        result = search_fn("contract limit", str(invoice_id))

    assert result.status == "success"
    assert len(result.payload.results) == 1
    assert result.payload.results[0].extracted_limit_idr is None


def test_policy_non_api_error_returns_provider_error(db, finance_manager_user, caplog):
    """Non-APIError in policy search -> PROVIDER_ERROR envelope, logs only type."""
    invoice_id = uuid.uuid4()
    db.add(Document(
        id=invoice_id,
        filename="invoice.pdf",
        file_type="pdf",
        category="invoice",
        language="id",
        status="parsed",
        uploaded_by=None,
        uploaded_at=datetime.utcnow(),
        file_path="/tmp/invoice.pdf",
        doc_metadata=None,
    ))
    db.commit()
    policy = create_policy(db)
    create_chunk(db, policy.id, "Persetujuan pembayaran di atas 10.000.000")

    with patch("app.agents.search_utils.embed_query", side_effect=RuntimeError("secret detail")):
        search_fn = create_contract_adapter(db, "finance_manager")
        with caplog.at_level(logging.WARNING):
            result = search_fn("contract limit", str(invoice_id))

    assert result.status == "error"
    assert result.payload.error_code == "PROVIDER_ERROR"
    assert result.payload.retryable is True
    assert "RuntimeError" in caplog.text
    assert "secret detail" not in caplog.text


@pytest.mark.parametrize(
    "text, amount",
    [
        ("1.250.000", 250000),
        ("1.000.000.000", 1000000),
        ("17.000.000,50", 17000000),
    ],
)
def test_contains_amount_no_match(text, amount):
    assert not _contains_amount(text, amount)


@pytest.mark.parametrize(
    "text",
    [
        "Rp.17.000.000.",
        "Rp17.000.000,00",
        "Rp 17.000.000,-",
    ],
)
def test_contains_amount_match(text):
    assert _contains_amount(text, 17000000)