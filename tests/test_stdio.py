import asyncio
import os
import sys

from mcp import Client, StdioServerParameters


def test_connection_check_over_stdio(tmp_path):
    async def exercise_server():
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "productivity"],
            env={**os.environ, "PRODUCTIVITY_DB_PATH": str(tmp_path / "sessions.sqlite3")},
        )
        async with asyncio.timeout(15):
            async with Client(server) as client:
                tools = await client.list_tools()
                connection_check = next(
                    tool for tool in tools.tools if tool.name == "connection_check"
                )
                assert connection_check.input_schema.get("properties", {}) == {}
                assert connection_check.input_schema.get("required", []) == []

                result = await client.call_tool("connection_check", {})
                assert not result.is_error
                assert result.structured_content == {"status": "ok"}

    asyncio.run(exercise_server())
