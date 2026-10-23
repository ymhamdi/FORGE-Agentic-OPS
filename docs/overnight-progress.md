# Overnight progress: 2026-10-23

Resume from this file after a context reset. Branch: `overnight/2026-10-23`, started from `main` at `7fa9a23`.

## Baseline (22:55 +01:00)

- `uv run pytest`: 26 passed. `ruff check` and `ruff format --check`: clean.
- Tree was clean: no `wip` commit needed.
- Installed: openai 3.35.1, pydantic 2.14.1, pytest 9.1.1, httpx2 2.13.1 (the SDK's HTTP client). Not installed yet: fastmcp, mcp, langgraph, opentelemetry-*.
- Key: the repo's variable is `FORGE_LLM_API_KEY` (not `GROQ_API_KEY`); set in `.env`, which is gitignored. Presence checked only.

## Live-call budget

300 Groq HTTP requests for the night, SDK retries included. Counted by the client's request hook into `runs/budget.json`.

| Used | Left | Last update |
|------|------|-------------|
| 0 | 300 | 22:58 |

## Queue

| Item | Status | Commits | Notes |
|------|--------|---------|-------|
| A. Live runs of labs 0.1 and 0.2 | in progress | | |
| B. Lab 0.3: MCP | todo | | |
| C. Lab 0.4: LangGraph (+ approval interrupt stretch) | todo | | |
| D. Lab 0.5: tracing | todo | | |
| E. Lab 0.6: small eval | todo | | |
| Final report | todo | | |

## Next action

A: add the request counter and budget guard to the shared client, list models, pick one (ADR), run both labs on a fixed prompt set.

## Decisions to review (autonomous)

- Followed the repo's `FORGE_LLM_API_KEY` name over `GROQ_API_KEY`.
- Lab 0.3 transport: the proposal says FORGE runs no stdio tool servers; tonight's queue asks for stdio. Plan: support both, record in an ADR.
