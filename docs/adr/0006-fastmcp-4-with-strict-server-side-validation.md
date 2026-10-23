# 0006. Serve tools with standalone FastMCP 4, validate arguments strictly on the server

- Status: Accepted (autonomous — needs review)
- Date: 2026-10-23

## Context

Lab 0.3 moves the tank tool behind an MCP server. Two libraries offer a "FastMCP": the standalone `fastmcp` package and the `FastMCP` class inside the official `mcp` SDK. CLAUDE.md names "FastMCP 4", which is the standalone package. The repo used neither before tonight.

Moving the tool also moves its argument validation. FastMCP 4.1.3 validates tool arguments with Pydantic in **lax** mode by default: `settings.strict_input_validation` defaults to False, and its docstring says the string `"10"` is coerced to `10`. Lab 0.2's rule (ADR 0003) is the opposite: a strict boundary, with no silent coercion.

## Decision

- Use **standalone `fastmcp` (4.1.3)**. It brings the official SDK (`mcp` 2.3.0) along as its protocol layer.
- Construct the server with **`strict_input_validation=True`**, and declare the bounds on the parameter (`ge=0`, `le=one week`, `allow_inf_nan=False`). A probe and the tests confirm that the server rejects `"7200"`, `true`, extra keys, missing keys, negative and out-of-range values, and NaN (which arrives as `null`). The published input schema has `additionalProperties: false`.
- **The server owns argument validation** and writes the error the model sees. The client only drops Pydantic's documentation links from that text.
- **The client validates the result.** The structured result is parsed with lab 0.2's strict `Reading`. A malformed result is a server bug, so it raises instead of entering the repair loop.
- The tool returns `{t_s, temperature_c}` (MCP structured output). It echoes its input, so grounding uses what the server says it computed.

## Alternatives

- **The official SDK's built-in FastMCP.** It is fewer dependencies, but CLAUDE.md and the proposal plan on FastMCP 4, and the standalone package's in-memory client makes the tests simpler.
- **Keep validating on the client as well.** This duplicates the rules, and the two copies drift; a test (`test_server_publishes_lab02_argument_rules`) pins the server's published rules to lab 0.2's model instead. In FORGE the server is the trust boundary, because other clients will call it too.
- **Leave FastMCP lax.** This would silently loosen lab 0.2's boundary.

## Consequences

- A test fails if the server's published argument rules drift from lab 0.2's arguments model.
- The repair message now comes from the server. Its wording is FastMCP's, not ours.
- MCP SDK v2 renamed `Tool.inputSchema` to `input_schema`, and the old name raises a deprecation warning. The code uses the new names.
- Startup is heavier: fastmcp brings in starlette, uvicorn, websockets and more.
