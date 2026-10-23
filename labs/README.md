# labs/: Phase 0, agent fundamentals

Small, throwaway labs that build the agent concepts FORGE depends on, one at a time, before any FORGE code. Kept for reference; not shipped.

| Lab | Topic | What it covers | Status |
|-----|-------|----------------|--------|
| [0.1](lab01_agent_loop/) | Raw agent loop | Provider SDK only, one toy tool (`tank_temperature(t)` from a lumped thermal model), tool-call → tool-result loop, stop conditions, max-steps guard | done; run live on gpt-oss-20b 2026-10-23 (explain-back pending) |
| [0.2](lab02_structured_output/) | Structured output | Pydantic models for tool arguments and the final answer, repair loop on validation errors, repair and step budgets, clean stop on rate limits ([ADR 0003](../docs/adr/0003-validate-model-output-at-the-boundary.md)) | done; run live 2026-10-23, contract amended by ADR 0005 (explain-back pending) |
| [0.3](lab03_mcp/) | MCP | Same tool as a FastMCP server (stdio and Streamable HTTP); the loop becomes an MCP client; tool pinning by hash | done 2026-10-23, run live (explain-back pending) |
| [0.4](lab04_langgraph/) | LangGraph | Same agent with typed state, conditional edges, a checkpointer and an `interrupt` for approval bound to the payload hash | done 2026-10-23, run live (explain-back pending) |
| [0.5](lab05_tracing/) | Tracing | 0.4's graph traced through the OpenTelemetry API with GenAI conventions; JSONL and in-memory exporters (Phoenix deferred) | done 2026-10-23, run live (explain-back pending) |
| 0.6 | Tiny eval | Ten questions with known answers, pass rate over 5 runs (pass^k) | not started |

**Gate:** draw the agent loop from memory and explain what LangGraph adds over lab 0.1.
