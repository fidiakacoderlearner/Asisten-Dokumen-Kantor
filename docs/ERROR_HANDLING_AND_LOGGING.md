# Error Handling & Logging

## Agent Limits (Decisions)
- Maximum agent steps per request: **10**. On exceeding, return `422` / `AGENT_STEP_LIMIT` with safe fallback response.
- Every step is logged in `agent_logs` (`docs/DATABASE.md`).

## Rate Limiting (Decisions)
- Gemini Free Tier `429` errors handled with exponential backoff, max **3 retries**.
- On exhaustion, return `502` / `PROVIDER_ERROR` (`retryable: true`) and user-friendly Indonesian message: `"Sistem sedang sibuk, coba lagi nanti."`

## Error Codes (Proposal enum; Decisions)
| HTTP | `error_code` | Retryable |
|---|---|---|
| 400 | `VALIDATION_ERROR` | false |
| 401 | `UNAUTHORIZED` | false |
| 403 | `FORBIDDEN` | false |
| 404 | `NOT_FOUND` | false |
| 422 | `AGENT_STEP_LIMIT` | false |
| 429 | `RATE_LIMITED` | true |
| 502 | `PROVIDER_ERROR` | true |
| 500 | `INTERNAL_ERROR` | false |

Error body:
```json
{ "error_code": "RATE_LIMITED", "error": "string", "retryable": true, "message_id": "uuid" }
```

## Logging (PRD ground rules; Decisions)
Every agent step records:
- `thread_id`, `task_id`, `agent`, `step`, `status`, `error_code`, `prompt_tokens`, `completion_tokens`, `latency_ms`, `cost_usd`, `created_at`.
- Logs kept for the **project duration**; cost recorded per step and cumulative; **no budget alert**.

## Empty / Unknown State (from `docs/PRD.md`)
- If the answer is not in uploaded documents: return `"Saya tidak tahu"` / `"I don't know."`
- Never fabricate sources, calculations, or unreadable text.
