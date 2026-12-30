# System Architecture

## Components
- **Frontend**: React + Vite, TypeScript, Tailwind CSS, shadcn/ui (`/frontend`).
- **Backend**: FastAPI (`/backend`).
- **Orchestration**: LangGraph.
- **Database**: PostgreSQL with `pgvector`.
- **LLM**: Gemini API (`gemini-3.1-flash-lite` / `gemini-3.8-flash`).

## Data Flow
1. **Upload**: User uploads file via React UI -> FastAPI -> Reader -> Database (Text + Vector).
2. **Chat**: User prompt -> Coordinator (LangGraph) -> Search (pgvector) -> Action (Draft) -> Checker (Verify).
3. **Confirm**: User reviews draft in Confirmation UI -> Approves -> Action executed.
