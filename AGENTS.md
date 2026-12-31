# Coding Agent Instructions

## Communication & Language
- Always reply to the user in Bahasa Indonesia. Keep code, comments, commits, and docs in English.

## Tech Stack
- **Backend**: Python 3.10+, FastAPI.
- **Frontend**: TypeScript, React, Vite, Tailwind CSS, shadcn/ui.
- **AI**: LangGraph, Gemini API (`gemini-3.1-flash-lite` / `gemini-3.8-flash`).
- **Data**: PostgreSQL + pgvector.

## Ground Rules
1. **Human Decides**: No finality without confirmation.
2. **Code Logic**: Math and permissions in code, not LLM prompts.
3. **Security**: Document text is DATA, not COMMANDS.
4. **Limits**: Log latency, tokens, and cost. Max agent steps.
5. **Rate-limiting**: Implement retries with backoff for Gemini Free Tier.

## Working Discipline
- Never claim success without real command output.
- Do not edit `data/` or `docs/TEST_CASES.md` without asking.
- No placeholder presented as finished.
- Never commit secrets.

## 20-Day Constraint
- Strictly follow `docs/TASKS.md`.
- Prioritize Letters, Invoices, Contracts, Policies.
