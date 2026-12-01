import asyncio
import os
from datetime import date as Date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from mcp import Client, StdioServerParameters


async def call_calendar_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    command = os.environ.get("PRODUCTIVITY_APPLE_CALENDAR_MCP", "")
    if not command or not Path(command).is_absolute():
        raise ValueError("Configure PRODUCTIVITY_APPLE_CALENDAR_MCP as an absolute executable path")
    async with asyncio.timeout(15):
        async with Client(StdioServerParameters(command=command, env={"TZ": local_zone().key})) as client:
            result = await client.call_tool(name, arguments)
            if result.is_error:
                raise ValueError("Apple Calendar tool reported an error")
            if not isinstance(result.structured_content, dict):
                raise ValueError("Apple Calendar returned no structured content")
            return result.structured_content


def local_zone() -> ZoneInfo:
    name = os.environ.get("TZ")
    if not name:
        path = str(Path("/etc/localtime").resolve())
        if "/zoneinfo/" not in path:
            raise ValueError("Cannot identify the local time zone; set TZ to an IANA time zone")
        name = path.split("/zoneinfo/", 1)[1]
    return ZoneInfo(name)


def local_datetime(value: str, zone: ZoneInfo) -> datetime:
    naive = datetime.strptime(value, "%Y-%m-%d %H:%M")
    aware = naive.replace(tzinfo=zone)
    if aware.utcoffset() != naive.replace(tzinfo=zone, fold=1).utcoffset():
        raise ValueError("Apple Calendar returned an ambiguous or nonexistent local time")
    if aware.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) != naive:
        raise ValueError("Apple Calendar returned a nonexistent local time")
    return aware


async def list_planned_blocks(date: str) -> dict[str, Any]:
    try:
        day = Date.fromisoformat(date)
        if day.isoformat() != date:
            raise ValueError("date must use YYYY-MM-DD")
        calendar = os.environ.get("PRODUCTIVITY_CALENDAR", "").strip()
        if not calendar:
            raise ValueError("Configure PRODUCTIVITY_APPLE_CALENDAR_MCP and PRODUCTIVITY_CALENDAR")
        zone = local_zone()
        start = local_datetime(f"{day.isoformat()} 00:00", zone)
        end = local_datetime(f"{(day + timedelta(days=1)).isoformat()} 00:00", zone)
        payload = await call_calendar_tool("list_events", {
            "from": start.strftime("%Y-%m-%d %H:%M"),
            "to": end.strftime("%Y-%m-%d %H:%M"),
            "calendar": calendar,
        })
        if not isinstance(payload.get("events"), list):
            raise ValueError("Apple Calendar returned a malformed events list")
        blocks = []
        for event in payload["events"]:
            if not isinstance(event, dict):
                raise ValueError("Apple Calendar returned a malformed event")
            for field in ("id", "calendar", "title", "start", "end"):
                if not isinstance(event.get(field), str) or (field != "title" and not event[field]):
                    raise ValueError(f"Apple Calendar returned an invalid {field}")
            if type(event.get("all_day")) is not bool or type(event.get("recurring")) is not bool:
                raise ValueError("Apple Calendar returned invalid event flags")
            if event["recurring"]:
                local_datetime(event["occurrence_start"], zone)

            if event["all_day"]:
                continue
            event_start = local_datetime(event["start"], zone)
            event_end = local_datetime(event["end"], zone)
            if event_end <= event_start:
                raise ValueError("Apple Calendar returned a nonpositive event duration")
            if event_end <= start or event_start >= end:
                continue
            blocks.append({
                "id": event["id"], "calendar": event["calendar"], "title": event["title"],
                "start": event_start.isoformat(), "end": event_end.isoformat(),
                "clipped_start": max(event_start, start).isoformat(),
                "clipped_end": min(event_end, end).isoformat(),
                "recurring": event["recurring"],
                "occurrence_start": event.get("occurrence_start"),
            })
        return {
            "status": "available", "date": date, "calendar": calendar,
            "time_zone": zone.key, "day_start": start.isoformat(), "day_end": end.isoformat(),
            "blocks": sorted(blocks, key=lambda block: (block["start"], block["id"])),
        }
    except Exception as error:
        while isinstance(error, BaseExceptionGroup):
            error = error.exceptions[0]
        return {"status": "unavailable", "date": date, "reason": str(error) or type(error).__name__}
