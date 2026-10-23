"""Lab 0.3: the lab 0.2 tank tool behind a FastMCP server.

uv run python -m labs.lab03_mcp.server                    # stdio: what the lab's client spawns
uv run python -m labs.lab03_mcp.server --transport http   # Streamable HTTP, 127.0.0.1:8765/mcp
"""

import argparse
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from labs.lab01_agent_loop.tank import tank_temperature as cooled_temperature
from labs.lab02_structured_output.loop import ONE_WEEK_S, Reading

# strict_input_validation: FastMCP's default coerces "7200" to 7200.0, which would quietly undo
# lab 0.2's strict boundary now that validation happens on the server (ADR 0006).
mcp = FastMCP("forge-lab-tank", strict_input_validation=True)


@mcp.tool
def tank_temperature(
    t_s: Annotated[
        float,
        Field(
            ge=0,
            le=ONE_WEEK_S,
            allow_inf_nan=False,
            description="Elapsed cooling time in seconds, e.g. 2 hours = 7200. At most one week.",
        ),
    ],
) -> Reading:
    """Water temperature of the storage tank in degC after it has cooled for t_s seconds
    from its initial state. The only source of tank temperatures."""
    # The result echoes t_s, so the client grounds answers on what the server says it computed.
    return Reading(t_s=t_s, temperature_c=cooled_temperature(t_s))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.transport == "stdio":
        mcp.run(transport="stdio", show_banner=False)
    else:
        # Loopback only, and no auth: fine for a lab. FORGE's servers use OAuth 2.1 (proposal).
        mcp.run(transport="http", host="127.0.0.1", port=args.port, show_banner=False)


if __name__ == "__main__":
    main()
