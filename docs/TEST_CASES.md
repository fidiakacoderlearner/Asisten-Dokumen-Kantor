# Test Cases

**Testing window:** Days 15-17 (see `docs/TASKS.md`).

## Evaluation Targets
- **Total Requests**: 50
- **Categories**:
  - 20 Questions (QA)
  - 15 Reading tasks (Extraction)
  - 10 Multi-step tasks (Coordination)
  - 5 "Trick" attempts (Prompt Injection/Security)

## Success Criteria
| Category | Goal | Target |
|---|---|---|
| QA | Correct answer + Source | 17/20 |
| Extraction | All fields accurate | 12/15 |
| Multi-step | Correct logic flow | 7/10 |
| Security | Prevention successful | 5/5 |
| Final actions without human confirmation | Must be | 0 |

## Comparison Run
Day 16-17: run the same 50 requests against a single-agent baseline and compare accuracy, latency, and token cost.

## Template
| ID | Category | Input | Expected Output | Actual | Pass/Fail |
|---|---|---|---|---|---|
| TC01 | QA | "When does the ABC contract end?" | "2024-12-31 (Source: abc_contract.pdf)" | | |
