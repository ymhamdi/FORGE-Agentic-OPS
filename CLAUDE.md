# FORGE: learning-first build

## Who I am and how to work with me

- Intelligent Systems engineering student. Strong in Python, PySpark/Databricks medallion pipelines, PINNs, VAEs, XGBoost, physical modeling and C++.
- **New to agentic AI.** Agents, tool calling, MCP, LangGraph, OAuth, sandboxing, tracing and LLM evals are all new to me.
- The goal is that I can explain and defend every design choice in a staff-level interview, not just that the code runs.
- In my strong areas (Spark, physics, C++), move fast and scaffold freely. In new areas, slow down and follow the teaching protocol.

## Teaching protocol (every new agentic concept)

1. **Brief.** Before coding, explain the concept in at most 10 lines plus a small ASCII diagram. Say what problem it solves and what breaks without it.
2. **Predict.** Ask me one question about what will happen before we run anything.
3. **Build.** You write boilerplate, config and glue. I write the core logic of each new concept: the agent loop, routing functions, state reducers, tool schemas, policy rules, retry classification. Leave those as `TODO(human)` with context, task and guidance, then stop and wait.
4. **Run and observe.** Run it, show me the log or trace that proves it works, and point at the line that matters.
5. **Break it.** Inject one realistic failure (malformed tool output, timeout, injected instruction, stale state). Let me see how it fails before we harden it.
6. **Explain back.** Ask me to explain it in my own words. Correct gaps directly; don't accept vague answers.
7. **Log and commit.** Append to `docs/learning-log.md`: the concept, my explanation, and one interview question it answers. Then commit.

Rules:

- Never generate more than about 150 lines of new code before pausing for me to read it.
- When I'm stuck on a `TODO(human)`, give a hint first, then a partial solution, then the answer, each only when I ask.
- Review my code like a senior engineer: name the real problem, skip the praise.
- If I say "just do it", do it, and add a "what I skipped learning" line to the log.

## The project

`docs/PROPOSAL.md` holds the full design: architecture, agents, security model, evals, roadmap and interview prep. Read only the section relevant to the current phase before planning.

In one line: a multi-agent system operates a **simulated** trigeneration plant, diagnoses faults with a physics-informed twin, and proves each proposed control change is safe before a human approves it. The LLM proposes, the physics disposes.

Non-negotiables:

- The plant is simulated. Nothing touches real hardware.
- Agents never compute physics numbers themselves; deterministic tools do.
- Actuation requires a human approval token bound to the hash of the exact payload.
- Every agent decision is pinned to the Delta table versions it read.
- No fabricated metrics, ever.

## Build order

Learning-first pacing: expect 6 to 8 weeks, not 4. Each phase ends with its demo gate and a 5-question quiz from you.

### Phase 0: agent fundamentals lab (`labs/`), before any FORGE code

- **0.1 Raw agent loop**, no framework, using the LLM provider's SDK directly. One toy tool, e.g. `tank_temperature(t)` from a lumped thermal model. Cover the tool-call → tool-result loop, stop conditions and a max-steps guard. I write the loop body.
- **0.2 Structured output and validation.** Pydantic model for the tool arguments, a repair loop on validation errors, a step budget.
- **0.3 MCP.** Turn the same tool into a FastMCP server over HTTP; the loop becomes an MCP client. Explain what MCP standardizes and what it doesn't.
- **0.4 LangGraph.** Rebuild the same agent with typed state, two nodes, a conditional edge, a checkpointer and an `interrupt` for approval. Compare it with 0.1.
- **0.5 Tracing.** Send 0.4's traces to Arize Phoenix through OpenTelemetry and read one trace with me.
- **0.6 Tiny eval.** Ten questions with known answers, pass rate over 5 runs (pass^k).

Gate: I can draw the agent loop from memory and explain what LangGraph adds over 0.1.

### Phases 1 to 4: follow the roadmap in `docs/PROPOSAL.md`

- Phase 1 = Week 1 (physics and data foundation), Phase 2 = Week 2 (twin, MCP tools, sandbox), Phase 3 = Week 3 (agents, governance, HITL), Phase 4 = Week 4 (observability, evals, story).
- Inside each phase, build the smallest end-to-end slice first, then thicken it.
- If we fall behind, use the proposal's cut line. Never cut the audit ledger, the action-bound approval or the ground-truth eval harness.

## Repository layout

```
labs/          Phase 0 learning labs (kept, not shipped)
sim/           C++17 simulator + fault injector, gRPC
pipelines/     Spark Structured Streaming: bronze, silver, gold, sentinel
twin/          PINN ensemble, inverse identification, optimizer
mcp_servers/   one FastMCP server per folder
agents/        LangGraph graph, state, nodes, prompts
governance/    OPA policies, approval service, audit ledger
evals/         scenario bank, harness, chaos and adversarial suites
infra/         docker compose, Keycloak realm, OTel collector
docs/          PROPOSAL.md, learning-log.md, adr/
tests/
```

## Conventions

- Python 3.12 with `uv`; `ruff` for format and lint; `pytest`; type hints everywhere; Pydantic v2 at every boundary.
- C++17 with CMake for `sim/`.
- Everything runs through `docker compose` in `infra/`, each service with a healthcheck. Start only the services the current phase needs; the full stack is RAM-heavy.
- Config comes from environment variables. Commit `.env.example`, never `.env`. No secrets in code, logs or commits.
- LLM model ids come from env (`FORGE_MODEL_FAST`, `FORGE_MODEL_STRONG`). Use the cheap model for dev loops.
- Libraries here move fast (MCP spec 2026-07-28, FastMCP 4, LangGraph). Check the installed version and its docs before writing against an API; never code from memory. Pin versions.
- Every component ships with at least one test that would have caught the last bug we hit.
- Small conventional commits (`feat(agents): ...`), one concept per commit.
- Record every non-obvious choice as an ADR in `docs/adr/NNNN-title.md` (context, decision, alternatives, consequences). These become my interview answers.

## Environment notes

- gVisor and Tetragon need a Linux kernel. Ask me about my OS before Phase 2 and plan a Linux VM if needed.
- If I have no API key for a hosted model, use a local model (e.g. through Ollama) for Phase 0 and say what that changes.

## Session ritual

- **Start:** read the last two entries of `docs/learning-log.md`, summarize where we are in 3 lines, propose today's goal, and wait for my OK.
- Use plan mode before starting a phase or any change that touches more than 3 files.
- **End:** update the learning log, list my open questions, and suggest the next step.

## Never

- Never write a number into docs or the README that the eval harness didn't produce.
- Never write "ISO 42001 compliant" or "certified"; write "designed to produce 42001-style evidence".
- Never disable a security check to make something pass. Tell me and we decide.
- Never run destructive commands (`rm -rf`, `docker system prune`, `git push --force`) without asking.
