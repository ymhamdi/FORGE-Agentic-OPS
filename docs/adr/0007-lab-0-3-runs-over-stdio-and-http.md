# 0007. Lab 0.3 runs over stdio by default, with Streamable HTTP kept working

- Status: Accepted (autonomous — needs review)
- Date: 2026-10-23

## Context

The sources disagree on the transport:

- The overnight instructions asked for the 0.2 loop to reach the server over **stdio**.
- CLAUDE.md describes lab 0.3 as "a FastMCP server over **HTTP**".
- The proposal says FORGE runs **no stdio tool servers**, because the MCP spec exempts stdio servers from OAuth, and FORGE's security model rests on audience-bound tokens.

## Decision

The server supports both transports (`--transport stdio|http`), and the client takes either.

- **stdio is the lab default.** The client spawns the server as a child process. There is no port, nothing to start first, and nothing listening on the network.
- **HTTP stays tested.** It binds to loopback (`127.0.0.1:8765/mcp`) with no auth. A real subprocess smoke test exercises it, and it was run live once.
- FORGE's real servers (Phase 2) use Streamable HTTP with OAuth 2.1, as the proposal says. Nothing in this lab changes that.

## Alternatives

- **stdio only.** It follows tonight's instructions but drifts from CLAUDE.md, and it hides the transport FORGE will actually use.
- **HTTP only.** It matches the proposal, but every lab run needs a server started first, and with no auth here it adds no security over stdio.

## Consequences

- One server, two transports, with a test for each, so stdio and HTTP failures can be told apart.
- With stdio, the MCP SDK passes the child only an allowlist of environment variables (`DEFAULT_INHERITED_ENV_VARS`: PATH, TEMP and similar on Windows), so the tool server never sees `FORGE_LLM_API_KEY`. That is least privilege by default.
- The HTTP server has no authentication. It must stay on loopback.
