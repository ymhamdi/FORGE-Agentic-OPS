# labs/: Phase 0, agent fundamentals

Small, throwaway labs that build the agent concepts FORGE depends on, one at a time, before any FORGE code. Kept for reference; not shipped.

| Lab | Topic | What it covers | Status |
|-----|-------|----------------|--------|
| [0.1](lab01_agent_loop/) | Raw agent loop | Provider SDK only, one toy tool (`tank_temperature(t)` from a lumped thermal model), tool-call → tool-result loop, stop conditions, max-steps guard | done; run live on gpt-oss-20b 2026-10-23 (explain-back pending) |
| [0.2](lab02_structured_output/) | Structured output | Pydantic models for tool arguments and the final answer, repair loop on validation errors, repair and step budgets, clean stop on rate limits ([ADR 0003](../docs/adr/0003-validate-model-output-at-the-boundary.md)) | done; run live 2026-10-23, contract amended by ADR 0005 (explain-back pending) |
| [0.3](lab03_mcp/) | MCP | Same tool as a FastMCP server (stdio and Streamable HTTP); the loop becomes an MCP client; tool pinning by hash | done 2026-10-23, run live (explain-back pending) |
| [0.4](lab04_langgraph/) | LangGraph | Same agent with typed state, conditional edges, a checkpointer and an `interrupt` for approval bound to the payload hash | done 2026-10-23, run live (explain-back pending) |
| [0.5](lab05_tracing/) | Tracing | 0.4's graph traced through the OpenTelemetry API with GenAI conventions; JSONL and in-memory exporters (Phoenix deferred) | done 2026-10-23, run live (explain-back pending) |
| [0.6](lab06_eval/) | Tiny eval | 16 cases with known answers, pass@1 and pass^k, results files with git SHA and dataset hash | done 2026-10-23, run live at k=3 (explain-back pending) |

**Gate:** draw the agent loop from memory and explain what LangGraph adds over lab 0.1.

## Running the labs

Offline (no key, no network): `uv run pytest`. Every lab is tested with scripted fake models, and the live failures found on 2026-10-23 replay from [recorded fixtures](../tests/labs/fixtures/).

Live runs need `.env` (copy `.env.example`). Every request, retries included, counts against `FORGE_LLM_REQUEST_BUDGET` in `runs/budget.json`. Delete that file to start a new budget.

| What | Command |
|------|---------|
| Labs 0.1 / 0.2 on the fixed prompt set | `uv run --env-file .env python -m labs.run_live 0.2` |
| Lab 0.2 break-it (instruction injected into a tool result) | `uv run --env-file .env python -m labs.lab02_structured_output.break_it` |
| Lab 0.3 over stdio (spawns the server) | `uv run --env-file .env python -m labs.lab03_mcp "Tank temperature after 2h?"` |
| Lab 0.3 server over HTTP, then the client | `uv run python -m labs.lab03_mcp.server --transport http`, then `... -m labs.lab03_mcp --http http://127.0.0.1:8765/mcp` |
| Lab 0.3 break-it (poisoned tool description) | `uv run --env-file .env python -m labs.lab03_mcp.break_it` |
| Re-pin the lab 0.3 tool after reviewing a change | `uv run python -m labs.lab03_mcp.pin` |
| Lab 0.4 with approval | `uv run --env-file .env python -m labs.lab04_langgraph --approve "Set the heater to 65 degC"` |
| Lab 0.4 break-it (stale approval) | `uv run --env-file .env python -m labs.lab04_langgraph.break_it` |
| Lab 0.5, one traced run | `uv run --env-file .env python -m labs.lab05_tracing "Compare 1 h and 3 h"` |
| Lab 0.6 eval, offline self-test | `uv run python -m labs.lab06_eval --offline --k 5` |
| Lab 0.6 eval, live | `uv run --env-file .env python -m labs.lab06_eval --k 5` (about 40 requests per k) |

Transcripts, traces and the budget go to `runs/` (gitignored). Eval results go to `labs/lab06_eval/results/` and are committed.
