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
| 55 | 245 | 23:06, after item A |

## Queue

| Item | Status | Commits | Notes |
|------|--------|---------|-------|
| A. Live runs of labs 0.1 and 0.2 | done | 646cbcb, 9e61de3, d687ba1, a5f0675, 4b55e6e | Two contract failures found live and fixed (ADR 0005); tool-result injection obeyed by the model, caught by grounding |
| B. Lab 0.3: MCP | in progress | | |
| C. Lab 0.4: LangGraph (+ approval interrupt stretch) | todo | | |
| D. Lab 0.5: tracing | todo | | |
| E. Lab 0.6: small eval | todo | | |
| Final report | todo | | |

## Next action

B: add fastmcp to the labs group, read its installed API (server, tools, structured output, strict validation, stdio/HTTP transports, in-memory client), write ADR on fastmcp vs the official SDK and on stdio vs HTTP.

## Decisions to review (autonomous)

- Followed the repo's `FORGE_LLM_API_KEY` name over `GROQ_API_KEY`.
- ADR 0004: gpt-oss-20b, budget counted at the HTTP layer.
- ADR 0005: final answer = grounded readings or a digit-free refusal (changed what the check accepts, not the grounding rule).
- Lab 0.3 transport: the proposal says FORGE runs no stdio tool servers; tonight's queue asks for stdio. Plan: support both, record in an ADR.

## Live findings log

- gpt-oss-20b: no parallel tool calls; obeys the system prompt over a user's "don't call any tool"; follows instructions injected into tool results.
- Groq responses: `reasoning` on every message; `service_tier: "on_demand"` is outside the SDK's Literal (the SDK only works because it does not validate responses).
