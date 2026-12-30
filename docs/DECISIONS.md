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
- **Database**: PostgreSQL + `pgvector` (unified metadata and vector storage).
- **Embeddings**: Gemini Embedding (Free tier).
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
