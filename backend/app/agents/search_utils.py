"""Search utilities: PDF text extraction, chunking, and embedding."""

from __future__ import annotations

import os
import time
import uuid
from typing import Any

from google import genai
from google.genai import errors, types
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy import delete

from app.config import settings
from app.models.document import Document, DocumentChunk


# ---------------------------------------------------------------------------
# Helper: chunk text into overlapping slices
# ---------------------------------------------------------------------------

def _chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> list[str]:
    """Split *text* into chunks of *chunk_size* with *overlap* overlap.

    Consecutive chunks start ``chunk_size - overlap`` characters apart.
    The last chunk may be shorter than *chunk_size*.
    """
    if not text:
        return []
    step = chunk_size - overlap
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunk = text[start:end]
        chunks.append(chunk)
        if end == len(text):
            break
        start += step
    return chunks


# ---------------------------------------------------------------------------
# extract_and_chunk
# ---------------------------------------------------------------------------

def extract_and_chunk(pdf_path: str) -> list[dict[str, Any]]:
    """Extract text from each PDF page and chunk it.

    Returns a list of dicts::

        [
            {
                "filename": "name.pdf",
                "page": 1,          # 1-based page number
                "index": 0,         # chunk index within the page
                "text": "…",
            },
            …
        ]

    Raises:
        ValueError: if the PDF is corrupt or contains no extractable text.
        FileNotFoundError: if the path does not exist.
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    try:
        reader = PdfReader(pdf_path)
        # pypdf may report no pages for an empty/degenerate PDF
        if not reader.pages:
            raise ValueError(f"No pages found in PDF: {pdf_path}")
    except PdfReadError as exc:
        raise ValueError(f"Corrupt PDF: {pdf_path}") from exc

    filename = os.path.basename(pdf_path)
    results: list[dict[str, Any]] = []

    for idx, page in enumerate(reader.pages, start=1):  # page is 1-based
        try:
            raw_text = page.extract_text() or ""
        except Exception as exc:
            raise ValueError(f"Error extracting text from page {idx}") from exc

        if raw_text.strip():
            chunks = _chunk_text(raw_text, chunk_size=800, overlap=100)
            for chunk_idx, chunk_text in enumerate(chunks):
                results.append({
                    "filename": filename,
                    "page": idx,
                    "index": chunk_idx,
                    "text": chunk_text,
                })

    if not results:
        raise ValueError(f"No extractable text found in PDF: {pdf_path}")

    return results


# ---------------------------------------------------------------------------
# Embedding
# ---------------------------------------------------------------------------

_INVALID_KEYS = {"", "placeholder_key", "your_gemini_key"}


def _get_client() -> genai.Client:
    """Validate API key and return a genai Client."""
    key = settings.GOOGLE_API_KEY
    if key in _INVALID_KEYS:
        raise ValueError("GOOGLE_API_KEY is missing or set to a placeholder value.")
    return genai.Client(api_key=key)


def _embed_with_retry(
    client: genai.Client,
    content: str,
    model: str = "gemini-embedding-2",
    max_attempts: int = 4,
) -> list[float]:
    """Call models.embed_content with manual 429 retry (exponential backoff)."""

    attempt = 0
    while attempt < max_attempts:
        try:
            response = client.models.embed_content(
                model=model,
                contents=content,
                config=types.EmbedContentConfig(
                    output_dimensionality=768,
                ),
            )
            return response.embeddings[0].values
        except errors.APIError as exc:
            if exc.code != 429:
                raise
            attempt += 1
            if attempt >= max_attempts:
                raise
            # exponential backoff: 1s, 2s, 4s
            time.sleep(2 ** (attempt - 1))


def embed_chunks(chunks: list[dict[str, Any]]) -> list[list[float]]:
    """Embed each chunk dict individually.

    Each chunk is embedded as the string:
        "title: {filename} | text: {chunk['text']}"

    Returns a list of vectors (list[float]) with length equal to *len(chunks)*.
    """
    client = _get_client()
    model = "gemini-embedding-2"

    vectors: list[list[float]] = []
    for chunk in chunks:
        prefix = f"title: {chunk['filename']} | text: {chunk['text']}"
        vec = _embed_with_retry(client, prefix, model=model)
        vectors.append(vec)

    return vectors


def embed_query(question: str) -> list[float]:
    """Embed a search query string.

    The prompt prefix is: "task: search result | query: {question}"
    """
    client = _get_client()
    prefix = f"task: search result | query: {question}"
    vec = _embed_with_retry(client, prefix)
    return vec


def index_document(db: Any, document_id: uuid.UUID, pages: list[dict[str, Any]]) -> int:
    """Index pages for a document.

    Calculates embeddings, replaces old chunks with new ones.
    Caller responsible for transaction commit/rollback.

    Raises:
        ValueError: if document not found or no pages have text.
    """
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise ValueError(f"Document not found: {document_id}")

    valid_pages = [p for p in pages if (p.get("text") or "").strip()]
    if not valid_pages:
        raise ValueError("No pages with text provided.")

    chunks_to_embed = []
    chunk_records = []

    for p in valid_pages:
        page_num = p["page"]
        text = p["text"]
        chunks = _chunk_text(text, chunk_size=800, overlap=100)
        for idx, chunk_text in enumerate(chunks):
            record = {
                "document_id": document_id,
                "page": page_num,
                "chunk_index": idx,
                "text": chunk_text,
                "source_snippet": chunk_text,
                "filename": doc.filename,
            }
            chunks_to_embed.append(record)
            chunk_records.append(record)

    vectors = embed_chunks(chunks_to_embed)

    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))

    for i, record in enumerate(chunk_records):
        db.add(DocumentChunk(
            document_id=record["document_id"],
            page=record["page"],
            chunk_index=record["chunk_index"],
            text=record["text"],
            source_snippet=record["source_snippet"],
            embedding=vectors[i]
        ))

    return len(chunk_records)
