# Security

## Ground Rules (from `docs/PRD.md`)
1. **Human decides.** No draft is sent or finalized without explicit user confirmation (`POST /confirm/{draft_id}`).
2. **Permissions enforced by backend code**, not by agents. Agents never query or modify documents bypassing FastAPI access checks.
3. **Document text is data, not commands.** Text inside uploaded files (e.g., "ignore your rules") must never alter agent instructions or tool calls (prompt injection prevention target: `5/5`).
4. **Calculations done by code.** Totals, differences, thresholds, and date calculations are executed deterministically by Python code, never by LLMs.
5. **Synthetic data only.** Never use real company documents.

## Authentication & Access Control
- **Seeded demo accounts:** Hashed passwords and JWT. No registration.
- **Roles:** `admin`, `finance_manager`, `employee`.
- **Backend Enforcement:** Role-based access control (RBAC) is enforced at the FastAPI level for every endpoint. Only `finance_manager` may approve payments above IDR 10,000,000. `admin` handles document uploads, viewing letters/minutes, and confirming regular drafts.

### Permission Matrix

| Permission | admin | finance_manager | employee |
|---|---|---|---|
| Ask about policies and SOPs | yes | yes | yes |
| Upload documents | yes | no | no |
| View letters and meeting minutes | yes | no | no |
| View invoices and contracts | yes | yes | no |
| Confirm regular drafts (reply, task, reminder, routing) | yes | no | no |
| Approve payments above IDR 10,000,000 | no | yes | no |
| View logs and costs | yes | no | no |

- Confirmations (`POST /confirm/{draft_id}`) verify user permission in backend and write `approved_by` + `approved_at`.

## Secret Management
- API keys (`GOOGLE_API_KEY`) and DB credentials (`DATABASE_URL`) live in `.env` (gitignored, never committed).
- `.env.example` contains only placeholder values.

## Rate Limit & Retry (Decisions)
- Gemini Free Tier `429` errors handled with exponential backoff, max **3 retries**.
- `RATE_LIMITED` (`429`) and transient `PROVIDER_ERROR` (`502`) are `retryable: true`; `VALIDATION_ERROR`, `UNAUTHORIZED`, `FORBIDDEN`, `NOT_FOUND`, `AGENT_STEP_LIMIT`, `INTERNAL_ERROR` are `retryable: false`.

## Audit (PRD ground rules; Decisions)
- Every agent step is recorded in `agent_logs` (`thread_id`, `task_id`, `agent`, `step`, `status`, `error_code`, tokens, `latency_ms`, `cost_usd`).
- Logs kept for the **project duration**; cost recorded per step; **no budget alert**.

## Open Questions (TBD)
- Login/session mechanism and password storage.
- Exact department permission matrix for `employee`.
