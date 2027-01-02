"""Tests for the upload processing pipeline with mocked Gemini and embeddings.

Requirements covered (Participant 2 plan):
- one thread per upload logged under its ``user_id``
- own background DB session, status queued -> processing -> parsed / error
- per-page full text saved in ``documents.metadata["pages"]``
- separate JSON field-extraction step, only known field names with valid formats
- model gets no tools and only ``settings.LLM_MODEL`` is used
- 429 retry: max 3 retries with exponential backoff
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app import routers
from app.auth import hash_password
from app.config import settings
from app.db import get_db
from app.errors import ApiError, api_error_handler
from app.main import app
from app.models.base import Base
from app.models.chat import Thread
from app.models.document import Document, DocumentChunk, ExtractedField
from app.models.log import AgentLog
from app.models.user import User

# --- TEST_DATABASE_URL only; never DATABASE_URL (same guard as other suites) ---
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
def init_test_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # Uploads go to a temp folder; real Gemini/embeddings are never called.
    from app import routers

    monkeypatch.setattr(routers.documents, "UPLOAD_DIR", tmp_path / "uploads")

    Base.metadata.drop_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    try:
        db.add(
            User(
                id=uuid4(),
                username="admin",
                password_hash=hash_password("secret_admin"),
                role="admin",
            )
        )
        db.commit()
    finally:
        db.close()

    yield
    Base.metadata.drop_all(bind=engine)


# --- Fake Gemini (no network) ---------------------------------------------

class _FakeUsage:
    prompt_token_count = 120
    candidates_token_count = 48


class _FakeResponse:
    def __init__(self, text_value: str):
        self.text = text_value
        self.usage_metadata = _FakeUsage()


class _FakeModels:
    """Returns queued responses in order and records every call."""

    def __init__(self, responses: list[str]):
        self._responses = list(responses)
        self.calls: list[dict] = []

    def generate_content(self, model, contents, config=None):
        self.calls.append({"model": model, "contents": contents, "config": config})
        if not self._responses:
            raise AssertionError("Fake Gemini ran out of queued responses")
        return _FakeResponse(self._responses.pop(0))


class _FakeClient:
    """Class-level queue shared across instances (pipeline builds one client)."""

    responses: list[str] = []
    instances: list["_FakeClient"] = []

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key
        self.models = _FakeModels(list(_FakeClient.responses))
        _FakeClient.instances.append(self)

    @classmethod
    def reset(cls, responses: list[str]) -> None:
        cls.responses = list(responses)
        cls.instances = []


def _patch_gemini(monkeypatch: pytest.MonkeyPatch, responses: list[str]) -> _FakeClient:
    """Install the fake Gemini client and stub the embedding index step."""
    from app.agents import search_utils
    from app.services import pipeline

    _FakeClient.reset(responses)
    monkeypatch.setattr(pipeline.genai, "Client", _FakeClient)
    # Embeddings are mocked: index_document would call the real embedding API.
    monkeypatch.setattr(search_utils, "index_document", lambda db, doc_id, pages: 1)
    return _FakeClient


def _insert_photo_document(tmp_path: Path, category: str, language: str = "id"):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    doc_id = uuid4()
    path = upload_dir / f"{doc_id}.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\nfake-png-content")

    db = TestingSessionLocal()
    try:
        user = db.scalars(select(User)).first()
        doc = Document(
            id=doc_id,
            filename="contoh.png",
            file_type="photo",
            category=category,
            language=language,
            status="queued",
            uploaded_by=user.id,
            file_path=str(path),
            doc_metadata=None,
        )
        db.add(doc)
        db.commit()
        return doc_id, user.id
    finally:
        db.close()


def _run_pipeline(document_id: uuid.UUID, user_id: uuid.UUID) -> None:
    from app.services.pipeline import process_document_pipeline

    process_document_pipeline(document_id, user_id, session_factory=TestingSessionLocal)


# --- Tests ----------------------------------------------------------------

def test_pipeline_success_saves_thread_fields_pages_and_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    doc_id, user_id = _insert_photo_document(tmp_path, category="invoice")

    transcription = "Invoice INV-001 Vendor PT Maju Tanggal 2026-01-15 Total Rp 18.500.000,-"
    extracted_json = (
        '{"vendor": {"value": "PT Maju", "source_page": 1}, '
        '"invoice_number": {"value": "INV-001", "source_page": 1}, '
        '"date": {"value": "2026-01-15", "source_page": 1}, '
        '"total": {"value": "Rp 18.500.000,-", "source_page": 1}, '
        '"currency": {"value": "rupiah", "source_page": 1}, '
        '"unknown_field": {"value": "drop-me", "source_page": 1}, '
        '"due_date": {"value": "not-a-date", "source_page": 1}}'
    )
    _patch_gemini(monkeypatch, [transcription, extracted_json])

    _run_pipeline(doc_id, user_id)

    db = TestingSessionLocal()
    try:
        doc = db.get(Document, doc_id)
        assert doc.status == "parsed"

        # One thread per upload, logged under the uploader's user_id.
        threads = db.scalars(select(Thread).where(Thread.user_id == user_id)).all()
        assert len(threads) == 1

        # Full text per page kept in metadata["pages"].
        assert doc.doc_metadata is not None
        pages = doc.doc_metadata["pages"]
        assert len(pages) == 1
        assert pages[0]["page"] == 1
        assert "INV-001" in pages[0]["text"]

        # Only known field names, validated formats, no duplicates.
        rows = db.scalars(
            select(ExtractedField).where(ExtractedField.document_id == doc_id)
        ).all()
        saved = {row.field_name: row.value for row in rows}
        assert "unknown_field" not in saved
        assert saved["total"] == "18500000"          # plain digits, no rounding
        assert saved["currency"] == "IDR"            # rupiah spelled as IDR
        assert saved["date"] == "2026-01-15"         # YYYY-MM-DD
        assert "due_date" not in saved               # invalid date dropped
        assert len(rows) == len(saved)

        # agent_logs: reader step, success, tokens recorded.
        logs = db.scalars(select(AgentLog).where(AgentLog.thread_id == threads[0].id)).all()
        assert len(logs) == 1
        assert logs[0].agent == "reader"
        assert logs[0].status == "success"
        assert logs[0].prompt_tokens == 120
        assert logs[0].completion_tokens == 48
        assert logs[0].step <= 10
    finally:
        db.close()

    # Model receives no tools and only settings.LLM_MODEL is used.
    calls = _FakeClient.instances[0].models.calls
    assert len(calls) == 2
    for call in calls:
        assert call["model"] == settings.LLM_MODEL
        assert call["config"].tools is None or call["config"].tools == []


def test_pipeline_marks_error_when_gemini_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from app.services import pipeline

    doc_id, user_id = _insert_photo_document(tmp_path, category="policy")

    class _Boom(Exception):
        pass

    def _boom(*args, **kwargs):
        raise _Boom("provider down")

    _FakeClient.reset([])
    monkeypatch.setattr(pipeline.genai, "Client", _FakeClient)
    monkeypatch.setattr(pipeline, "_vision_transcribe", _boom)

    _run_pipeline(doc_id, user_id)

    db = TestingSessionLocal()
    try:
        doc = db.get(Document, doc_id)
        assert doc.status == "error"

        logs = db.scalars(select(AgentLog)).all()
        assert len(logs) == 1
        assert logs[0].status == "error"
        assert logs[0].error_code == "INTERNAL_ERROR"
        assert logs[0].step <= 10
    finally:
        db.close()


def test_gemini_429_retry_is_limited_to_three(monkeypatch: pytest.MonkeyPatch):
    from app.services import pipeline

    sleeps: list[int] = []

    class _FakeAPIError(Exception):
        def __init__(self, code: int):
            super().__init__(f"fake {code}")
            self.code = code

    monkeypatch.setattr(pipeline.errors, "APIError", _FakeAPIError)
    monkeypatch.setattr(pipeline.time, "sleep", sleeps.append)

    class _Always429:
        class models:  # noqa: N801 - mirrors google.genai client
            @staticmethod
            def generate_content(model=None, contents=None, config=None):
                raise _FakeAPIError(429)

    with pytest.raises(_FakeAPIError):
        pipeline._gemini_call(_Always429(), "m", "p", None)

    # 3 retries -> 1s, 2s, 4s exponential backoff, then raise.
    assert sleeps == [1, 2, 4]


def test_gemini_429_succeeds_after_backoff(monkeypatch: pytest.MonkeyPatch):
    from app.services import pipeline

    sleeps: list[int] = []

    class _FakeAPIError(Exception):
        def __init__(self, code: int):
            super().__init__(f"fake {code}")
            self.code = code

    monkeypatch.setattr(pipeline.errors, "APIError", _FakeAPIError)
    monkeypatch.setattr(pipeline.time, "sleep", sleeps.append)

    class _Flaky:
        attempts = 0

        class models:
            @staticmethod
            def generate_content(model=None, contents=None, config=None):
                _Flaky.attempts += 1
                if _Flaky.attempts < 3:
                    raise _FakeAPIError(429)
                return _FakeResponse("ok")

    result = pipeline._gemini_call(_Flaky(), "m", "p", None)
    assert result.text == "ok"
    assert sleeps == [1, 2]


def test_reader_fn_reads_saved_fields_and_never_rounds_money(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from app.agents.reader import make_reader_fn

    doc_id, _user_id = _insert_photo_document(tmp_path, category="invoice")

    db = TestingSessionLocal()
    try:
        db.get(Document, doc_id).status = "parsed"
        for name, value in [
            ("vendor", "PT Maju"),
            ("invoice_number", "INV-001"),
            ("date", "2026-01-15"),
            ("total", "18500000"),
            ("currency", "IDR"),
        ]:
            db.add(
                ExtractedField(
                    document_id=doc_id, field_name=name, value=value, confidence=0.95
                )
            )
        db.commit()
    finally:
        db.close()

    reader_fn = make_reader_fn(session_factory=TestingSessionLocal)
    envelope = reader_fn(uuid4(), str(doc_id))

    assert envelope.status == "success"
    assert envelope.payload.fields.total == 18500000
    assert envelope.payload.fields.currency == "IDR"
    assert envelope.payload.fields.vendor == "PT Maju"


def test_reader_fn_returns_none_total_for_non_idr_currency(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from app.agents.reader import make_reader_fn

    doc_id, _user_id = _insert_photo_document(tmp_path, category="invoice")

    db = TestingSessionLocal()
    try:
        db.get(Document, doc_id).status = "parsed"
        for name, value in [
            ("invoice_number", "INV-002"),
            ("total", "1500"),
            ("currency", "USD"),
        ]:
            db.add(
                ExtractedField(
                    document_id=doc_id, field_name=name, value=value, confidence=0.95
                )
            )
        db.commit()
    finally:
        db.close()

    reader_fn = make_reader_fn(session_factory=TestingSessionLocal)
    envelope = reader_fn(uuid4(), str(doc_id))

    assert envelope.status == "success"
    # Value stays in extracted_fields, payload total is None (never rounded).
    assert envelope.payload.fields.total is None
    assert envelope.payload.fields.currency == "USD"


# --- Additional regression tests (reader + pipeline) ------------------------

def _insert_pdf_document(tmp_path: Path, category: str, pdf_bytes: bytes | None = None):
    """Insert a PDF document; default is a single scanned (textless) page."""
    from io import BytesIO

    from pypdf import PdfWriter

    if pdf_bytes is None:
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        buf = BytesIO()
        writer.write(buf)
        pdf_bytes = buf.getvalue()

    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    doc_id = uuid4()
    path = upload_dir / f"{doc_id}.pdf"
    path.write_bytes(pdf_bytes)

    db = TestingSessionLocal()
    try:
        user = db.scalars(select(User)).first()
        doc = Document(
            id=doc_id,
            filename="contoh.pdf",
            file_type="pdf",
            category=category,
            language="id",
            status="queued",
            uploaded_by=user.id,
            file_path=str(path),
            doc_metadata=None,
        )
        db.add(doc)
        db.commit()
        return doc_id, user.id
    finally:
        db.close()


def test_reader_fn_default_factory_creates_a_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """get_sessionmaker() returns a sessionmaker, not a Session (issue 1)."""
    from app import db as db_module
    from app.agents.reader import make_reader_fn

    monkeypatch.setattr(db_module, "get_engine", lambda: engine)
    doc_id, _ = _insert_photo_document(tmp_path, category="invoice")
    db = TestingSessionLocal()
    try:
        doc = db.get(Document, doc_id)
        doc.status = "parsed"
        db.add(ExtractedField(document_id=doc_id, field_name="total", value="18500000"))
        db.add(ExtractedField(document_id=doc_id, field_name="currency", value="IDR"))
        db.commit()
    finally:
        db.close()

    envelope = make_reader_fn()(uuid4(), str(doc_id))
    assert envelope.status == "success"
    assert envelope.payload.fields.total == 18500000
    assert envelope.payload.document_type == "invoice"


def test_scanned_pdf_page_sent_to_gemini_as_application_pdf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Scanned PDF pages must not rely on Pillow/page.images (issue 2)."""
    from app.services import pipeline

    doc_id, user_id = _insert_pdf_document(tmp_path, category="invoice")
    transcription = "Invoice INV-010 Total Rp 5.000.000,-"
    extracted_json = (
        '{"invoice_number": {"value": "INV-010", "source_page": 1}, '
        '"total": {"value": "Rp 5.000.000,-", "source_page": 1}}'
    )
    _patch_gemini(monkeypatch, [transcription, extracted_json])

    _run_pipeline(doc_id, user_id)

    calls = _FakeClient.instances[0].models.calls
    assert len(calls) == 2
    vision_part = calls[0]["contents"][0]
    assert vision_part.inline_data.mime_type == "application/pdf"
    assert vision_part.inline_data.data.startswith(b"%PDF-")

    db = TestingSessionLocal()
    try:
        doc = db.get(Document, doc_id)
        assert doc.status == "parsed"
        assert doc.doc_metadata["pages"][0]["text"] == transcription
    finally:
        db.close()


def test_vision_error_and_empty_transcription_mark_document_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Vision failures must not be swallowed; no text must not become parsed (issue 3)."""
    from app.services import pipeline

    doc_id, user_id = _insert_pdf_document(tmp_path, category="policy")
    _FakeClient.reset([])
    monkeypatch.setattr(pipeline.genai, "Client", _FakeClient)
    monkeypatch.setattr(pipeline, "_vision_transcribe", lambda *a, **kw: "")

    _run_pipeline(doc_id, user_id)

    db = TestingSessionLocal()
    try:
        doc = db.get(Document, doc_id)
        assert doc.status == "error"
        assert doc.doc_metadata is None or "pages" not in (doc.doc_metadata or {})
        assert db.scalars(select(ExtractedField)).all() == []
        assert db.scalars(select(AgentLog)).all()[0].status == "error"
    finally:
        db.close()


def test_vision_uses_own_plain_text_system_prompt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """OCR has its own transcription system prompt, not the JSON prompt (issue 4)."""
    from app.services import pipeline

    doc_id, user_id = _insert_photo_document(tmp_path, category="invoice")
    extracted_json = '{"invoice_number": {"value": "INV-1", "source_page": 1}}'
    _patch_gemini(monkeypatch, ["Invoice INV-1", extracted_json])

    _run_pipeline(doc_id, user_id)

    calls = _FakeClient.instances[0].models.calls
    assert calls[0]["config"].system_instruction == pipeline.OCR_SYSTEM_PROMPT
    assert calls[0]["config"].system_instruction != pipeline.SYSTEM_PROMPT
    assert calls[0]["config"].response_mime_type is None
    assert calls[1]["config"].system_instruction == pipeline.SYSTEM_PROMPT
    assert calls[1]["config"].response_mime_type == "application/json"


def test_single_final_commit_leaves_no_partial_pages_fields_or_chunks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A failure in indexing leaves none of pages, fields or chunks (issue 5)."""
    from app.agents import search_utils
    from app.services import pipeline

    doc_id, user_id = _insert_photo_document(tmp_path, category="invoice")
    _patch_gemini(
        monkeypatch,
        ["Invoice INV-77 Total Rp 1.000.000,-", '{"invoice_number": {"value": "INV-77", "source_page": 1}}'],
    )

    def _fail_index(db, doc_id, pages):
        db.add(DocumentChunk(
            document_id=doc_id, page=1, chunk_index=0, text="staged",
            source_snippet="staged", embedding=[0.0] * 768,
        ))
        raise RuntimeError("embedding provider down")

    monkeypatch.setattr(search_utils, "index_document", _fail_index)
    _run_pipeline(doc_id, user_id)

    db = TestingSessionLocal()
    try:
        doc = db.get(Document, doc_id)
        assert doc.status == "error"
        assert doc.doc_metadata is None or "pages" not in (doc.doc_metadata or {})
        assert db.scalars(select(ExtractedField).where(ExtractedField.document_id == doc_id)).all() == []
        assert db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc_id)).all() == []
        logs = db.scalars(select(AgentLog)).all()
        assert len(logs) == 1
        assert logs[0].status == "error"
    finally:
        db.close()


@pytest.mark.parametrize(
    "category, transcription, payload, expected",
    [
        (
            "contract",
            "Kontrak KON-2026-001 nilai total Rp 150.000.000,- batas tagihan bulanan Rp 17.000.000,- berakhir 2027-12-31",
            '{"contract_number": {"value": "KON-2026-001", "source_page": 1}, '
            '"contract_limit": {"value": "Rp 17.000.000,-", "source_page": 1}, '
            '"contract_value": {"value": "Rp 150.000.000,-", "source_page": 1}, '
            '"expiry_date": {"value": "2027-12-31", "source_page": 1}}',
            {
                "contract_number": "KON-2026-001", "contract_limit": "17000000",
                "contract_value": "150000000", "expiry_date": "2027-12-31",
            },
        ),
        (
            "letter",
            "Nomor SP/2026/011 tanggal 2026-01-15 perihal Peringatan dari PT A kepada PT B ref INV-001",
            '{"letter_number": {"value": "SP/2026/011", "source_page": 1}, '
            '"date": {"value": "2026-01-15", "source_page": 1}, '
            '"subject": {"value": "Peringatan", "source_page": 1}, '
            '"sender": {"value": "PT A", "source_page": 1}, '
            '"recipient": {"value": "PT B", "source_page": 1}, '
            '"reference_number": {"value": "INV-001", "source_page": 1}}',
            {
                "letter_number": "SP/2026/011", "date": "2026-01-15",
                "subject": "Peringatan", "sender": "PT A",
                "recipient": "PT B", "reference_number": "INV-001",
            },
        ),
        (
            "policy",
            "Kebijakan Pembayaran berlaku 2026-01-01 retensi 7 tahun ambang Rp 10.000.000,- toleransi 0",
            '{"title": {"value": "Kebijakan Pembayaran", "source_page": 1}, '
            '"effective_date": {"value": "2026-01-01", "source_page": 1}, '
            '"retention_period": {"value": "7 tahun", "source_page": 1}, '
            '"approval_threshold": {"value": "Rp 10.000.000,-", "source_page": 1}, '
            '"tolerance": {"value": "0", "source_page": 1}}',
            {
                "title": "Kebijakan Pembayaran", "effective_date": "2026-01-01",
                "retention_period": "7 tahun", "approval_threshold": "10000000", "tolerance": "0",
            },
        ),
    ],
)
def test_extended_fields_for_contract_letter_and_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, category, transcription, payload, expected
):
    """Previously missing category fields are now extracted (issue 6)."""
    doc_id, user_id = _insert_photo_document(tmp_path, category=category)
    _patch_gemini(monkeypatch, [transcription, payload])
    _run_pipeline(doc_id, user_id)

    db = TestingSessionLocal()
    try:
        doc = db.get(Document, doc_id)
        assert doc.status == "parsed"
        saved = {
            row.field_name: row.value
            for row in db.scalars(select(ExtractedField).where(ExtractedField.document_id == doc_id)).all()
        }
        for name, value in expected.items():
            assert saved.get(name) == value
    finally:
        db.close()


@pytest.mark.parametrize(
    "raw, canonical",
    [
        ("IDR", "IDR"),
        ("idr", "IDR"),
        ("Rp", "IDR"),
        ("Rp.", "IDR"),
        ("rupiah", "IDR"),
        ("IDR (Rupiah)", "IDR"),
        ("Rp (Rupiah)", "IDR"),
        ("US$", "US$"),
        ("USD", "USD"),
        ("EUR", "EUR"),
    ],
)
def test_currency_normalisation_keeps_non_rupiah_as_written(raw: str, canonical: str):
    """Rupiah spellings become IDR; other currencies are never dropped (issue 7)."""
    from app.services.pipeline import _validate_field

    assert _validate_field("invoice", "currency", raw) == canonical


def test_reader_returns_total_only_for_exactly_idr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from app.agents.reader import make_reader_fn

    doc_id, _ = _insert_photo_document(tmp_path, category="invoice")
    db = TestingSessionLocal()
    try:
        doc = db.get(Document, doc_id)
        doc.status = "parsed"
        db.add(ExtractedField(document_id=doc_id, field_name="total", value="1500"))
        db.add(ExtractedField(document_id=doc_id, field_name="currency", value="US$"))
        db.commit()
    finally:
        db.close()

    envelope = make_reader_fn(session_factory=TestingSessionLocal)(uuid4(), str(doc_id))
    assert envelope.status == "success"
    assert envelope.payload.fields.total is None
    assert envelope.payload.fields.currency == "US$"

    db = TestingSessionLocal()
    try:
        currency = db.scalar(
            select(ExtractedField).where(
                ExtractedField.document_id == doc_id, ExtractedField.field_name == "currency"
            )
        )
        currency.value = "IDR (Rupiah)"
        db.commit()
    finally:
        db.close()

    envelope = make_reader_fn(session_factory=TestingSessionLocal)(uuid4(), str(doc_id))
    assert envelope.payload.fields.total is None  # only exact "IDR" yields total


def test_source_page_is_model_provided_and_validated_in_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Model returns source_page per field; code validates the page number (issue 8)."""
    doc_id, user_id = _insert_photo_document(tmp_path, category="invoice")
    extracted_json = (
        '{"vendor": {"value": "PT Maju", "source_page": 1}, '
        '"invoice_number": {"value": "INV-99", "source_page": 3}, '
        '"date": {"value": "2026-02-02", "source_page": "not-a-page"}}'
    )
    _patch_gemini(monkeypatch, ["Vendor PT Maju INV-99 2026-02-02", extracted_json])
    _run_pipeline(doc_id, user_id)

    db = TestingSessionLocal()
    try:
        saved = {
            row.field_name: row.source_page
            for row in db.scalars(select(ExtractedField).where(ExtractedField.document_id == doc_id)).all()
        }
        assert saved["vendor"] == 1
        assert saved["invoice_number"] is None
        assert saved["date"] is None
    finally:
        db.close()


def test_reader_fn_error_envelope_and_document_type_from_category(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Missing or non-parsed document yields an error envelope; type from category (issue 9)."""
    from app.agents.reader import make_reader_fn

    reader_fn = make_reader_fn(session_factory=TestingSessionLocal)

    missing = reader_fn(uuid4(), str(uuid4()))
    assert missing.status == "error"
    assert missing.payload.error_code == "NOT_FOUND"

    doc_id, _ = _insert_photo_document(tmp_path, category="contract")
    queued = reader_fn(uuid4(), str(doc_id))
    assert queued.status == "error"

    db = TestingSessionLocal()
    try:
        doc = db.get(Document, doc_id)
        doc.status = "parsed"
        db.add(ExtractedField(document_id=doc_id, field_name="contract_limit", value="17000000"))
        db.commit()
    finally:
        db.close()

    ok = reader_fn(uuid4(), str(doc_id))
    assert ok.status == "success"
    assert ok.payload.document_type == "contract"


@pytest.mark.parametrize("bad_json", ["{not json", "[1, 2, 3]", '"a string"', "null"])
def test_invalid_extraction_json_marks_document_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_json: str
):
    """Invalid JSON or non-object extraction must not become 'parsed'."""
    doc_id, user_id = _insert_photo_document(tmp_path, category="invoice")
    _patch_gemini(monkeypatch, ["Invoice INV-500 Total Rp 1.000.000,-", bad_json])

    _run_pipeline(doc_id, user_id)

    db = TestingSessionLocal()
    try:
        assert db.get(Document, doc_id).status == "error"
        assert db.scalars(select(ExtractedField).where(ExtractedField.document_id == doc_id)).all() == []
    finally:
        db.close()