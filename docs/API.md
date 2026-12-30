# API Reference

**Base path:** `/api/v1`

> **Note:** Endpoint paths and JSON shapes below are a **Proposal** supporting `docs/PRD.md` workflows and `docs/UI_FLOW.md`. Unsettled details are marked **TBD**.

## Endpoints (Proposal)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/upload` | Upload a document (`multipart/form-data`). Returns `document_id` and `status`. |
| `GET` | `/documents/{document_id}` | Get document metadata, extraction `status`, and `extracted_fields`. |
| `POST` | `/chat` | Send a message. Returns Indonesian `answer`, `sources`, and pending `drafts`. |
| `POST` | `/confirm/{draft_id}` | Human approval or rejection of a draft. Never auto-executed by agents. |
| `GET` | `/logs` | Get `agent_logs` for a `thread_id` (step, latency, tokens, cost). |

## Request / Response Shapes

**POST /upload**
- Request (`multipart/form-data`): `file`, `category` (`letter | invoice | contract | policy | minutes`), `language` (`id | en`)
- Response:
```json
{ "document_id": "uuid", "status": "queued" }
```

**GET /documents/{document_id}**
- Response:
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
      "department": "string?",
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
- Note: Backend executes any approved side effect (e.g., recording confirmation or triggering external delivery) only after this endpoint receives `"approve"`. Agents never call this endpoint.

## Access Control & Math Enforcement
- Backend enforces user/department permissions on every endpoint (`403` on unauthorized access).
- All totals, differences, and date calculations are executed in backend Python code before constructing responses or passing `code_calculations` to agents.

## Errors (Proposal)
| Code | Meaning |
|---|---|
| 400 | Validation error (bad file, missing fields). |
| 401 | Unauthenticated — **TBD** auth scheme. |
| 403 | Forbidden — backend access check failed. |
| 404 | Document, thread, or draft not found. |
| 429 | Rate limited — retry after `Retry-After`. |
| 500 | Internal server error. |

Error body:
```json
{ "error": "string", "retryable": true, "message_id": "uuid" }
```

## Open Questions (TBD)
- Auth provider (session cookie vs API key vs OAuth).
- Rate limit per user/IP.
- Maximum upload file size and allowed MIME types.
