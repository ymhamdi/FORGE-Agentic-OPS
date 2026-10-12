# infra/: local infrastructure

Everything runs through `docker compose` from this folder. Rules:

- Every image tag is pinned, and every service has a healthcheck.
- Start only the services the current phase needs; the full stack is RAM-heavy.
- Config comes from environment variables (`.env`, from `.env.example`).

Services by phase:

| Phase | Services |
|-------|----------|
| 0 | None required |
| 1 | Redpanda + schema registry, Spark, simulator (gRPC) |
| 2 | Keycloak (one client per agent, scopes per server), OPA, Postgres + pgvector, FastMCP servers, sandbox (gVisor, seccomp, Tetragon) |
| 3 | Temporal, approval service, operator console (Streamlit), LangGraph Postgres checkpointer |
| 4 | OpenTelemetry collector, Phoenix, Grafana |

Host notes:

- gVisor and Tetragon need a Linux kernel: develop inside WSL2 (or a Linux VM) from Phase 2.
- WSL2 gets half of host RAM by default; raise it in `%UserProfile%\.wslconfig` before Phase 1.

The compose file is written in Phase 1, against the installed Docker version and each image's current docs.

Status: not started.
