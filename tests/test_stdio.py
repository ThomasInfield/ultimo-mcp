"""Start the real server over stdio (no network) and talk MCP to it."""

import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

EXPECTED = {
    "ultimo_info", "ultimo_list_jobs", "ultimo_get_job", "ultimo_list_objects",
    "ultimo_get_object", "ultimo_create_job", "ultimo_update_job",
}


async def _run():
    env = {k: v for k, v in os.environ.items() if not k.startswith("ULTIMO_")}
    env.update(ULTIMO_BASE_URL="https://example.invalid", ULTIMO_API_KEY="dummy")
    params = StdioServerParameters(command=sys.executable, args=["-m", "ultimo_mcp.server"], env=env)
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            names = {t.name for t in (await s.list_tools()).tools}
            res = await s.call_tool("ultimo_create_job", {"description": "x"})
            bad = await s.call_tool("ultimo_list_objects", {"entity": "../x"})
            return names, res, bad


def test_stdio_tools_and_guards():
    names, res, bad = asyncio.run(_run())
    assert names == EXPECTED
    assert res.is_error and "ULTIMO_ALLOW_WRITE" in res.content[0].text
    assert bad.is_error and "Invalid entity name" in bad.content[0].text
