# API Reference

**Base path:** `/api/v1`

> **Note:** Endpoint paths and JSON shapes are a **Proposal** supporting `docs/PRD.md` and `docs/UI_FLOW.md`. Decisions from `docs/DECISIONS.md` are marked as such; unsettled details are **TBD**.

## Endpoints (Proposal)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/auth/login` | Login with username/password. Returns JWT. Roles: `admin`, `finance_manager`, `employee`. |
| `POST` | `/upload` | Upload a document (`multipart/form-data`). Only `admin`. |
| `GET` | `/documents/{document_id}` | Get document metadata. Subject to role access. |
| `POST` | `/chat` | Send a message. Returns answer and sources from allowed documents. |
| `POST` | `/confirm/{draft_id}` | Approve or reject a draft. `admin` for regular drafts, `finance_manager` for payments > 10M. |
| `GET` | `/logs` | Get `agent_logs`. Only `admin`. |

## Request / Response Shapes

**POST /auth/login**
```json
Request:  { "username": "string", "password": "string" }
Response: { "access_token": "jwt_string", "token_type": "bearer", "role": "admin | finance_manager | employee" }
```
Seeded demo accounts only. No registration.

**POST /upload**
- Request (`multipart/form-data`): `file`, `category` (`letter | invoice | contract | policy | minutes`), `language` (`id | en`)
- Response:
```json
{ "document_id": "uuid", "status": "queued" }
```

**GET /documents/{document_id}**
```json
{
  "document_id": "uuid",
  "filename": "string",
  "file_type": "pdf | scan | photo",
  "category": "letter | invoice | contract | policy | minutes",
  "language": "id | en",
  "status": "queued | processing | parsed | error",
  "extracted_fields": [
    { "field_name": "string", "value": "string", "source_page": 1 }
  ]
}
```

**POST /chat**
- Request:
```json
{ "thread_id": "uuid?", "message": "string", "document_ids": ["uuid"] }
```
- Response:
```json
{
  "thread_id": "uuid",
  "message_id": "uuid",
  "answer": "string (Indonesian)",
  "sources": [
    { "document_id": "uuid", "file": "string", "page": 1, "snippet": "string" }
  ],
  "drafts": [
    {
      "draft_id": "uuid",
      "draft_type": "email | reminder | task | routing",
      "department": "finance | hr | legal | general",
      "preview": "string",
      "content": "string",
      "status": "pending",
      "requires_confirmation": true
    }
  ]
}
```

**POST /confirm/{draft_id}**
- Request:
```json
{ "decision": "approve | reject", "note": "string?" }
```
- Response:
```json
{ "draft_id": "uuid", "status": "approved | rejected" }
```
- Note: Backend verifies role permission (e.g., `finance_manager` required to approve payments above IDR 10,000,000, per Decision), then executes any approved side effect only after `"approve"`. Agents never call this endpoint.

## Access Control & Math Enforcement
- Backend enforces role + department permissions on every endpoint (`FORBIDDEN` / `403`).
- All totals, differences, and date calculations are executed in backend Python code before constructing responses or passing `code_calculations` to agents.
- Zero tolerance: any non-zero invoice–contract difference is flagged (`exceeds_contract = true`) in code.

## Errors (Proposal enum; HTTP codes)
| HTTP | `error_code` | Meaning |
|---|---|---|
| 400 | `VALIDATION_ERROR` | Bad file, missing or invalid fields. |
| 401 | `UNAUTHORIZED` | Not logged in / invalid session — mechanism **TBD**. |
| 403 | `FORBIDDEN` | Backend role/department access check failed. |
| 404 | `NOT_FOUND` | Document, thread, or draft not found. |
| 429 | `RATE_LIMITED` | Rate limited — retry after `Retry-After` (max 3 retries, Decision). |
| 422 | `AGENT_STEP_LIMIT` | Max 10 agent steps reached (Decision). |
| 502 | `PROVIDER_ERROR` | Upstream Gemini API failure after retries. |
| 500 | `INTERNAL_ERROR` | Unhandled internal error. |

Error body:
```json
{ "error_code": "VALIDATION_ERROR", "error": "string", "retryable": false, "message_id": "uuid" }
```
Retryable: `RATE_LIMITED` (`429`) and transient `PROVIDER_ERROR` (`502`) network errors. Non-retryable: `400`, `401`, `403`, `404`, `422`, `500`.

## Open Questions (TBD)
- Login/session mechanism and password storage.
- Rate limit per user/IP.
- Maximum upload file size and allowed MIME types.
- Multi-file batch schema.
