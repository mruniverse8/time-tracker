import asyncio
import os
import sqlite3
import sys

import pytest

from mcp import Client, StdioServerParameters

from test_planned_blocks import calendar_provider


@pytest.fixture(autouse=True)
def isolated_calendar(monkeypatch):
    monkeypatch.delenv("PRODUCTIVITY_CALENDAR", raising=False)
    monkeypatch.delenv("PRODUCTIVITY_APPLE_CALENDAR_MCP", raising=False)


def recap_server(database):
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "productivity"],
        env={**os.environ, "PRODUCTIVITY_DB_PATH": str(database)},
    )


@pytest.mark.parametrize("calendar_available", [False, True])
def test_recap_create_read_edit_report_and_restart(tmp_path, monkeypatch, calendar_available):
    if calendar_available:
        calendar_provider(tmp_path, monkeypatch, [])
    database = tmp_path / "nested" / "recaps.sqlite3"
    original = "  I finished the plan.\nAn interruption slowed me down.\n\nStill a useful day.  "
    edited = "A corrected account.\n\nI also finished the reading."

    async def exercise():
        async with asyncio.timeout(30):
            async with Client(recap_server(database)) as client:
                tools = {tool.name: tool for tool in (await client.list_tools()).tools}
                assert {"save_daily_recap", "get_daily_recap"} <= tools.keys()
                assert set(tools["save_daily_recap"].input_schema["required"]) == {"date", "text"}
                missing = await client.call_tool("get_daily_recap", {"date": "2026-12-01"})
                assert not missing.is_error
                assert missing.structured_content == {"date": "2026-12-01", "text": None}
                empty = await client.call_tool("generate_daily_report", {"date": "2026-12-01"})
                assert not empty.is_error
                assert "## Daily recap" not in empty.structured_content["markdown"]
                for tool in ("save_daily_recap", "get_daily_recap"):
                    arguments = {"date": "2026-12-01"}
                    if tool == "save_daily_recap":
                        arguments["text"] = original
                    result = await client.call_tool(tool, arguments)
                    assert not result.is_error
                    assert result.structured_content == {"date": "2026-12-01", "text": original}
                report = await client.call_tool("generate_daily_report", {"date": "2026-12-01"})
                assert not report.is_error
                markdown = report.structured_content["markdown"]
                assert "## Daily recap\n\n&#32;&#32;I finished the plan\\.\nAn interruption slowed me down\\.\n\nStill a useful day\\.  \n" in markdown
                assert "**Total recorded: 0 minutes**" in markdown
                if calendar_available:
                    assert "**Total planned: 0 minutes**" in markdown
                    assert "unavailable" not in markdown
                else:
                    assert "Apple Calendar unavailable" in markdown
                for text in (edited, edited):
                    saved = await client.call_tool("save_daily_recap", {"date": "2026-12-01", "text": text})
                    assert not saved.is_error
                    assert saved.structured_content == {"date": "2026-12-01", "text": edited}
                regenerated = await client.call_tool("generate_daily_report", {"date": "2026-12-01"})
                assert not regenerated.is_error
                markdown = regenerated.structured_content["markdown"]
                assert markdown.count("## Daily recap") == 1
                assert "A corrected account\\.\n\nI also finished the reading\\." in markdown
                assert "An interruption" not in markdown
                other = await client.call_tool("get_daily_recap", {"date": "2026-12-02"})
                assert other.structured_content == {"date": "2026-12-02", "text": None}
            async with Client(recap_server(database)) as client:
                result = await client.call_tool("get_daily_recap", {"date": "2026-12-01"})
                assert not result.is_error
                assert result.structured_content == {"date": "2026-12-01", "text": edited}

    asyncio.run(exercise())
    with sqlite3.connect(database) as connection:
        assert connection.execute(
            "SELECT date, text FROM daily_recap_revisions ORDER BY id"
        ).fetchall() == [("2026-12-01", original), ("2026-12-01", edited)]


def test_invalid_recaps_do_not_change_existing_wording(tmp_path):
    database = tmp_path / "recaps.sqlite3"

    async def exercise():
        async with asyncio.timeout(15):
            async with Client(recap_server(database)) as client:
                saved = await client.call_tool("save_daily_recap", {"date": "2026-12-01", "text": "Original wording"})
                assert not saved.is_error
                for invalid in (
                    {"date": ""}, {"date": "20261201"}, {"date": "2026-02-30"},
                    {"text": ""}, {"text": " \n\t "}, {"text": None},
                ):
                    result = await client.call_tool("save_daily_recap", {"date": "2026-12-01", "text": "Changed", **invalid})
                    assert result.is_error, invalid
                for arguments in ({}, {"date": ""}, {"date": "20261201"}, {"date": "2026-02-30"}):
                    result = await client.call_tool("get_daily_recap", arguments)
                    assert result.is_error, arguments
                result = await client.call_tool("save_daily_recap", {"date": "2026-12-01"})
                assert result.is_error
                current = await client.call_tool("get_daily_recap", {"date": "2026-12-01"})
                assert current.structured_content == saved.structured_content

    asyncio.run(exercise())
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT text FROM daily_recap_revisions").fetchall() == [("Original wording",)]


@pytest.mark.parametrize("line_separator", ["\n", "\r", "\r\n"])
def test_recap_markdown_and_html_remain_prose(tmp_path, line_separator):
    text = "# Heading\n1. list\n> quote\n\n<script>alert('x')</script> & <https://example.com>\n[label](https://example.com) *bold*\n    indented\n\tmore\n```python\ncode\n```\nSetext\n===\n---"
    text = text.replace("\n", line_separator)

    async def exercise():
        async with asyncio.timeout(15):
            async with Client(recap_server(tmp_path / "recaps.sqlite3")) as client:
                saved = await client.call_tool("save_daily_recap", {"date": "2026-12-01", "text": text})
                assert not saved.is_error
                assert saved.structured_content["text"] == text
                report = await client.call_tool("generate_daily_report", {"date": "2026-12-01"})
                assert not report.is_error
                recap = report.structured_content["markdown"].split("## Daily recap\n\n")[1]
                assert recap == (
                    "\\# Heading\n1\\. list\n&gt; quote\n\n"
                    "&lt;script&gt;alert\\('x'\\)&lt;/script&gt; &amp; &lt;https://example\\.com&gt;\n"
                    "\\[label\\]\\(https://example\\.com\\) \\*bold\\*\n"
                    "&#32;&#32;&#32;&#32;indented\n&#9;more\n"
                    "\\`\\`\\`python\ncode\n\\`\\`\\`\nSetext\n\\=\\=\\=\n\\-\\-\\-\n"
                )

    asyncio.run(exercise())


def test_concurrent_save_retries_converge_and_reverting_keeps_history(tmp_path):
    database = tmp_path / "recaps.sqlite3"

    async def exercise():
        async with asyncio.timeout(30):
            async with Client(recap_server(database)) as first, Client(recap_server(database)) as second:
                async def save(client, text):
                    result = await client.call_tool("save_daily_recap", {"date": "2026-12-01", "text": text})
                    assert not result.is_error
                    assert result.structured_content == {"date": "2026-12-01", "text": text}

                await asyncio.gather(*(save(client, "Original") for client in (first, second) for _ in range(4)))
                await asyncio.gather(*(save(client, "Edited") for client in (first, second) for _ in range(4)))
                await save(second, "Original")
                current = await first.call_tool("get_daily_recap", {"date": "2026-12-01"})
                assert current.structured_content == {"date": "2026-12-01", "text": "Original"}

    asyncio.run(exercise())
    with sqlite3.connect(database) as connection:
        assert connection.execute(
            "SELECT text FROM daily_recap_revisions ORDER BY id"
        ).fetchall() == [("Original",), ("Edited",), ("Original",)]
