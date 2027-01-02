# Technical Decisions

## Project Timeline Compression
- **Decision**: Compressed 8-week roadmap into 20 days.
- **Reason**: User requirement for faster delivery.
- **Impact**: Prioritizing core documents (Letters, Invoices, Contracts, Policies). Meeting minutes moved to "stretch goal".

## Tech Stack
- **Language**: Python (FastAPI) for backend, TypeScript (React + Vite + Tailwind + shadcn/ui) for frontend. Monorepo structure (`/backend` and `/frontend`).
- **Orchestration**: LangGraph (for complex state/agent loops).
- **LLM**: Gemini API (Free Tier).
    - Dev: `gemini-3.1-flash-lite`
    - Prod: `gemini-3.8-flash`
    - Model switchable via `LLM_MODEL` env var.
- **Database**: PostgreSQL + `pgvector` (unified metadata and vector storage).
- **Embeddings**: Gemini Embedding (Free tier), `vector(768)`.
- **OCR/Vision**:
    - Digital PDF: Direct text extraction.
    - Scans/Photos: LLM Vision (`gemini-3.1-flash-lite` / `gemini-3.8-flash`).
    - Fallback: Tesseract.
- **Reliability**: Configurable provider + Exponential backoff for rate limits.

## UI/UX Design (Office Staff)
- **Language**: Indonesian (simple, non-technical).
- **Views**: Upload, Chat with sources, Confirmation of drafts.
- **States**: Clear loading, error, and empty states.
- **Safety**: Explicit banners stating nothing is finalized without confirmation. Responsive (desktop-first).

## Approved Product & Operational Decisions (from "Proposal / TBD")
| Topic | Decision |
|---|---|
| Authentication & Roles | Seeded demo accounts, hashed passwords, and JWT. No registration. 3 roles: `admin`, `finance_manager`, `employee`. |
| Invoice vs Contract Difference | Zero tolerance — any non-zero difference is flagged (`exceeds_contract = true` when `invoice_total != contract_limit`). |
| Approval Threshold | Payments above **IDR 10,000,000** require `finance_manager` approval. No extra tiers (no director tier). |
| Letter Routing | 4 destination departments: `finance`, `hr`, `legal`, `general`. |
| Agent Limits | Max **10** agent steps per request. |
| Rate Limit Retries | Max **3** retries with exponential backoff on `429`. |
| Embedding Dimension | `768`. |
| Chunking & Retrieval | Chunk size **800 tokens**, overlap **100 tokens**, `top_k = 5`. |
| Similarity & OCR Thresholds | Decide after testing (TBD). |
| Logging & Cost | Keep logs for the project duration; record cost per step; **no budget alert**. |
| Error Codes | Short enum: `VALIDATION_ERROR`, `UNAUTHORIZED`, `FORBIDDEN`, `NOT_FOUND`, `RATE_LIMITED`, `AGENT_STEP_LIMIT`, `PROVIDER_ERROR`, `INTERNAL_ERROR` (Proposal). |

## Open Questions (TBD)
- Exact Gemini Embedding model ID and similarity/OCR thresholds (decide after testing).
- PDF text library (`pypdf` vs `pdfplumber`).
- Session/login mechanism details (JWT chosen; token TTL/refresh not specified).
- Multi-file batch request/response schema.

## Limitations & Deferred Features
- **Tesseract OCR Fallback**: Deferred in favor of Gemini Vision for scans/photos.
- **Stuck "Processing" Documents**: Documents undergoing background processing that crash or timeout mid-pipeline remain in `"processing"` status unless explicitly handled by a cleanup job or retry mechanism.

## Foundation Implementation Notes (chore/foundation)
- **Auth libraries (approved):** `pwdlib[argon2]` for password hashing (Argon2), `PyJWT` for JWT encode/decode. No other auth framework added.
- **Foundation test mode:** end-to-end test uses stubs only; no live database, no live Gemini calls.

