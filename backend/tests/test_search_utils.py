"""Unit tests for backend/app/agents/search_utils.py — no network, no API calls."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch, call

import pytest
from google.genai.errors import APIError
from pypdf import PdfWriter, PdfReader
from pypdf.generic import DecodedStreamObject, NameObject, NumberObject, DictionaryObject

from app.agents.search_utils import (
    _chunk_text,
    embed_chunks,
    embed_query,
    extract_and_chunk,
    index_document,
)
from app.models.document import Document, DocumentChunk

from app.config import settings


# ===========================================================================
# Helpers
# ===========================================================================

def _make_blank_pdf(path: Path, num_pages: int = 1) -> None:
    """Create a minimal PDF with blank pages (no text)."""
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=612, height=792)
    with open(path, "wb") as f:
        writer.write(f)


def _make_text_pdf(path: Path, pages_text: list[str]) -> None:
    """Create a minimal PDF with text on each page."""
    writer = PdfWriter()

    for text in pages_text:
        page = writer.add_blank_page(width=612, height=792)

        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content_data = f"BT /F1 12 Tf 100 700 Td ({escaped}) Tj ET".encode("latin-1")

        stream = DecodedStreamObject()
        stream.set_data(content_data)
        stream[NameObject("/Length")] = NumberObject(len(content_data))
        page[NameObject("/Contents")] = stream

        # Font resource
        font_dict = DictionaryObject()
        font_dict[NameObject("/Type")] = NameObject("/Font")
        font_dict[NameObject("/Subtype")] = NameObject("/Type1")
        font_dict[NameObject("/BaseFont")] = NameObject("/Helvetica")

        font_res = DictionaryObject()
        font_res[NameObject("/F1")] = font_dict

        resources = DictionaryObject()
        resources[NameObject("/Font")] = font_res
        page[NameObject("/Resources")] = resources

    with open(path, "wb") as f:
        writer.write(f)


# ===========================================================================
# _chunk_text tests
# ===========================================================================

def test_chunk_text_basic() -> None:
    text = "A" * 800
    chunks = _chunk_text(text, chunk_size=800, overlap=100)
    # 800 chars, 800 size, 100 overlap → chunk 0:800, next start would be 700,
    # but the chunk reaches the end of text so we stop after the first.
    assert len(chunks) == 1
    assert chunks[0] == "A" * 800


def test_chunk_text_two_chunks_overlap() -> None:
    # 1500 chars: step=700
    # chunk 0: 0-800
    # chunk 1: 700-1500 (800 chars, reaches end → stop)
    text = "A" * 800 + "B" * 700
    chunks = _chunk_text(text, chunk_size=800, overlap=100)
    assert len(chunks) == 2
    assert chunks[0] == "A" * 800
    assert chunks[1] == "A" * 100 + "B" * 700


def test_chunk_text_exact_multiple() -> None:
    # 2200 chars: step=700
    # chunk 0: 0-800
    # chunk 1: 700-1500
    # chunk 2: 1400-2200 (800 chars, reaches end → stop)
    text = "A" * 800 + "B" * 700 + "C" * 700
    chunks = _chunk_text(text, chunk_size=800, overlap=100)
    assert len(chunks) == 3
    assert chunks[0] == "A" * 800
    assert chunks[1] == "A" * 100 + "B" * 700
    assert chunks[2] == "B" * 100 + "C" * 700


def test_chunk_text_empty() -> None:
    assert _chunk_text("", chunk_size=800, overlap=100) == []


def test_chunk_text_no_overlap() -> None:
    # No overlap means step = chunk_size
    text = "A" * 1600
    chunks = _chunk_text(text, chunk_size=800, overlap=0)
    assert len(chunks) == 2
    assert chunks[0] == "A" * 800
    assert chunks[1] == "A" * 800


# ===========================================================================
# extract_and_chunk tests
# ===========================================================================

def test_extract_and_chunk_page_numbers_and_index() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = Path(tmp) / "test.pdf"
        # Create 2 pages, each with enough text for multiple chunks
        # With overlap=100, step=700, and stop-at-end behavior:
        # page1: 2000 chars -> [800, 800, 400] (3 chunks)
        # page2: 1500 chars -> [800, 700] would be old, now [800, 800] (2 chunks)
        page1_text = "A" * 2000
        page2_text = "B" * 1500
        _make_text_pdf(pdf_path, [page1_text, page2_text])

        chunks = extract_and_chunk(str(pdf_path))

        # Check page 1 chunks
        p1_chunks = [c for c in chunks if c["page"] == 1]
        assert len(p1_chunks) == 3
        for idx, chunk in enumerate(p1_chunks):
            assert chunk["filename"] == "test.pdf"
            assert chunk["page"] == 1
            assert chunk["index"] == idx
        assert p1_chunks[0]["text"] == "A" * 800
        assert p1_chunks[1]["text"] == "A" * 800
        # chunk 2 starts at 1400, ends at 2000 (reaches end)
        assert p1_chunks[2]["text"] == "A" * 600

        # Check page 2 chunks
        p2_chunks = [c for c in chunks if c["page"] == 2]
        assert len(p2_chunks) == 2
        assert p2_chunks[0]["text"] == "B" * 800
        # chunk 1: start=700, end=1500, but text ends at 1500, so reaches end
        assert p2_chunks[1]["text"] == "B" * 800

        # Total chunks across both pages
        assert len(chunks) == 5


def test_extract_and_chunk_corrupt_pdf_raises() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = Path(tmp) / "corrupt.pdf"
        pdf_path.write_bytes(b"not a pdf")

        with pytest.raises(ValueError, match="Corrupt PDF"):
            extract_and_chunk(str(pdf_path))


def test_extract_and_chunk_no_text_raises() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = Path(tmp) / "blank.pdf"
        _make_blank_pdf(pdf_path, num_pages=3)

        # Should raise ValueError because no extractable text
        with pytest.raises(ValueError, match="No extractable text"):
            extract_and_chunk(str(pdf_path))


def test_extract_and_chunk_file_not_found() -> None:
    with pytest.raises(FileNotFoundError):
        extract_and_chunk("/nonexistent/path.pdf")


def test_extract_and_chunk_page_is_one_based() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = Path(tmp) / "multi.pdf"
        # 3 pages
        _make_text_pdf(pdf_path, ["Page1", "Page2", "Page3"])

        chunks = extract_and_chunk(str(pdf_path))

        pages = set(c["page"] for c in chunks)
        assert pages == {1, 2, 3}


# ===========================================================================
# index_document tests
# ===========================================================================

def test_index_document_success() -> None:
    mock_db = MagicMock()
    doc_id = MagicMock()
    mock_doc = MagicMock(filename="test.pdf")
    mock_db.query().filter().first.return_value = mock_doc
    
    pages = [{"page": 1, "text": "chunk1"}, {"page": 2, "text": "chunk2"}]
    
    with patch("app.agents.search_utils.embed_chunks", return_value=[[0.1]*768, [0.2]*768]) as mock_embed:
        count = index_document(mock_db, doc_id, pages)
    
    assert count == 2
    assert mock_embed.call_count == 1
    # Verify chunks passed to embedding contain filename
    passed_chunks = mock_embed.call_args[0][0]
    assert passed_chunks[0]["filename"] == "test.pdf"
    assert passed_chunks[0]["text"] == "chunk1"
    
    assert mock_db.execute.called
    assert mock_db.add.call_count == 2
    assert not mock_db.commit.called
    assert not mock_db.rollback.called


def test_index_document_commit_never_called() -> None:
    """Function must not commit or rollback; caller does."""
    mock_db = MagicMock()
    mock_db.query().filter().first.return_value = MagicMock(filename="t.pdf")

    with patch("app.agents.search_utils.embed_chunks", return_value=[[0.1]*768]):
        index_document(mock_db, MagicMock(), [{"page": 1, "text": "hi"}])

    mock_db.commit.assert_not_called()
    mock_db.rollback.assert_not_called()


def test_index_document_empty_page_filtered() -> None:
    """Empty/whitespace-only pages are skipped, including None."""
    mock_db = MagicMock()
    mock_db.query().filter().first.return_value = MagicMock(filename="t.pdf")
    pages = [
        {"page": 1, "text": "   "},
        {"page": 2, "text": ""},
        {"page": None, "text": None},
        {"page": 3, "text": "valid"},
    ]

    with patch("app.agents.search_utils.embed_chunks", return_value=[[0.1]*768]) as mock_embed:
        count = index_document(mock_db, MagicMock(), pages)

    assert count == 1
    passed_chunks = mock_embed.call_args[0][0]
    assert len(passed_chunks) == 1
    assert passed_chunks[0]["page"] == 3
    assert mock_db.add.call_count == 1


def test_index_document_delete_filtered_by_document_id() -> None:
    """Delete must filter by document_id, not delete all chunks."""
    import uuid
    mock_db = MagicMock()
    mock_db.query().filter().first.return_value = MagicMock(filename="t.pdf")
    doc_id = uuid.uuid4()

    with patch("app.agents.search_utils.embed_chunks", return_value=[[0.1]*768]):
        index_document(mock_db, doc_id, [{"page": 1, "text": "hi"}])

    exec_call = mock_db.execute.call_args
    stmt = exec_call[0][0]
    # Rendered delete must target document_chunks and filter by document_id
    assert "DELETE FROM document_chunks" in str(stmt)
    assert "document_chunks.document_id" in str(stmt)
    # Must not be a full delete (no WHERE or without document_id filter)
    assert stmt.whereclause is not None
    # The bound param must equal the passed document_id
    params = stmt.compile().params
    assert doc_id in params.values()


def test_index_document_not_found() -> None:
    mock_db = MagicMock()
    mock_db.query().filter().first.return_value = None
    with pytest.raises(ValueError, match="Document not found"):
        index_document(mock_db, MagicMock(), [{"page": 1, "text": "hi"}])


def test_index_document_embedding_failure() -> None:
    mock_db = MagicMock()
    mock_db.query().filter().first.return_value = MagicMock(filename="t.pdf")
    
    with patch("app.agents.search_utils.embed_chunks", side_effect=Exception("API Fail")):
        with pytest.raises(Exception, match="API Fail"):
            index_document(mock_db, MagicMock(), [{"page": 1, "text": "hi"}])
    
    # Verify no DB changes
    assert not mock_db.execute.called
    assert not mock_db.add.called


def test_index_document_restart_index() -> None:
    mock_db = MagicMock()
    mock_db.query().filter().first.return_value = MagicMock(filename="t.pdf")
    pages = [
        {"page": 1, "text": "A"*1500}, # 2 chunks
        {"page": 2, "text": "short"},   # 1 chunk
    ]

    with patch("app.agents.search_utils.embed_chunks", return_value=[[0.1]*768, [0.1]*768, [0.1]*768]):
        index_document(mock_db, MagicMock(), pages)

    # Check added chunks indices: page1 -> [0,1], page2 -> [0]
    added_chunks = [call_args[0][0] for call_args in mock_db.add.call_args_list]
    indices = [c.chunk_index for c in added_chunks]
    assert indices == [0, 1, 0]


# ===========================================================================
# Embedding tests (mocked)
# ===========================================================================

def test_embed_chunks_fake_client() -> None:
    """Each chunk dict should get its own vector (mocked)."""
    chunks = [
        {"filename": "a.pdf", "page": 1, "index": 0, "text": "hello"},
        {"filename": "a.pdf", "page": 1, "index": 1, "text": "world"},
        {"filename": "b.pdf", "page": 2, "index": 0, "text": "foo"},
    ]

    mock_client = MagicMock()
    mock_embed = mock_client.models.embed_content

    # Return different vectors for each call
    vectors = [
        [0.1] * 768,
        [0.2] * 768,
        [0.3] * 768,
    ]

    def side_effect(model, contents, config):
        idx = mock_embed.call_count - 1
        resp = MagicMock()
        resp.embeddings = [MagicMock(values=vectors[idx])]
        return resp

    mock_embed.side_effect = side_effect

    with patch("app.agents.search_utils.genai.Client", return_value=mock_client):
        with patch.object(settings, "GOOGLE_API_KEY", "fake-key-for-test"):
            result = embed_chunks(chunks)

    assert len(result) == 3
    assert result[0] == [0.1] * 768
    assert result[1] == [0.2] * 768
    assert result[2] == [0.3] * 768
    assert mock_embed.call_count == 3


def test_embed_chunks_prefix_format() -> None:
    """Verify the prefix format passed to embed_content."""
    chunks = [{"filename": "doc.pdf", "page": 1, "index": 0, "text": "chunk text"}]

    mock_client = MagicMock()
    mock_embed = mock_client.models.embed_content

    resp = MagicMock()
    resp.embeddings = [MagicMock(values=[0.0] * 768)]
    mock_embed.return_value = resp

    with patch("app.agents.search_utils.genai.Client", return_value=mock_client):
        with patch.object(settings, "GOOGLE_API_KEY", "fake-key"):
            embed_chunks(chunks)

    # Check the contents argument
    call_args = mock_embed.call_args
    content = call_args.kwargs["contents"]
    assert content == "title: doc.pdf | text: chunk text"
    assert call_args.kwargs["model"] == "gemini-embedding-2"
    assert call_args.kwargs["config"].output_dimensionality == 768


def test_embed_query_prefix_format() -> None:
    mock_client = MagicMock()
    mock_embed = mock_client.models.embed_content

    resp = MagicMock()
    resp.embeddings = [MagicMock(values=[0.0] * 768)]
    mock_embed.return_value = resp

    with patch("app.agents.search_utils.genai.Client", return_value=mock_client):
        with patch.object(settings, "GOOGLE_API_KEY", "fake-key"):
            embed_query("what is the answer?")

    call_args = mock_embed.call_args
    content = call_args.kwargs["contents"]
    assert content == "task: search result | query: what is the answer?"


@pytest.mark.parametrize("key", ["", "placeholder_key", "your_gemini_key"])
def test_embed_chunks_missing_api_key_raises(key: str) -> None:
    chunks = [{"filename": "a.pdf", "page": 1, "index": 0, "text": "x"}]

    with patch.object(settings, "GOOGLE_API_KEY", key):
        with pytest.raises(ValueError, match="GOOGLE_API_KEY is missing"):
            embed_chunks(chunks)


@pytest.mark.parametrize("key", ["", "placeholder_key", "your_gemini_key"])
def test_embed_query_missing_api_key_raises(key: str) -> None:
    with patch.object(settings, "GOOGLE_API_KEY", key):
        with pytest.raises(ValueError, match="GOOGLE_API_KEY is missing"):
            embed_query("test")


# ===========================================================================
# Retry on 429 tests
# ===========================================================================

def _make_api_error_429() -> APIError:
    """Build a google.genai.errors.APIError with code=429."""
    return APIError(429, {"error": {"message": "Resource exhausted"}})


def test_embed_retry_on_429_max_three_retries() -> None:
    """Should retry up to 3 times (4 total attempts) on 429, then succeed."""
    chunks = [{"filename": "a.pdf", "page": 1, "index": 0, "text": "x"}]

    mock_client = MagicMock()
    mock_embed = mock_client.models.embed_content

    exc_429 = _make_api_error_429()
    vectors = [[0.5] * 768]

    call_count = [0]

    def side_effect(model, contents, config):
        call_count[0] += 1
        if call_count[0] < 4:
            raise exc_429
        resp = MagicMock()
        resp.embeddings = [MagicMock(values=vectors[0])]
        return resp

    mock_embed.side_effect = side_effect

    with patch("app.agents.search_utils.genai.Client", return_value=mock_client):
        with patch.object(settings, "GOOGLE_API_KEY", "fake-key"):
            with patch("app.agents.search_utils.time.sleep") as mock_sleep:
                result = embed_chunks(chunks)

    assert result == [[0.5] * 768]
    assert mock_embed.call_count == 4
    # Exponential backoff: 1s, 2s, 4s
    mock_sleep.assert_has_calls([call(1), call(2), call(4)])


def test_embed_retry_on_429_fails_after_max() -> None:
    """Should fail after 3 retries (4 attempts) if 429 persists."""
    chunks = [{"filename": "a.pdf", "page": 1, "index": 0, "text": "x"}]

    mock_client = MagicMock()
    mock_embed = mock_client.models.embed_content
    exc_429 = _make_api_error_429()
    mock_embed.side_effect = exc_429

    with patch("app.agents.search_utils.genai.Client", return_value=mock_client):
        with patch.object(settings, "GOOGLE_API_KEY", "fake-key"):
            with patch("app.agents.search_utils.time.sleep") as mock_sleep:
                with pytest.raises(APIError, match="429"):
                    embed_chunks(chunks)

    assert mock_embed.call_count == 4
    mock_sleep.assert_has_calls([call(1), call(2), call(4)])


def test_embed_non_429_error_no_retry() -> None:
    """Non-429 errors should not be retried."""
    chunks = [{"filename": "a.pdf", "page": 1, "index": 0, "text": "x"}]

    mock_client = MagicMock()
    mock_embed = mock_client.models.embed_content
    mock_embed.side_effect = ValueError("invalid request")

    with patch("app.agents.search_utils.genai.Client", return_value=mock_client):
        with patch.object(settings, "GOOGLE_API_KEY", "fake-key"):
            with patch("app.agents.search_utils.time.sleep") as mock_sleep:
                with pytest.raises(ValueError, match="invalid request"):
                    embed_chunks(chunks)

    assert mock_embed.call_count == 1
    mock_sleep.assert_not_called()
