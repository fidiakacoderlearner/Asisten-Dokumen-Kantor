# Contributing

Office Document Assistant (Asisten Dokumen Kantor) — multi-agent AI for office documents.

## Branching
- `feature/<short-name>` — new agent feature, UI page, or API endpoint.
- `fix/<short-name>` — bug fix.
- `docs/<short-name>` — documentation only.
- `chore/<short-name>` — dependency, config, or sample data updates.

Create branches from `main`. Merge via Pull Request only.

## Commits
Use conventional commits, lowercase:

```
feat(coordinator): add multi-step planning state machine
fix(reader): handle unreadable scan via OCR fallback
docs(api): document POST /chat response schema
```

Prefixes: `feat`, `fix`, `docs`, `chore`, `refactor`, `test`, `build`, `ci`, `perf`, `revert`.

## Review Rules
- Every PR needs at least one approval from the other intern before merge.
- CI checks and unit tests must pass.
- Add or update tests for changed behavior.
- Update docs/PRD.md, docs/AGENT_SPECS.md, or docs/MESSAGE_CONTRACTS.md when agent behavior or message format changes.
- Interns review each other's work weekly (per PRD section 6).

## Do Not
- Commit secrets, API keys, or `.env` files with real values.
- Merge directly to `main` without a PR.
- Do not use original company documents; use only synthetic samples (see `docs/PRD.md` section 2).
