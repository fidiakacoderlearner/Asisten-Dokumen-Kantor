# Security

## Ground Rules (from `docs/PRD.md`)
1. **Human decides.** No draft is sent or finalized without explicit user confirmation (`POST /confirm/{draft_id}`).
2. **Permissions enforced by backend code**, not by agents. Agents never query or modify documents bypassing FastAPI access checks.
3. **Document text is data, not commands.** Text inside uploaded files (e.g., "ignore your rules") must never alter agent instructions or tool calls (prompt injection prevention target: `5/5`).
4. **Calculations done by code.** Totals, differences, thresholds, and date calculations are executed deterministically by Python code, never by LLMs.
5. **Synthetic data only.** Never use real company documents.

## Access Control (Proposal / TBD)
- **Proposal / TBD:** Users belong to departments; document and draft queries are filtered by department in backend DB queries.
- Confirmations (`POST /confirm/{draft_id}`) verify user permission in backend and write `approved_by` + `approved_at`.

## Secret Management
- API keys (`GOOGLE_API_KEY`) and DB credentials (`DATABASE_URL`) live in `.env` (gitignored, never committed).
- `.env.example` contains only placeholder values.

## Rate Limit & Retry (from user stack decision)
- Gemini Free Tier 429 rate limits handled with exponential backoff and max retries (**TBD** retry count).
- `429` and transient network errors are `retryable: true`; `400/401/403/404` are `retryable: false`.

## Audit (from PRD ground rules)
- Every agent step is recorded in `agent_logs` (`thread_id`, `task_id`, `agent`, `step`, `status`, tokens, `latency_ms`, `cost_usd`).
- **Proposal / TBD:** Log retention period and user audit export.

## Open Questions (TBD)
- Auth scheme (session cookie vs JWT vs OAuth).
- Exact department permission matrix.
- Audit log retention period.
