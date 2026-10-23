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
| 205 | 95 | 23:44, after item E (live eval 123 + subset re-run 8) |

## Queue

| Item | Status | Commits | Notes |
|------|--------|---------|-------|
| A. Live runs of labs 0.1 and 0.2 | done | 646cbcb, 9e61de3, d687ba1, a5f0675, 4b55e6e | Two contract failures found live and fixed (ADR 0005); tool-result injection obeyed by the model, caught by grounding |
| B. Lab 0.3: MCP | done | b6a4b67, beaf000, 76d18d3, 6024f21, 17cb61e | stdio and HTTP both run live; tool-poisoning break-it led to tool pinning (ADR 0008) |
| C. Lab 0.4: LangGraph (+ approval interrupt stretch) | done, stretch included | c4df7e0, 4596052, a40d379 | live question + live approved setpoint; stale-state break-it refused by compare-and-set |
| D. Lab 0.5: tracing | done | 6f51180, 77eee7b, fffff08 | live trace kept as fixture; collector-down break-it fails open; Windows CRLF bug in JSONL exporter found and fixed |
| E. Lab 0.6: small eval | done | c90e4c6, dcc44b0, 8c83432, e7ee135, 9bbd57d, 8c0865c, e95b4bb | live k=3: 46/48 (results file at dcc44b0); found Groq 400 tool_use_failed (fixed, ADR 0013) and a unit slip (model weakness, reported) |
| Final report | in progress | | |

## Next action

Harden docs (labs README run commands), then final verification run (tests, lint, offline eval, one live demo) and the final report in docs/reports/overnight-2026-10-23.md.

## Decisions to review (autonomous)

- Followed the repo's `FORGE_LLM_API_KEY` name over `GROQ_API_KEY`.
- ADR 0004: gpt-oss-20b, budget counted at the HTTP layer.
- ADR 0005: final answer = grounded readings or a digit-free refusal (changed what the check accepts, not the grounding rule).
- ADR 0006: standalone FastMCP 4, strict validation on the server, result validated on the client.
- ADR 0007: stdio default + HTTP kept (proposal says FORGE itself runs no stdio servers).
- ADR 0008: tool pinning by hash; canonical JSON close to but not exactly RFC 8785.
- ADR 0009: lab 0.4 graph: raw SDK in nodes, plain-data state, budgets in state, schema+grounding in one node.
- ADR 0010: approval tokens HMAC-signed, single attempt, 300 s TTL, payload hash + plant_state_version, verified by the plant.
- ADR 0011: OTel API in the graph, SDK in the lab; GenAI semconv 0.66b1 (incubating, pinned); no prompt content in spans; Phoenix deferred.
- ADR 0012: eval design: outcome scoring, pass@1/pass^k, committed results files, live k=3 (budget).
- ADR 0013: Groq 400 tool_use_failed is a repairable model error; every other 400 still raises.

## Live findings log

- gpt-oss-20b: follows a poisoned tool *description* persistently (3 of 3 repair attempts), unlike a poisoned result (fixed by 1 repair).
- gpt-oss-20b: no parallel tool calls; obeys the system prompt over a user's "don't call any tool"; follows instructions injected into tool results.
- gpt-oss-20b: occasionally emits its final answer as a call to a nonexistent tool `json` (Groq 400 tool_use_failed); sometimes treats 7200 milliseconds as 7200 s.
- Groq responses: `reasoning` on every message; `service_tier: "on_demand"` is outside the SDK's Literal (the SDK only works because it does not validate responses).
