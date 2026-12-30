# Business Rules

## Source
Case study PT Contoh Sejahtera (`docs/PRD.md` sections 2–4) and decisions in `docs/DECISIONS.md`.

## Document Priority
1. Incoming Letters (`letter`) — routed to `finance`, `hr`, `legal`, or `general` (Decision).
2. Invoices (`invoice`)
3. Contracts (`contract`)
4. Policies & SOPs (`policy`)
5. Meeting minutes (`minutes` — stretch goal, only if time allows)

## Invoice & Contract Rules
- Invoice fields (`vendor`, `invoice_number`, `date`, `total`, `currency`) are extracted by Reader; all arithmetic is computed deterministically by **backend Python code**, never by the LLM.
- **Zero tolerance (Decision):** any non-zero difference between `invoice_total` and `contract_limit` is flagged (`exceeds_contract = true`, `difference = invoice_total - contract_limit`).
- **Approval threshold (Decision):** payments above **IDR 10,000,000** require `finance_manager` approval (`approval_required = true`). **No extra tiers** (no director tier).

## Date Rules
- Contract expiry (`expiry_date`), payment due dates (`due_date`), and meeting task deadlines (`deadline`) are extracted by Reader.
- Days remaining / overdue days are computed by **backend Python code** against the system date.

## Human-in-the-Loop
- Every action draft (`email`, `reminder`, `task`, `routing`) stays `status = "pending"` and requires explicit confirmation via `POST /confirm/{draft_id}`.
- Zero final actions without user confirmation (PRD metric target: `0`).

## Roles (Decision)
- `admin`: Can upload documents, view letters/minutes, view invoices/contracts, ask about policies, and confirm regular drafts (reply, task, reminder, routing). View logs and costs.
- `finance_manager`: Can view invoices/contracts, ask about policies, and approve payments above IDR 10,000,000.
- `employee`: Can only ask about policies and SOPs.

## Permission Matrix

| Permission | admin | finance_manager | employee |
|---|---|---|---|
| Ask about policies and SOPs | yes | yes | yes |
| Upload documents | yes | no | no |
| View letters and meeting minutes | yes | no | no |
| View invoices and contracts | yes | yes | no |
| Confirm regular drafts (reply, task, reminder, routing) | yes | no | no |
| Approve payments above IDR 10,000,000 | no | yes | no |
| View logs and costs | yes | no | no |

## Unknowns / TBD
- Employee document visibility scope.
- Department routing map (which letter type routes to `finance`, `hr`, `legal`, `general`).
