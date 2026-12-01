import asyncio
import os
import sys
from datetime import date as Date

import pytest

from mcp import Client, StdioServerParameters

from productivity.daily_report import render_daily_report
from productivity.planned_blocks import list_planned_blocks

from test_planned_blocks import calendar_provider, event


@pytest.fixture(autouse=True)
def isolated_calendar(monkeypatch):
    monkeypatch.delenv("PRODUCTIVITY_CALENDAR", raising=False)
    monkeypatch.delenv("PRODUCTIVITY_APPLE_CALENDAR_MCP", raising=False)


def test_daily_report_uses_only_saved_sessions_even_with_calendar_configured(tmp_path, monkeypatch):
    calls = calendar_provider(tmp_path, monkeypatch, [event()])

    async def exercise_server():
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "productivity"],
            env={**os.environ, "PRODUCTIVITY_DB_PATH": str(tmp_path / "sessions.sqlite3")},
        )
        async with asyncio.timeout(15):
            async with Client(server) as client:
                discovered = await client.list_tools()
                tools = {tool.name for tool in discovered.tools}
                assert "generate_daily_report" in tools
                assert tools.isdisjoint({"list_planned_blocks", "record_disruption"})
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
                        "## Planned time\n\n"
                        "Apple Calendar MCP is disabled. Planned time is unavailable.\n\n"
                        "## Recorded productive time\n\n"
                        "- Calculus: 30 minutes\n"
                        "- Physics: 60 minutes\n\n"
                        "**Total recorded: 90 minutes**\n"
                    ),
                }

    asyncio.run(exercise_server())
    assert not calls.exists()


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
                        "## Planned time\n\n"
                        "Apple Calendar MCP is disabled. Planned time is unavailable.\n\n"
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
                    "## Planned time\n\n"
                    "Apple Calendar MCP is disabled. Planned time is unavailable.\n\n"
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


def render_report_with_calendar_fixture(date):
    planned = asyncio.run(list_planned_blocks(date))
    return render_daily_report(Date.fromisoformat(date), [], planned, [])


def test_daily_report_counts_union_of_clipped_planned_blocks(tmp_path, monkeypatch):
    calendar_provider(tmp_path, monkeypatch, [
        event(id="overnight", start="2026-11-30 23:00", end="2026-12-01 01:00"),
        event(id="overlap", start="2026-12-01 00:30", end="2026-12-01 02:00"),
        event(id="contained", start="2026-12-01 01:00", end="2026-12-01 01:30"),
        event(id="late", start="2026-12-01 23:30", end="2026-12-02 01:00"),
        event(id="all-day", all_day=True, start="2026-12-01", end="2026-12-02"),
    ])

    assert "**Total planned: 150 minutes**" in render_report_with_calendar_fixture("2026-12-01")


def test_daily_report_regenerates_planned_minutes_after_block_moves(tmp_path, monkeypatch):
    calendar_provider(tmp_path, monkeypatch, [event()])
    original = render_report_with_calendar_fixture("2026-12-01")
    assert "**Total planned: 60 minutes**" in original

    calendar_provider(tmp_path, monkeypatch, [event(
        start="2026-12-02 09:00", end="2026-12-02 10:00",
    )])
    regenerated = render_report_with_calendar_fixture("2026-12-01")
    moved = render_report_with_calendar_fixture("2026-12-02")
    assert "**Total planned: 0 minutes**" in regenerated
    assert "**Total planned: 60 minutes**" in moved


@pytest.mark.parametrize("date,start,end,minutes", [
    ("2026-03-08", "2026-03-08 01:00", "2026-03-08 04:00", 120),
    ("2026-11-01", "2026-11-01 00:00", "2026-11-01 03:00", 240),
])
def test_daily_report_counts_elapsed_planned_minutes_across_dst(
    tmp_path, monkeypatch, date, start, end, minutes,
):
    calendar_provider(tmp_path, monkeypatch, [event(start=start, end=end)])
    monkeypatch.setenv("TZ", "America/New_York")

    assert f"**Total planned: {minutes} minutes**" in render_report_with_calendar_fixture(date)
