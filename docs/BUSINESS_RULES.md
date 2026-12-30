# Business Rules

## Source
Case study PT Contoh Sejahtera (`docs/PRD.md` sections 2–4) and 20-day priority decision (`docs/DECISIONS.md`).

## Document Priority
1. Incoming Letters (`letter`)
2. Invoices (`invoice`)
3. Contracts (`contract`)
4. Policies & SOPs (`policy`)
5. Meeting minutes (`minutes` — stretch goal, only if time allows)

## Invoice & Contract Rules
- Invoice fields (`vendor`, `invoice_number`, `date`, `total`, `currency`) are extracted by Reader; all arithmetic is computed deterministically by **backend Python code**, never by the LLM.
- If invoice `total` exceeds contract limit, backend code computes `difference = invoice_total - contract_limit` and flags `exceeds_contract = true` (PRD section 3).
- Payments above **IDR 10,000,000** require finance manager approval (`approval_required = true`, per PRD section 3 example).
- **Proposal / TBD:** Additional approval tier above finance manager (e.g., director approval threshold) — not in PRD.

## Date Rules
- Contract expiry (`expiry_date`), payment due dates (`due_date`), and meeting task deadlines (`deadline`) are extracted by Reader.
- Days remaining / overdue days are computed by **backend Python code** against the system date.

## Human-in-the-Loop
- Every action draft (`email`, `reminder`, `task`, `routing`) stays `status = "pending"` and requires explicit confirmation via `POST /confirm/{draft_id}`.
- Zero final actions without user confirmation (PRD metric target: `0`).

## Unknowns / TBD
- **Proposal / TBD:** Exact tolerance for invoice vs. contract mismatch (0% or configurable?).
- **Proposal / TBD:** Additional approval tiers beyond IDR 10,000,000.
- **TBD:** Department routing map (which incoming letter type routes to which department).
