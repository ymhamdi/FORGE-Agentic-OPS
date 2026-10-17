# FORGE

**Physics-verified agentic operations for industrial energy systems.**

> **Status: Phase 0 (agent fundamentals).** This repository holds the design and the project skeleton. Components are built phase by phase (see [Roadmap](#roadmap)); everything below the status line describes the target system, not working code.

FORGE is a multi-agent system that operates a **simulated** trigeneration plant (power, heat and cooling). It detects faults in live telemetry, diagnoses them with a physics-informed digital twin, proposes control changes, and proves each change is physically safe before a human can approve it.

**The LLM proposes, the physics disposes.** No agent output reaches an operator unless it passes conservation-law checks and a high-fidelity simulation replay.

## Design principles

- **Agents never do physics.** They choose which numerical tool to run and how to frame the question; deterministic code computes every number.
- **Every decision is replayable.** Each one is pinned to the exact Delta table versions, model versions and prompt hashes it used.
- **Actuation is human-gated.** Applying a setpoint requires a single-use approval token bound to the sha256 of the exact payload and the plant state version.
- **Evals have physical ground truth.** The simulator's fault injector labels every incident, so diagnosis accuracy is measured, not judged by eye.
- **The plant is simulated.** "Actuate" means writing a setpoint to the simulator through the same gated path a real plant would use. FORGE does not control real hardware.

## Architecture

Five planes. Telemetry flows up from physics to agents; control flows down only through the governance plane.

```
==========================================================================
 [5] GOVERNANCE & HUMAN PLANE
     Operator console (HITL)  .  Approval service  .  OPA policy engine
     Hash-chained audit ledger  .  Model/data registry  .  42001 evidence
==========================================================================
      ^ allow/deny on EVERY tool call         | single-use approval token
      | (agent id, tool, args, risk tier)     | bound to sha256(payload)
      |                                       v
==========================================================================
 [4] AGENT PLANE   LangGraph StateGraph . Postgres checkpointer
                   one thread per incident
    incident.open
         |
         v
       Triage --> Commander --+--> Forensics --+
                              +--> Physicist --+--> Strategist --> Verifier
                              +--> Analyst ----+        ^             |
                                                        +-- reject ---+
                                                                      | pass
              HITL gate (LangGraph interrupt) <-----------------------+
==========================================================================
      | MCP 2026-07-28 over Streamable HTTP . OAuth 2.1 . audience-bound
      v
==========================================================================
 [3] TOOL PLANE   FastMCP servers, one resource URI + scope set each
     lakehouse-mcp   twin-mcp      sim-mcp       sandbox-mcp   plant-mcp
     read-only SQL   PINN infer,   C++ high-     gVisor code   setpoint
     pinned to a     inverse,      fidelity      execution     propose /
     Delta version   optimize      replays                     apply (gated)
     memory-mcp: incident episodes (Postgres + pgvector)
     long-running calls --> MCP Tasks --> Temporal workers
                                          (Spark jobs, sim runs, retraining)
==========================================================================
      | reads                     ^ incident.open (Kafka -> agent plane)
      v                           |
==========================================================================
 [2] DATA & MODEL PLANE
     Delta Lake: Bronze --> Silver --> Gold   (Spark Structured Streaming)
     Sentinel stream job: residual + VAE + XGBoost --> incident.open
     Model registry: PINN ensemble (5) . VAE detector . XGBoost classifier
==========================================================================
      ^ Redpanda/Kafka: telemetry.raw      | plant.setpoints (from plant-mcp)
      |                                    v
==========================================================================
 [1] PHYSICAL PLANE  (simulated; never real hardware)
     C++ trigeneration simulator: gas-engine CHP . absorption chiller .
     stratified thermal tank . heat exchangers . seeded fault injector
==========================================================================
```

## One incident, end to end

1. The fault injector starts a fouling ramp on heat exchanger HX-2; telemetry streams into Bronze.
2. Silver deduplicates and normalizes units; Gold computes 1-minute windows, KPIs and the energy-balance residual.
3. Sentinel (no LLM) flags the residual and emits `incident.open` with the Gold table version pinned.
4. Triage checks episodic memory for duplicates, sets severity and opens a LangGraph thread.
5. Commander fans out Forensics and Physicist in parallel, and Analyst only when canned tools cannot answer.
6. Physicist runs inverse PINN identification and returns the fouling resistance with an uncertainty band.
7. Strategist optimizes setpoints through the differentiable twin, inside a trust region.
8. Verifier replays the proposal in the C++ simulator and checks constraints, residuals and number grounding. A failure loops back to Strategist, twice at most.
9. The HITL gate shows the operator the diff, the evidence and the replay. Approval mints a token bound to the payload hash.
10. plant-mcp applies the setpoint. A monitor step watches the KPIs recover, then writes the verified episode to memory.

## Stack

| Layer | Choice |
|-------|--------|
| Orchestration | LangGraph: typed state, conditional edges, `interrupt`, Postgres checkpoints |
| Durable execution | Temporal, for side effects that must survive crashes (sim runs, Spark backfills, actuation) |
| Tools | FastMCP servers over Streamable HTTP (MCP spec 2026-07-28) |
| Auth and policy | OAuth 2.1 via Keycloak with audience-bound tokens; OPA on every tool call |
| Data | Redpanda, Spark Structured Streaming, Delta Lake medallion (Bronze / Silver / Gold) |
| Models | PINN ensemble, VAE and XGBoost detectors |
| Simulator | C++17, CMake, gRPC |
| Sandbox | gVisor, seccomp, Tetragon |
| Memory | Postgres + pgvector |
| Observability | OpenTelemetry, Arize Phoenix, Grafana |
| Operator console | Streamlit |

## Roadmap

Each phase ends on a gate that can be demonstrated.

- [ ] **Phase 0: agent fundamentals** ([labs/](labs/)). Raw agent loop, structured output, MCP, LangGraph, tracing, a tiny eval. *Gate:* draw the agent loop from memory and explain what LangGraph adds.
- [ ] **Phase 1: physics and data foundation.** Simulator, fault injector, telemetry, medallion pipeline, Sentinel v0, one `docker compose up`. *Gate:* inject fouling and watch a correct `incident.open` appear, with pinned versions.
- [ ] **Phase 2: twin, tools and sandbox.** PINN ensemble, inverse identification, detectors, Keycloak, FastMCP servers, sandbox, OPA. *Gate:* a plain script (no LLM) calls every tool with valid tokens; cross-server token replay is rejected; the escape corpus is contained.
- [ ] **Phase 3: agents, governance and HITL.** LangGraph graph, routing and retries, Temporal workflows, approval service and console, audit ledger. *Gate:* one fouling incident runs end to end: approved in the console, setpoint lands in the sim, KPIs recover, audit chain verifies.
- [ ] **Phase 4: observability, evals and the story.** OpenTelemetry, scenario bank, eval harness, chaos and adversarial suites, CI, evidence pack. *Gate:* a results table of real numbers, green CI, a recorded demo.

## Results

None yet. This section is filled only from eval-harness output: no number appears here that the harness did not produce.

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
docs/          proposal, learning log, architecture decision records
tests/
```

## Getting started

Requires [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 for the project if it is missing. From Phase 2 on, development needs a Linux kernel (WSL2 or a Linux VM) for gVisor and Tetragon.

```bash
git clone https://github.com/ymhamdi/FORGE-Agentic-OPS.git forge
cd forge
cp .env.example .env    # then fill in your provider key and model ids
uv sync
uv run ruff check .
uv run pytest
```

## Documentation

- [docs/PROPOSAL.md](docs/PROPOSAL.md): the full design (architecture, agents, security model, evals, roadmap). The original is [PROPOSAL.pdf](docs/PROPOSAL.pdf).
- [docs/adr/](docs/adr/): architecture decision records.
- [docs/learning-log.md](docs/learning-log.md): what each phase taught, in my own words.
- [CLAUDE.md](CLAUDE.md): FORGE is built learning-first with Claude Code as a pair programmer; this is the working agreement.

## A note on compliance

FORGE is designed to produce ISO/IEC 42001-style evidence: event logs, an impact assessment, V&V records, data provenance and human-oversight records. It is not "42001 compliant" or certified. ISO 42001 certifies an organization's AI management system, not a piece of software.

## License

[MIT](LICENSE)
