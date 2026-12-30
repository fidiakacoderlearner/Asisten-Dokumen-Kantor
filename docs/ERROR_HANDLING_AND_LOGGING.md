# Error Handling & Logging

## Agent Limits (from `docs/PRD.md`)
- Maximum agent steps per request: **TBD** (Proposal: e.g., `10`). Stop execution and return best-effort answer or safe fallback if exceeded.
- Every step is logged in `agent_logs` (`docs/DATABASE.md`).

## Rate Limiting (from stack decision)
- Gemini Free Tier `429` errors handled with exponential backoff and max retries: **TBD** (Proposal: e.g., `3`).
- **Proposal:** If retries are exhausted, return user-friendly Indonesian message: `"Sistem sedang sibuk, coba lagi nanti."`

## Error Responses (Proposal)
```json
{ "error": "string", "retryable": true, "message_id": "uuid" }
```
- `retryable: true` for `429` and transient network errors.
- `retryable: false` for `400`, `401`, `403`, `404`, and validation errors.

## Logging (from PRD ground rules; schema is Proposal)
Every agent step records:
- `thread_id`, `task_id`, `agent`, `step`, `status`, `prompt_tokens`, `completion_tokens`, `latency_ms`, `cost_usd`, `created_at`.
- **Proposal / TBD:** Daily cost/quota alert threshold.

## Empty / Unknown State (from `docs/PRD.md`)
- If the answer is not in uploaded documents: return `"Saya tidak tahu"` / `"I don't know."`
- Never fabricate sources, calculations, or unreadable text.
