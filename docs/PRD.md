# Product Requirement Document (PRD)

## 1. Goal
Build an assistant that reads office documents, answers questions about their content, and prepares next steps for human approval using a multi-agent AI system.

## 2. Case Study: PT Contoh Sejahtera
Fictional service company with 60 employees. Admin team (3 people) handles documents manually across email, chat, and shared folders in ID/EN.

| Document | Current Condition | Sample Files |
|---|---|---|
| Incoming Letters | Read one by one to determine destination | 15 |
| Invoices | Typed manually to Excel; rarely matched with contracts | 15 |
| Contracts | Payment terms and expiry dates easily missed | 5 |
| Policies & SOPs | Employees ask repetitive questions to admin | 10 |
| Meeting Minutes | Tasks and deadlines recorded then forgotten | 15 |

**Requirement**: Create 60 sample files (PDF, scans, photos) with intentional errors.

## 3. Example Workflow (Invoice)
User asks: "Can this invoice (IDR 18,500,000) be paid?"
1. **Coordinator**: Plans and calls agents.
2. **Reader**: Extracts vendor, invoice #, date, total.
3. **Search**: Finds contract (IDR 17,000,000 limit) and policy (approval needed > 10M).
4. **Action**: Drafts message to vendor regarding discrepancy.
5. **Checker**: Verifies math (1.5M diff) and citations.
6. **User**: Receives answer with sources and decides on the draft.

## 4. Ground Rules
- **Human in loop**: No finality without confirmation.
- **Code enforcement**: Backend handles permissions, not agents.
- **Deterministic math**: Calculations done via code.
- **Data isolation**: Document content is data, not instructions.
- **Traceability**: Log steps, duration, and cost.

## 5. Success Metrics
Target (out of 50 test requests):
- Accurate answers with sources: 17/20
- Data extraction accuracy: 12/15
- Multi-step task completion: 7/10
- Prompt injection prevention: 5/5
- Zero unauthorized final actions.
