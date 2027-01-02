# Database Design

**Stack:** PostgreSQL + `pgvector` (unified metadata + vector storage).

> **Note:** Table/column design is a **Proposal** derived from `docs/PRD.md`, `docs/DECISIONS.md`, `docs/API.md`, and `docs/MESSAGE_CONTRACTS.md`. Unsettled values are marked **TBD**.

## Core Tables

**users**
- `id` uuid PK
- `username` text unique
- `password_hash` text
- `role` text (`admin | finance_manager | employee`)
- `created_at` timestamptz

**documents** (Proposal)
- `id` uuid PK (referenced as `document_id` across API/contracts)
- `filename` text
- `file_type` text (`pdf | scan | photo`)
- `category` text (`letter | invoice | contract | policy | minutes`)
- `language` text (`id | en`)
- `status` text (`queued | processing | parsed | error`)
- `uploaded_by` uuid FK -> `users(id)`
- `uploaded_at` timestamptz
- `file_path` text
- `metadata` jsonb — TBD

**document_chunks** (Proposal, for RAG)
- `id` uuid PK
- `document_id` uuid FK -> `documents(id)`
- `chunk_index` int
- `text` text
- `embedding` vector(768) — dimension 768 fixed per `docs/DECISIONS.md`
- `page` int — nullable
- `source_snippet` text

**extracted_fields** (Proposal)
- `id` uuid PK
- `document_id` uuid FK -> `documents(id)`
- `field_name` text (Invoice: `vendor`, `invoice_number`, `date`, `due_date`, `subtotal`, `tax`, `total`, `currency`, `contract_number`; Contract: `contract_number`, `contract_limit`, `contract_value`, `expiry_date`; Letter: `letter_number`, `date`, `subject`, `sender`, `recipient`, `reference_number`, `person_name`, `leave_days`, `start_date`, `end_date`, `renewal_period`, `decision_deadline`, `event_date`, `new_delivery_date`; Policy: `title`, `effective_date`, `retention_period`, `approval_threshold`, `tolerance`)
- `value` text
- `confidence` float
- `source_page` int — nullable

**threads** (Proposal, chat sessions)
- `id` uuid PK (referenced as `thread_id` across API/contracts)
- `user_id` uuid FK -> `users(id)`
- `created_at` timestamptz

**messages** (Proposal)
- `id` uuid PK (referenced as `message_id`)
- `thread_id` uuid FK -> `threads(id)`
- `role` text (`user | assistant | agent`)
- `content` text
- `sources` jsonb (`[{ document_id, file, page, snippet }]`)
- `created_at` timestamptz

**action_drafts** (Proposal)
- `id` uuid PK (referenced as `draft_id` across API/contracts)
- `thread_id` uuid FK -> `threads(id)`
- `document_id` uuid FK -> `documents(id)` — nullable
- `draft_type` text (`email | reminder | task | routing`)
- `department` text (`finance | hr | legal | general`) — nullable
- `recipient` text — nullable
- `preview` text
- `content` text
- `status` text (`pending | approved | rejected`)
- `approved_by` uuid FK -> `users(id)` — nullable
- `approved_at` timestamptz — nullable

**agent_logs** (required by PRD ground rules; schema is Proposal)
- `id` uuid PK
- `thread_id` uuid FK -> `threads(id)`
- `task_id` uuid
- `agent` text (`coordinator | reader | search | action | checker`)
- `step` int (max 10 per `docs/DECISIONS.md`)
- `status` text (`success | error`)
- `error_code` text — nullable (enum in `docs/API.md`)
- `prompt_tokens` int
- `completion_tokens` int
- `latency_ms` int
- `cost_usd` float
- `created_at` timestamptz
- Retention: project duration; record cost; no budget alert (`docs/DECISIONS.md`).

## Relationships
- `users` 1:N `documents`, `threads`, `action_drafts` (approved_by)
- `documents` 1:N `document_chunks`
- `documents` 1:N `extracted_fields`
- `documents` 1:N `action_drafts`
- `threads` 1:N `messages`
- `threads` 1:N `action_drafts`
- `threads` 1:N `agent_logs`

## Access Control
- Enforced strictly in FastAPI backend queries (never by LLM agents).
- 3 roles per `docs/DECISIONS.md`:
  - `admin`: full access except for approving payments above IDR 10,000,000.
  - `finance_manager`: access to policies, invoices, and contracts; sole approver for payments above IDR 10,000,000.
  - `employee`: access limited to policies and SOPs.

## Open Questions (TBD)
- Exact Gemini Embedding model ID.
- Similarity threshold and OCR fallback threshold (decide after testing).
- Multi-file batch request/response schema.
