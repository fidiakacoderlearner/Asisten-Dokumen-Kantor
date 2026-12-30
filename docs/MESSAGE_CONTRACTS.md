# Message Contracts (Draft)

Standard JSON format for inter-agent communication.

## Base Schema
```json
{
  "agent": "string",
  "task_id": "uuid",
  "status": "success | error",
  "payload": {},
  "metadata": {
    "tokens": 0,
    "latency_ms": 0
  }
}
```

## Reader Output Example
```json
{
  "document_type": "invoice",
  "fields": {
    "vendor": "PT XYZ",
    "total": 18500000,
    "currency": "IDR"
  }
}
```

## TBD
- Error code standardization.
- Multi-file batch schema.
