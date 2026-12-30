# GitHub Issues & Project Workflow

Project uses GitHub Issues + GitHub Projects (Kanban board) to track the 20-day sprint.

## Repository
- Monorepo: `/backend` (FastAPI) and `/frontend` (React + Vite).
- Issue templates available in `.github/ISSUE_TEMPLATE/`.

## Project Board Columns
1. **Backlog** — all tasks from `docs/TASKS.md`
2. **To Do** — selected for current phase
3. **In Progress**
4. **Review** — needs pair review
5. **Done**

## Milestones
Create these 6 milestones in GitHub:
1. `Phase 1: Design & Samples` (Days 1-2)
2. `Phase 2: Coordinator/Search + Reader/DB` (Days 3-7)
3. `Phase 3: Checker + Action/UI` (Days 8-12)
4. `Phase 4: E2E + Security + Logging` (Days 13-14)
5. `Phase 5: Testing & Comparison` (Days 15-17)
6. `Phase 6: Fixes, Docs & Demo` (Days 18-20)

## Suggested Initial Issues
Use the Task issue template for each item:

### Intern 1 (AI & Knowledge)
- Implement LangGraph Coordinator state machine
- Implement Search agent with pgvector retrieval
- Implement source citation format
- Implement Checker agent verification rules
- Build 50 test requests and scoring script
- Build single-agent baseline for comparison

### Intern 2 (System & Integration)
- Set up PostgreSQL + pgvector schema
- Implement upload API + file storage
- Implement Reader agent (digital PDF + vision OCR)
- Implement Action agent draft generation
- Build React pages (Upload, Chat, Confirmation)
- Implement access control and logging

### Shared
- Create first 20 synthetic sample files (Day 1-2)
- Finalize message contracts schema
- End-to-end invoice flow test
- Final report and demo presentation

## Quick Setup with GitHub CLI
```bash
# after creating the GitHub repo and adding remote
gh issue create --title "[TASK] Implement Coordinator" --body "..." --label "task" --assignee <username>
```
