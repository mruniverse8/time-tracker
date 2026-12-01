import asyncio
import os
import sys

from mcp import Client, StdioServerParameters


def test_daily_report_groups_only_selected_dates_sessions_over_stdio(tmp_path):
    async def exercise_server():
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "productivity"],
            env={**os.environ, "PRODUCTIVITY_DB_PATH": str(tmp_path / "sessions.sqlite3")},
        )
        async with asyncio.timeout(15):
            async with Client(server) as client:
                discovered = await client.list_tools()
                assert "generate_daily_report" in {tool.name for tool in discovered.tools}
                for area, date, minutes in (
                    ("Physics", "2025-01-15", 45),
                    ("Calculus", "2025-01-15", 30),
                    ("Physics", "2025-01-15", 15),
                    ("Other day", "2025-01-16", 120),
                ):
                    result = await client.call_tool(
                        "log_work_session", {"area": area, "date": date, "minutes": minutes}
                    )
                    assert not result.is_error
                report = await client.call_tool("generate_daily_report", {"date": "2025-01-15"})
                assert not report.is_error
                assert report.structured_content == {
                    "date": "2025-01-15",
                    "markdown": (
                        "# Daily report: 2025-01-15\n\n"
                        "## Recorded productive time\n\n"
                        "- Calculus: 30 minutes\n"
                        "- Physics: 60 minutes\n\n"
                        "**Total recorded: 90 minutes**\n"
                    ),
                }

    asyncio.run(exercise_server())


def test_daily_report_regenerates_empty_day_using_latest_sessions(tmp_path):
    async def exercise_server():
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "productivity"],
            env={**os.environ, "PRODUCTIVITY_DB_PATH": str(tmp_path / "sessions.sqlite3")},
        )
        async with asyncio.timeout(15):
            async with Client(server) as client:
                empty = await client.call_tool("generate_daily_report", {"date": "2025-01-15"})
                assert not empty.is_error
                assert empty.structured_content == {
                    "date": "2025-01-15",
                    "markdown": (
                        "# Daily report: 2025-01-15\n\n"
                        "## Recorded productive time\n\n"
                        "No work sessions recorded.\n\n"
                        "**Total recorded: 0 minutes**\n"
                    ),
                }
                saved = await client.call_tool(
                    "log_work_session", {"area": "Physics", "date": "2025-01-15", "minutes": 20}
                )
                assert not saved.is_error
                regenerated = await client.call_tool("generate_daily_report", {"date": "2025-01-15"})
                assert not regenerated.is_error
                assert "- Physics: 20 minutes" in regenerated.structured_content["markdown"]
                assert "**Total recorded: 20 minutes**" in regenerated.structured_content["markdown"]
                assert "No work sessions recorded." not in regenerated.structured_content["markdown"]

    asyncio.run(exercise_server())


def test_daily_report_preserves_area_names_as_safe_markdown_text(tmp_path):
    async def exercise_server():
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "productivity"],
            env={**os.environ, "PRODUCTIVITY_DB_PATH": str(tmp_path / "sessions.sqlite3")},
        )
        async with asyncio.timeout(15):
            async with Client(server) as client:
                for area in ("Study\n# Heading | [link](https://example.com) *bold* <b>&", "Physics"):
                    result = await client.call_tool(
                        "log_work_session", {"area": area, "date": "2025-01-15", "minutes": 10}
                    )
                    assert not result.is_error
                report = await client.call_tool("generate_daily_report", {"date": "2025-01-15"})
                assert not report.is_error
                assert report.structured_content["markdown"] == (
                    "# Daily report: 2025-01-15\n\n"
                    "## Recorded productive time\n\n"
                    "- Physics: 10 minutes\n"
                    r"- Study \# Heading \| \[link\]\(https://example.com\) \*bold\* &lt;b&gt;&amp;: 10 minutes"
                    "\n\n**Total recorded: 20 minutes**\n"
                )

    asyncio.run(exercise_server())


def test_daily_report_requires_valid_explicit_date_over_stdio(tmp_path):
    async def exercise_server():
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "productivity"],
            env={**os.environ, "PRODUCTIVITY_DB_PATH": str(tmp_path / "sessions.sqlite3")},
        )
        async with asyncio.timeout(15):
            async with Client(server) as client:
                for arguments in ({}, {"date": ""}, {"date": "2025-02-30"}, {"date": "20250115"}):
                    result = await client.call_tool("generate_daily_report", arguments)
                    assert result.is_error, arguments

    asyncio.run(exercise_server())
