"""Write pins.json from the lab's own server, after reviewing what it lists.

uv run python -m labs.lab03_mcp.pin

Re-pinning is a deliberate act: a changed description or schema is something the model will
read, so it gets reviewed like code before the client trusts it again.
"""

import asyncio
import json

from fastmcp import Client

from labs.lab03_mcp.loop import PINS_FILE, fingerprint
from labs.lab03_mcp.server import mcp


async def main() -> None:
    async with Client(mcp) as client:
        pins = {t.name: fingerprint(t) for t in await client.list_tools()}
    PINS_FILE.write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(pins, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
