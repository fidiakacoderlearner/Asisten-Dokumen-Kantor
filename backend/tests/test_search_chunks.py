"""Tests for search_chunks() in search_utils.py."""

from __future__ import annotations

import uuid
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models.base import Base
from app.models.document import Document, DocumentChunk
from app.permissions import ROLE_DOCUMENT_CATEGORIES
from app.schemas.contracts import SearchResult
from app.agents.search_utils import search_chunks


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


# Deterministic test vectors (768 dims)
E1 = [1.0] + [0.0] * 767
E2 = [0.0, 1.0] + [0.0] * 766
E3 = [0.0, 0.0, 1.0] + [0.0] * 765

def _make_doc(category: str, status: str = "parsed", filename: str = "doc.pdf") -> Document:
    return Document(
        id=uuid.uuid4(),
        filename=filename,
        file_type="pdf",
        category=category,
        language="id",
        status=status,
        file_path=f"/tmp/{filename}",
    )


def _make_chunk(
    doc: Document,
    page: int | None,
    chunk_index: int,
    text: str,
    embedding: list[float],
) -> DocumentChunk:
    return DocumentChunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=chunk_index,
        text=text,
        embedding=embedding,
        page=page,
        source_snippet=text,
    )


@pytest.fixture(autouse=True)
def init_test_db():
    Base.metadata.drop_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db():
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _seed_docs_and_chunks(db):
    """Create parsed docs across categories with deterministic embeddings."""
    doc_policy = _make_doc("policy", status="parsed", filename="policy.pdf")
    doc_invoice = _make_doc("invoice", status="parsed", filename="invoice.pdf")
    doc_contract = _make_doc("contract", status="parsed", filename="contract.pdf")
    doc_letter = _make_doc("letter", status="parsed", filename="letter.pdf")
    doc_minutes = _make_doc("minutes", status="parsed", filename="minutes.pdf")
    doc_processing = _make_doc("policy", status="processing", filename="processing.pdf")

    db.add_all([doc_policy, doc_invoice, doc_contract, doc_letter, doc_minutes, doc_processing])
    db.flush()

    # e1 chunks (distance 0 to query e1)
    c_policy_e1 = _make_chunk(doc_policy, page=1, chunk_index=0, text="policy e1", embedding=E1)
    c_invoice_e1 = _make_chunk(doc_invoice, page=1, chunk_index=0, text="invoice e1", embedding=E1)
    c_contract_e1 = _make_chunk(doc_contract, page=1, chunk_index=0, text="contract e1", embedding=E1)
    c_letter_e1 = _make_chunk(doc_letter, page=1, chunk_index=0, text="letter e1", embedding=E1)
    c_minutes_e1 = _make_chunk(doc_minutes, page=1, chunk_index=0, text="minutes e1", embedding=E1)
    # e2 chunk (distance 1 to query e1)
    c_policy_e2 = _make_chunk(doc_policy, page=2, chunk_index=1, text="policy e2", embedding=E2)
    # page NULL (should be skipped)
    c_policy_null = _make_chunk(doc_policy, page=None, chunk_index=2, text="policy null", embedding=E1)
    # non-parsed doc chunk
    c_processing = _make_chunk(doc_processing, page=1, chunk_index=0, text="processing", embedding=E1)

    db.add_all([c_policy_e1, c_invoice_e1, c_contract_e1, c_letter_e1, c_minutes_e1, c_policy_e2, c_policy_null, c_processing])
    db.commit()

    return {
        "policy": doc_policy,
        "invoice": doc_invoice,
        "contract": doc_contract,
        "letter": doc_letter,
        "minutes": doc_minutes,
        "processing": doc_processing,
    }


def test_unknown_role_returns_empty_without_embedding(db):
    with patch("app.agents.search_utils.embed_query") as mock_embed:
        result = search_chunks(db, role="unknown", query="kebijakan")
        assert result == []
        mock_embed.assert_not_called()


def test_blank_query_returns_empty_without_embedding(db):
    with patch("app.agents.search_utils.embed_query") as mock_embed:
        assert search_chunks(db, role="admin", query="") == []
        assert search_chunks(db, role="admin", query="   ") == []
        mock_embed.assert_not_called()


def test_empty_document_ids_returns_empty_without_embedding(db):
    with patch("app.agents.search_utils.embed_query") as mock_embed:
        result = search_chunks(db, role="admin", query="kebijakan", document_ids=[])
        assert result == []
        mock_embed.assert_not_called()


def test_employee_sees_only_policy(db):
    docs = _seed_docs_and_chunks(db)
    with patch("app.agents.search_utils.embed_query", return_value=E1) as mock_embed:
        results = search_chunks(db, role="employee", query="kebijakan", top_k=10)
        mock_embed.assert_called_once()
    assert all(isinstance(r, SearchResult) for r in results)
    assert {r.document_id for r in results} == {str(docs["policy"].id)}
    assert all(r.file == "policy.pdf" for r in results)


def test_finance_manager_sees_invoice_contract_policy(db):
    docs = _seed_docs_and_chunks(db)
    with patch("app.agents.search_utils.embed_query", return_value=E1):
        results = search_chunks(db, role="finance_manager", query="uang", top_k=10)
    assert {r.document_id for r in results} == {
        str(docs["policy"].id),
        str(docs["invoice"].id),
        str(docs["contract"].id),
    }


def test_admin_sees_all_categories(db):
    docs = _seed_docs_and_chunks(db)
    with patch("app.agents.search_utils.embed_query", return_value=E1):
        results = search_chunks(db, role="admin", query="semua", top_k=10)
    assert {r.document_id for r in results} == {
        str(docs["policy"].id),
        str(docs["invoice"].id),
        str(docs["contract"].id),
        str(docs["letter"].id),
        str(docs["minutes"].id),
    }


def test_non_parsed_documents_excluded(db):
    docs = _seed_docs_and_chunks(db)
    with patch("app.agents.search_utils.embed_query", return_value=E1):
        results = search_chunks(db, role="admin", query="processing", top_k=10)
    assert str(docs["processing"].id) not in {r.document_id for r in results}


def test_page_null_chunks_excluded(db):
    docs = _seed_docs_and_chunks(db)
    with patch("app.agents.search_utils.embed_query", return_value=E1):
        results = search_chunks(db, role="admin", query="policy", top_k=10)
    policy_results = [r for r in results if r.document_id == str(docs["policy"].id)]
    assert all(r.page is not None for r in policy_results)
    assert all(r.snippet != "policy null" for r in policy_results)


def test_employee_passing_invoice_document_id_gets_empty(db):
    docs = _seed_docs_and_chunks(db)
    with patch("app.agents.search_utils.embed_query", return_value=E1) as mock_embed:
        results = search_chunks(
            db,
            role="employee",
            query="invoice",
            document_ids=[docs["invoice"].id],
        )
        mock_embed.assert_called_once()
    assert results == []


def test_document_ids_narrows_search(db):
    docs = _seed_docs_and_chunks(db)
    with patch("app.agents.search_utils.embed_query", return_value=E1):
        results = search_chunks(
            db,
            role="admin",
            query="policy",
            document_ids=[docs["policy"].id],
            top_k=10,
        )
    assert results != []
    assert {r.document_id for r in results} == {str(docs["policy"].id)}


def test_max_distance_filters_results(db):
    _seed_docs_and_chunks(db)
    # e1 query: e1 chunks have distance 0, e2 chunk has distance 1
    with patch("app.agents.search_utils.embed_query", return_value=E1):
        results = search_chunks(db, role="admin", query="policy", max_distance=0.5, top_k=10)
    assert results != []
    # policy e2 has distance 1, should be excluded
    assert all(r.snippet != "policy e2" for r in results)
    assert all(r.snippet in {"policy e1", "invoice e1", "contract e1", "letter e1", "minutes e1"} for r in results)


def test_empty_result_when_nothing_within_max_distance(db):
    _seed_docs_and_chunks(db)
    # E3 is orthogonal to every seeded chunk, so all distances are 1
    with patch("app.agents.search_utils.embed_query", return_value=E3):
        results = search_chunks(db, role="admin", query="policy", max_distance=0.5, top_k=10)
    assert results == []


def test_results_ordered_by_distance(db):
    docs = _seed_docs_and_chunks(db)
    # query e1: e1 chunks distance 0, policy e2 distance 1 -> e2 should come last
    with patch("app.agents.search_utils.embed_query", return_value=E1):
        results = search_chunks(db, role="admin", query="policy", top_k=10)
    snippets = [r.snippet for r in results]
    # e2 must be after e1s (distance 1 vs 0)
    assert "policy e2" in snippets
    assert snippets.index("policy e2") > snippets.index("policy e1")


def test_top_k_limits_results(db):
    _seed_docs_and_chunks(db)
    with patch("app.agents.search_utils.embed_query", return_value=E1):
        results = search_chunks(db, role="admin", query="semua", top_k=2)
    assert len(results) == 2


def test_search_result_fields_correct(db):
    docs = _seed_docs_and_chunks(db)
    with patch("app.agents.search_utils.embed_query", return_value=E1):
        results = search_chunks(db, role="employee", query="kebijakan", top_k=1)
    assert len(results) == 1
    r = results[0]
    assert r.document_id == str(docs["policy"].id)
    assert r.file == "policy.pdf"
    assert r.page == 1
    assert r.snippet == "policy e1"
    assert r.extracted_limit_idr is None
    assert r.approval_threshold_idr is None
