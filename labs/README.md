# labs/: Phase 0, agent fundamentals

Small, throwaway labs that build the agent concepts FORGE depends on, one at a time, before any FORGE code. Kept for reference; not shipped.

| Lab | Topic | What it covers | Status |
|-----|-------|----------------|--------|
| [0.1](lab01_agent_loop/) | Raw agent loop | Provider SDK only, one toy tool (`tank_temperature(t)` from a lumped thermal model), tool-call → tool-result loop, stop conditions, max-steps guard | code and offline tests done; live run, break-it and explain-back skipped |
| [0.2](lab02_structured_output/) | Structured output | Pydantic models for tool arguments and the final answer, repair loop on validation errors, repair and step budgets, clean stop on rate limits ([ADR 0003](../docs/adr/0003-validate-model-output-at-the-boundary.md)) | code and offline tests done; live run pending (needs an API key in `.env`) |
| 0.3 | MCP | Same tool as a FastMCP server over HTTP; the loop becomes an MCP client | not started |
| 0.4 | LangGraph | Same agent with typed state, two nodes, a conditional edge, a checkpointer and an `interrupt` for approval | not started |
| 0.5 | Tracing | 0.4's traces sent to Arize Phoenix through OpenTelemetry | not started |
| 0.6 | Tiny eval | Ten questions with known answers, pass rate over 5 runs (pass^k) | not started |

**Gate:** draw the agent loop from memory and explain what LangGraph adds over lab 0.1.
