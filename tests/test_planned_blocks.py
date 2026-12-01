import asyncio
import json
import os
import sys

import pytest

from mcp import Client, StdioServerParameters

from productivity.planned_blocks import list_planned_blocks, local_zone


def test_missing_configuration_is_unavailable(monkeypatch):
    monkeypatch.delenv("PRODUCTIVITY_APPLE_CALENDAR_MCP", raising=False)
    monkeypatch.delenv("PRODUCTIVITY_CALENDAR", raising=False)
    result = asyncio.run(list_planned_blocks("2026-12-01"))
    assert result["status"] == "unavailable"
    assert "PRODUCTIVITY_APPLE_CALENDAR_MCP" in result["reason"]


@pytest.mark.parametrize("system_zone", ["America/La_Paz", "Europe/Istanbul"])
def test_local_zone_detects_system_zone_and_accepts_override(tmp_path, monkeypatch, system_zone):
    localtime = tmp_path / "localtime"
    localtime.symlink_to(tmp_path / "zoneinfo" / system_zone)
    monkeypatch.setattr("productivity.planned_blocks.Path", lambda _: localtime)
    monkeypatch.delenv("TZ", raising=False)

    detected = local_zone().key
    assert detected == system_zone

    monkeypatch.setenv("TZ", "UTC")
    override = local_zone().key
    assert override == "UTC"
    print(f"Detected system time zone: {detected}\nTZ override: {override}")


def calendar_provider(tmp_path, monkeypatch, events, *, structured=True, is_error=False):
    provider = tmp_path / "calendar provider"
    calls = tmp_path / "calls.jsonl"
    payload = {"from": "2026-12-01 00:00", "to": "2026-12-02 00:00", "events": events}
    response = {"content": [{"type": "text", "text": "fixture"}], "isError": is_error}
    if structured:
        response["structuredContent"] = payload
    provider.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        f"response = {response!r}\n"
        "for line in sys.stdin:\n"
        "    request = json.loads(line)\n"
        "    if 'id' not in request:\n"
        "        continue\n"
        "    method = request['method']\n"
        "    if method == 'initialize':\n"
        "        result = {'protocolVersion': '2025-06-18', 'capabilities': {'tools': {}}, 'serverInfo': {'name': 'calendar-fixture', 'version': '1'}}\n"
        "    elif method == 'tools/list':\n"
        "        result = {'tools': [{'name': 'list_events', 'inputSchema': {'type': 'object', 'properties': {'from': {'type': 'string'}, 'to': {'type': 'string'}, 'days': {'type': 'integer'}, 'calendar': {'type': 'string'}}}}]}\n"
        "    elif method == 'tools/call':\n"
        f"        with open({str(calls)!r}, 'a') as log:\n"
        "            log.write(json.dumps(request['params']) + '\\n')\n"
        "        result = response\n"
        "    else:\n"
        "        result = {}\n"
        "    print(json.dumps({'jsonrpc': '2.0', 'id': request['id'], 'result': result}), flush=True)\n"
    )
    provider.chmod(0o700)
    monkeypatch.setenv("PRODUCTIVITY_APPLE_CALENDAR_MCP", str(provider))
    monkeypatch.setenv("PRODUCTIVITY_CALENDAR", "Productivity")
    monkeypatch.setenv("TZ", "America/La_Paz")
    return calls


def event(**changes):
    return {
        "id": "stable-event-id",
        "calendar": "Productivity",
        "title": "Reading",
        "start": "2026-12-01 09:00",
        "end": "2026-12-01 10:00",
        "all_day": False,
        "recurring": False,
    } | changes


def test_planned_blocks_over_stdio_preserve_identity_and_clip_day(tmp_path, monkeypatch):
    calls = calendar_provider(tmp_path, monkeypatch, [
        event(start="2026-11-30 23:30", end="2026-12-01 01:00", recurring=True,
              occurrence_start="2026-11-30 23:30"),
        event(id="all-day", all_day=True, start="2026-12-01", end="2026-12-02"),
        event(id="ends-at-midnight", start="2026-11-30 22:00", end="2026-12-01 00:00"),
        event(id="next-day", start="2026-12-02 00:00", end="2026-12-02 01:00"),
    ])

    async def exercise():
        async with Client(StdioServerParameters(command=sys.executable, args=["-m", "productivity"], env=dict(os.environ))) as client:
            tools = await client.list_tools()
            assert "list_planned_blocks" in [tool.name for tool in tools.tools]
            result = await client.call_tool("list_planned_blocks", {"date": "2026-12-01"})
            assert not result.is_error
            return result.structured_content

    result = asyncio.run(exercise())
    assert result["status"] == "available", result
    assert result["time_zone"] == "America/La_Paz"
    assert result["day_start"] == "2026-12-01T00:00:00-04:00"
    assert result["day_end"] == "2026-12-02T00:00:00-04:00"
    assert result["blocks"] == [{
        "id": "stable-event-id", "calendar": "Productivity", "title": "Reading",
        "start": "2026-11-30T23:30:00-04:00", "end": "2026-12-01T01:00:00-04:00",
        "clipped_start": "2026-12-01T00:00:00-04:00", "clipped_end": "2026-12-01T01:00:00-04:00",
        "recurring": True, "occurrence_start": "2026-11-30 23:30",
    }]
    assert [json.loads(line) for line in calls.read_text().splitlines()] == [{
        "name": "list_events", "arguments": {"from": "2026-12-01 00:00", "to": "2026-12-02 00:00", "calendar": "Productivity"},
    }]


def test_empty_day_is_available(tmp_path, monkeypatch):
    calendar_provider(tmp_path, monkeypatch, [])
    result = asyncio.run(list_planned_blocks("2026-12-01"))
    assert result["status"] == "available"
    assert result["blocks"] == []


@pytest.mark.parametrize("events", [
    None,
    {},
    [event(id="")],
    [event(all_day="false")],
    [event(end="2026-12-01 08:00")],
    [event(recurring=True)],
    [event(start="not a date")],
    [event(title=None)],
    [event(recurring="false")],
])
def test_malformed_provider_results_are_unavailable(tmp_path, monkeypatch, events):
    calendar_provider(tmp_path, monkeypatch, events)
    result = asyncio.run(list_planned_blocks("2026-12-01"))
    assert result["status"] == "unavailable"
    assert "blocks" not in result


@pytest.mark.parametrize("start,end", [
    ("2026-11-01 01:30", "2026-11-01 02:30"),
    ("2026-03-08 02:30", "2026-03-08 03:30"),
])
def test_uncertain_dst_times_are_unavailable(tmp_path, monkeypatch, start, end):
    calendar_provider(tmp_path, monkeypatch, [event(start=start, end=end)])
    monkeypatch.setenv("TZ", "America/New_York")
    result = asyncio.run(list_planned_blocks(start[:10]))
    assert result["status"] == "unavailable"


def test_provider_failure_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setenv("PRODUCTIVITY_APPLE_CALENDAR_MCP", str(tmp_path / "missing"))
    monkeypatch.setenv("PRODUCTIVITY_CALENDAR", "Productivity")
    result = asyncio.run(list_planned_blocks("2026-12-01"))
    assert result["status"] == "unavailable"


@pytest.mark.parametrize("date", ["20261201", "2026-02-30", "tomorrow"])
def test_invalid_date_does_not_start_provider(tmp_path, monkeypatch, date):
    calls = calendar_provider(tmp_path, monkeypatch, [])
    result = asyncio.run(list_planned_blocks(date))
    assert result["status"] == "unavailable"
    assert not calls.exists()


@pytest.mark.parametrize("options", [{"structured": False}, {"is_error": True}])
def test_provider_error_or_missing_structured_content_is_unavailable(tmp_path, monkeypatch, options):
    calendar_provider(tmp_path, monkeypatch, [], **options)
    result = asyncio.run(list_planned_blocks("2026-12-01"))
    assert result["status"] == "unavailable"
    assert "blocks" not in result


def test_dst_day_preserves_offsets_for_elapsed_minutes(tmp_path, monkeypatch):
    calendar_provider(tmp_path, monkeypatch, [event(start="2026-03-08 01:00", end="2026-03-08 04:00")])
    monkeypatch.setenv("TZ", "America/New_York")
    result = asyncio.run(list_planned_blocks("2026-03-08"))
    assert result["status"] == "available"
    assert result["day_start"] == "2026-03-08T00:00:00-05:00"
    assert result["day_end"] == "2026-03-09T00:00:00-04:00"
    assert result["blocks"][0]["start"] == "2026-03-08T01:00:00-05:00"
    assert result["blocks"][0]["end"] == "2026-03-08T04:00:00-04:00"
