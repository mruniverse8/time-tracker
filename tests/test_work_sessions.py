import asyncio
import os
import sys

from mcp import Client, StdioServerParameters


def test_log_and_review_backdated_work_session_over_stdio(tmp_path):
    async def exercise_server():
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "productivity"],
            env={**os.environ, "PRODUCTIVITY_DB_PATH": str(tmp_path / "sessions.sqlite3")},
        )
        async with asyncio.timeout(15):
            async with Client(server) as client:
                discovered = await client.list_tools()
                assert {tool.name for tool in discovered.tools} >= {
                    "connection_check", "log_work_session", "list_work_sessions"
                }
                result = await client.call_tool(
                    "log_work_session",
                    {"area": " Machine learning ", "date": "2025-01-15", "minutes": 45},
                )
                assert not result.is_error
                session = result.structured_content
                assert session["area"] == "Machine learning"
                assert session["date"] == "2025-01-15"
                assert session["minutes"] == 45
                assert isinstance(session["id"], int)
                result = await client.call_tool(
                    "list_work_sessions", {"date": "2025-01-15"}
                )
                assert not result.is_error
                assert result.structured_content == {"sessions": [session]}

    asyncio.run(exercise_server())


def test_work_sessions_survive_server_restart_and_keep_dates_separate(tmp_path):
    async def exercise_server():
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "productivity"],
            env={**os.environ, "PRODUCTIVITY_DB_PATH": str(tmp_path / "nested" / "sessions.sqlite3")},
        )
        async with asyncio.timeout(15):
            async with Client(server) as client:
                saved = await client.call_tool(
                    "log_work_session",
                    {"area": "Physics", "date": "2025-01-15", "minutes": 45},
                )
                assert not saved.is_error
                other = await client.call_tool(
                    "log_work_session",
                    {"area": "Calculus", "date": "2025-01-16", "minutes": 30},
                )
                assert not other.is_error
            async with Client(server) as client:
                result = await client.call_tool("list_work_sessions", {"date": "2025-01-15"})
                assert not result.is_error
                assert result.structured_content == {"sessions": [saved.structured_content]}
                empty = await client.call_tool("list_work_sessions", {"date": "2025-01-14"})
                assert empty.structured_content == {"sessions": []}
                check = await client.call_tool("connection_check", {})
                assert check.structured_content == {"status": "ok"}

    asyncio.run(exercise_server())


def test_invalid_sessions_are_rejected_without_creating_records(tmp_path):
    async def exercise_server():
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "productivity"],
            env={**os.environ, "PRODUCTIVITY_DB_PATH": str(tmp_path / "sessions.sqlite3")},
        )
        async with asyncio.timeout(15):
            async with Client(server) as client:
                for invalid in (
                    {"area": ""},
                    {"area": "   "},
                    {"date": "2025-02-30"},
                    {"date": "20250115"},
                    {"minutes": 0},
                    {"minutes": -10},
                    {"minutes": 1.5},
                    {"minutes": True},
                ):
                    result = await client.call_tool(
                        "log_work_session",
                        {"area": "Physics", "date": "2025-01-15", "minutes": 45, **invalid},
                    )
                    assert result.is_error, invalid
                result = await client.call_tool("list_work_sessions", {"date": "2025-01-15"})
                assert result.structured_content == {"sessions": []}

    asyncio.run(exercise_server())
