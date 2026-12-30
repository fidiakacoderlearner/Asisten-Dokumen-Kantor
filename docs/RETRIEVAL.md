# Retrieval (PDF / Scan / Photo Reading)

## Supported Inputs (from PRD & Decisions)
- **Digital PDF:** direct text extraction (e.g. `pypdf` or `pdfplumber` — exact library **TBD**).
- **Scans and phone photos:** LLM vision via configurable Gemini flash model (`gemini-3.1-flash-lite` / `gemini-3.8-flash`), with **Tesseract OCR** as fallback.
- **Languages:** Indonesian (`id`) and English (`en`). Source documents are never auto-translated; user answers are in Indonesian.

## Flow (Proposal)
1. User uploads file via `POST /upload` -> stored with `status: "queued"`.
2. Reader updates `status: "processing"`, extracts text (digital PDF or vision/Tesseract) + structured fields (`extracted_fields`).
3. Extracted text is chunked and embedded with Gemini Embedding (free tier), stored in `document_chunks` (`pgvector`), and `documents.status` becomes `"parsed"` (or `"error"`).
4. On `POST /chat`, Search performs similarity search on `document_chunks` (filtered by backend access control).
5. Search returns top-k results (`[{ document_id, file, page, snippet }]`). Every answer must cite sources.

## Configuration (Proposal / TBD)
- Chunk size and overlap — **TBD**.
- `top_k` chunks per query (example `5` in `MESSAGE_CONTRACTS.md`) — **TBD**.
- Similarity threshold — **TBD**.
- Optional reranker — **TBD**.
- OCR quality/confidence threshold to trigger Tesseract fallback — **TBD**.

## Output
- Answer text in Indonesian.
- `sources`: `[{ document_id, file, page, snippet }]`.
- If no relevant source is found: answer `"Saya tidak tahu"` / `"I don't know"` without inventing facts.
