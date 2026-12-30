# Database Design

**Stack:** PostgreSQL + `pgvector` (unified metadata + vector storage).

> **Note:** Specific table/column design below is a **Proposal** derived from `docs/PRD.md` requirements and `docs/DECISIONS.md` stack choices. Unsettled values are marked **TBD**.

## Core Tables

**documents** (Proposal)
- `id` uuid PK (referenced as `document_id` across API/contracts)
- `filename` text
- `file_type` text (`pdf | scan | photo`)
- `category` text (`letter | invoice | contract | policy | minutes`)
- `language` text (`id | en`)
- `status` text (`queued | processing | parsed | error`)
- `uploaded_by` text
- `uploaded_at` timestamptz
- `file_path` text
- `metadata` jsonb — TBD

**document_chunks** (Proposal, for RAG)
- `id` uuid PK
- `document_id` uuid FK -> `documents(id)`
- `chunk_index` int
- `text` text
- `embedding` vector(768) — Proposal / TBD dimension per Gemini Embedding model
- `page` int — nullable
- `source_snippet` text

**extracted_fields** (Proposal)
- `id` uuid PK
- `document_id` uuid FK -> `documents(id)`
- `field_name` text (`vendor`, `invoice_number`, `date`, `total`, `currency`, `expiry_date`, `due_date`, `department`, `deadline`)
- `value` text
- `confidence` float — Proposal / TBD
- `source_page` int — nullable

**threads** (Proposal, chat sessions)
- `id` uuid PK (referenced as `thread_id` across API/contracts)
- `user_id` text
- `created_at` timestamptz

**messages** (Proposal)
- `id` uuid PK (referenced as `message_id`)
- `thread_id` uuid FK -> `threads(id)`
- `role` text (`user | assistant | agent`)
- `content` text
- `sources` jsonb (`[{ document_id, file, page, snippet }]`) — Proposal
- `created_at` timestamptz

**action_drafts** (Proposal)
- `id` uuid PK (referenced as `draft_id` across API/contracts)
- `thread_id` uuid FK -> `threads(id)`
- `document_id` uuid FK -> `documents(id)` — nullable
- `draft_type` text (`email | reminder | task | routing`)
- `department` text — nullable
- `recipient` text — nullable
- `preview` text
- `content` text
- `status` text (`pending | approved | rejected`)
- `approved_by` text — nullable
- `approved_at` timestamptz — nullable

**agent_logs** (required by PRD ground rules; schema is Proposal)
- `id` uuid PK
- `thread_id` uuid FK -> `threads(id)`
- `task_id` uuid
- `agent` text (`coordinator | reader | search | action | checker`)
- `step` int
- `status` text (`success | error`)
- `prompt_tokens` int
- `completion_tokens` int
- `latency_ms` int
- `cost_usd` float — TBD
- `created_at` timestamptz

## Relationships
- `documents` 1:N `document_chunks`
- `documents` 1:N `extracted_fields`
- `documents` 1:N `action_drafts`
- `threads` 1:N `messages`
- `threads` 1:N `action_drafts`
- `threads` 1:N `agent_logs`

## Access Control
- Enforced strictly in FastAPI backend queries (never by LLM agents).
- Row-level / department filtering — **Proposal / TBD**.

## Open Questions (TBD)
- Exact `vector` dimension for Gemini Embedding.
- Chunk size and overlap.
- User/identity table vs external auth provider.
