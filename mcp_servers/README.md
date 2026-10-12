# mcp_servers/: tool plane

One FastMCP server per folder, over Streamable HTTP, OAuth 2.1 with audience-bound tokens. Each server validates the token audience and owns one resource URI and scope set.

Planned (Phase 2):

| Server | Role |
|--------|------|
| lakehouse-mcp | Read-only SQL, pinned to a Delta table version |
| twin-mcp | PINN inference, inverse identification, optimization |
| sim-mcp | High-fidelity C++ replays; long runs as MCP Tasks backed by Temporal |
| sandbox-mcp | Code execution in a gVisor sandbox |
| plant-mcp | Setpoint propose / apply; apply requires an approval token bound to the payload hash |
| memory-mcp | Incident episodes in Postgres + pgvector |

Status: not started.
