# Retrieval (PDF / Scan / Photo Reading)

## Supported Inputs (from `docs/PRD.md` & `docs/DECISIONS.md`)
- **Digital PDF:** direct text extraction (exact library `pypdf` vs `pdfplumber` — **TBD**).
- **Scans and phone photos:** LLM vision via configurable Gemini flash model (`gemini-3.1-flash-lite` / `gemini-3.8-flash`), with **Tesseract OCR** as fallback.
- **Languages:** Indonesian (`id`) and English (`en`). Source documents are never auto-translated; user answers are in Indonesian.

## Flow (Proposal)
1. User uploads file via `POST /upload` -> stored with `status: "queued"`.
2. Reader updates `status: "processing"`, extracts text (digital PDF or vision/Tesseract) + structured fields (`extracted_fields`).
3. Extracted text is chunked (**800 tokens**, overlap **100 tokens** — Decision) and embedded with Gemini Embedding (`vector(768)` — Decision), stored in `document_chunks` (`pgvector`), and `documents.status` becomes `"parsed"` (or `"error"`).
4. On `POST /chat`, Search performs similarity search on `document_chunks` (`top_k = 5` — Decision), filtered by backend access control.
5. Search returns results (`[{ document_id, file, page, snippet }]`). Every answer must cite sources.

## Configuration
| Parameter | Value | Source |
|---|---|---|
| Embedding dimension | `768` | Decision |
| Chunk size | `800 tokens` | Decision |
| Chunk overlap | `100 tokens` | Decision |
| `top_k` | `5` | Decision |
| Similarity threshold | **TBD** — decide after testing | Decision |
| OCR fallback threshold | **TBD** — decide after testing | Decision |
| Optional reranker | **TBD** | Open question |

## Output
- Answer text in Indonesian.
- `sources`: `[{ document_id, file, page, snippet }]`.
- If no relevant source is found: answer `"Saya tidak tahu"` / `"I don't know"` without inventing facts.
