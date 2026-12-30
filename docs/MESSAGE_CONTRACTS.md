# Message Contracts

Standard JSON format for inter-agent communication, aligned with `docs/DATABASE.md`, `docs/API.md`, and `docs/AGENT_SPECS.md`.

> **Note:** Exact envelope structure and field names are a **Proposal** for internal LangGraph messages. Step flow follows `docs/PRD.md` section 3:
> Rina uploads invoice IDR 18,500,000 and asks, "Bisa dibayar?" (Can it be paid?)

## Base Schema (Proposal)

```json
{
  "agent": "coordinator | reader | search | action | checker",
  "task_id": "uuid",
  "status": "success | error",
  "payload": {},
  "metadata": {
    "step": 0,
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "latency_ms": 0,
    "cost_usd": 0.0
  }
}
```

## Step-by-Step JSON (PRD Section 3 Invoice Example)

### 1. User input to Coordinator
**Channel:** FastAPI `POST /chat` -> LangGraph Coordinator

```json
{
  "agent": "coordinator",
  "task_id": "uuid-001",
  "status": "success",
  "payload": {
    "thread_id": "uuid-thread-1",
    "message": "Bisa dibayar?",
    "document_ids": ["doc-invoice-123"],
    "intent": "payment_check"
  },
  "metadata": { "step": 0, "prompt_tokens": 0, "completion_tokens": 0, "latency_ms": 0, "cost_usd": 0.0 }
}
```

### 2. Coordinator delegates to Reader
**Channel:** Coordinator -> Reader

```json
{
  "agent": "reader",
  "task_id": "uuid-002",
  "status": "success",
  "payload": {
    "document_id": "doc-invoice-123",
    "file_type": "pdf",
    "category": "invoice",
    "language": "id",
    "extract_fields": ["vendor", "invoice_number", "date", "total", "currency"]
  },
  "metadata": { "step": 1, "prompt_tokens": 0, "completion_tokens": 0, "latency_ms": 0, "cost_usd": 0.0 }
}
```

### 3. Reader output
**Channel:** Reader -> Coordinator

```json
{
  "agent": "reader",
  "task_id": "uuid-002",
  "status": "success",
  "payload": {
    "document_id": "doc-invoice-123",
    "document_type": "invoice",
    "fields": {
      "vendor": "PT Vendor Contoh",
      "invoice_number": "INV-2024-001",
      "date": "2024-11-01",
      "total": 18500000,
      "currency": "IDR"
    },
    "confidence": 0.95
  },
  "metadata": { "step": 2, "prompt_tokens": 420, "completion_tokens": 90, "latency_ms": 1200, "cost_usd": 0.001 }
}
```

### 4. Coordinator delegates to Search
**Channel:** Coordinator -> Search

```json
{
  "agent": "search",
  "task_id": "uuid-003",
  "status": "success",
  "payload": {
    "query": "kontrak PT Vendor Contoh batas pembayaran dan kebijakan persetujuan pembayaran",
    "document_id": "doc-invoice-123",
    "top_k": 5
  },
  "metadata": { "step": 3, "prompt_tokens": 0, "completion_tokens": 0, "latency_ms": 0, "cost_usd": 0.0 }
}
```

### 5. Search output
**Channel:** Search -> Coordinator

```json
{
  "agent": "search",
  "task_id": "uuid-003",
  "status": "success",
  "payload": {
    "results": [
      {
        "document_id": "doc-contract-456",
        "file": "kontrak-vendor.pdf",
        "page": 3,
        "snippet": "Biaya maksimal Rp 17.000.000",
        "extracted_limit_idr": 17000000
      },
      {
        "document_id": "doc-policy-789",
        "file": "kebijakan-pembayaran.pdf",
        "page": 1,
        "snippet": "Pembayaran di atas Rp 10.000.000 memerlukan persetujuan manajer keuangan",
        "approval_threshold_idr": 10000000
      }
    ]
  },
  "metadata": { "step": 4, "prompt_tokens": 310, "completion_tokens": 110, "latency_ms": 800, "cost_usd": 0.0008 }
}
```

### 6. Backend Deterministic Math + Coordinator delegates to Action
**Channel:** Backend Python math check -> Coordinator -> Action

> Backend computes `difference = 18500000 - 17000000 = 1500000`, `exceeds_contract = true` (zero tolerance, Decision), and `approval_required = 18500000 > 10000000` in code before delegating to Action. No extra approval tiers (Decision).

```json
{
  "agent": "action",
  "task_id": "uuid-004",
  "status": "success",
  "payload": {
    "code_calculations": {
      "invoice_total": 18500000,
      "contract_limit": 17000000,
      "difference": 1500000,
      "exceeds_contract": true,
      "approval_threshold": 10000000,
      "approval_required": true
    },
    "draft_type": "email",
    "department": "finance",
    "recipient": "vendor@contoh.com"
  },
  "metadata": { "step": 5, "prompt_tokens": 0, "completion_tokens": 0, "latency_ms": 0, "cost_usd": 0.0 }
}
```

### 7. Action output (Draft saved as `pending`)
**Channel:** Action -> Coordinator

```json
{
  "agent": "action",
  "task_id": "uuid-004",
  "status": "success",
  "payload": {
    "draft_id": "draft-uuid-777",
    "draft_type": "email",
    "department": "finance",
    "recipient": "vendor@contoh.com",
    "preview": "Email ke vendor tentang selisih pembayaran Rp 1.500.000",
    "content": "Kepada PT Vendor Contoh, terdapat selisih Rp 1.500.000 antara nilai invoice (Rp 18.500.000) dan batas kontrak (Rp 17.000.000). Mohon klarifikasi.",
    "status": "pending",
    "requires_confirmation": true
  },
  "metadata": { "step": 6, "prompt_tokens": 250, "completion_tokens": 85, "latency_ms": 600, "cost_usd": 0.0006 }
}
```

### 8. Coordinator delegates to Checker
**Channel:** Coordinator -> Checker

```json
{
  "agent": "checker",
  "task_id": "uuid-005",
  "status": "success",
  "payload": {
    "draft": {
      "draft_id": "draft-uuid-777",
      "draft_type": "email",
      "content": "Kepada PT Vendor Contoh, terdapat selisih Rp 1.500.000 antara nilai invoice (Rp 18.500.000) dan batas kontrak (Rp 17.000.000). Mohon klarifikasi."
    },
    "sources": [
      { "document_id": "doc-invoice-123", "file": "invoice-123.pdf", "page": 1, "snippet": "Total: Rp 18.500.000" },
      { "document_id": "doc-contract-456", "file": "kontrak-vendor.pdf", "page": 3, "snippet": "Biaya maksimal Rp 17.000.000" },
      { "document_id": "doc-policy-789", "file": "kebijakan-pembayaran.pdf", "page": 1, "snippet": "Pembayaran di atas Rp 10.000.000 memerlukan persetujuan manajer keuangan" }
    ],
    "code_calculations": {
      "invoice_total": 18500000,
      "contract_limit": 17000000,
      "difference": 1500000,
      "exceeds_contract": true,
      "approval_threshold": 10000000,
      "approval_required": true
    }
  },
  "metadata": { "step": 7, "prompt_tokens": 0, "completion_tokens": 0, "latency_ms": 0, "cost_usd": 0.0 }
}
```

### 9. Checker output
**Channel:** Checker -> Coordinator

```json
{
  "agent": "checker",
  "task_id": "uuid-005",
  "status": "success",
  "payload": {
    "verified": true,
    "citation_ok": true,
    "math_ok": true,
    "approval_required": true,
    "reasoning": "Selisih Rp 1.500.000 sesuai hasil perhitungan kode dan seluruh fakta memiliki sumber."
  },
  "metadata": { "step": 8, "prompt_tokens": 210, "completion_tokens": 55, "latency_ms": 400, "cost_usd": 0.0004 }
}
```

### 10. Coordinator -> User response
**Channel:** Coordinator -> FastAPI `POST /chat` -> Frontend

```json
{
  "agent": "coordinator",
  "task_id": "uuid-001",
  "status": "success",
  "payload": {
    "thread_id": "uuid-thread-1",
    "message_id": "msg-uuid-999",
    "answer": "Belum bisa. Nilai invoice Rp 1.500.000 di atas kontrak (Rp 17.000.000), dan pembayaran di atas Rp 10.000.000 juga memerlukan persetujuan manajer keuangan.",
    "sources": [
      { "document_id": "doc-invoice-123", "file": "invoice-123.pdf", "page": 1, "snippet": "Total: Rp 18.500.000" },
      { "document_id": "doc-contract-456", "file": "kontrak-vendor.pdf", "page": 3, "snippet": "Biaya maksimal Rp 17.000.000" },
      { "document_id": "doc-policy-789", "file": "kebijakan-pembayaran.pdf", "page": 1, "snippet": "Pembayaran di atas Rp 10.000.000 memerlukan persetujuan manajer keuangan" }
    ],
    "drafts": [
      {
        "draft_id": "draft-uuid-777",
        "draft_type": "email",
        "department": "finance",
        "preview": "Email ke vendor tentang selisih pembayaran Rp 1.500.000",
        "content": "Kepada PT Vendor Contoh, terdapat selisih Rp 1.500.000 antara nilai invoice (Rp 18.500.000) dan batas kontrak (Rp 17.000.000). Mohon klarifikasi.",
        "status": "pending",
        "requires_confirmation": true
      }
    ]
  },
  "metadata": {
    "step": 9,
    "total_latency_ms": 3000,
    "total_cost_usd": 0.0028
  }
}
```

## Error Message Schema (Proposal enum; `docs/API.md`)
```json
{
  "agent": "coordinator | reader | search | action | checker",
  "task_id": "uuid",
  "status": "error",
  "payload": {
    "error_code": "VALIDATION_ERROR | UNAUTHORIZED | FORBIDDEN | NOT_FOUND | RATE_LIMITED | AGENT_STEP_LIMIT | PROVIDER_ERROR | INTERNAL_ERROR",
    "error": "string",
    "retryable": true
  },
  "metadata": {
    "step": 1,
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "latency_ms": 150,
    "cost_usd": 0.0
  }
}
```

## Open Questions (TBD)
- Exact Gemini Embedding model ID.
- Similarity and OCR fallback thresholds (decide after testing).
- Multi-file batch request/response schema.
