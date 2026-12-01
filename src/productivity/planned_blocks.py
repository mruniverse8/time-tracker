import os
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


def local_zone() -> ZoneInfo:
    name = os.environ.get("TZ")
    if not name:
        path = str(Path("/etc/localtime").resolve())
        if "/zoneinfo/" not in path:
            raise ValueError("Cannot identify the local time zone. Set TZ to an IANA time zone")
        name = path.split("/zoneinfo/", 1)[1]
    return ZoneInfo(name)


def local_datetime(value: datetime, zone: ZoneInfo) -> datetime:
    aware = value.replace(tzinfo=zone)
    if aware.utcoffset() != value.replace(tzinfo=zone, fold=1).utcoffset():
        raise ValueError("The local time is ambiguous or nonexistent because of a clock change")
    return aware


def timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Reminder times must include a UTC offset")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class PlannedBlock:
    id: str
    title: str
    start: datetime
    end: datetime
    completed: bool


def planned_blocks(day: date, snapshot: dict) -> list[PlannedBlock]:
    iso_day = day.isoformat()
    if not snapshot.get("from", iso_day) <= iso_day <= snapshot.get("to", iso_day):
        raise ValueError(f"The Reminders snapshot does not cover {iso_day}")
    zone = local_zone()
    lower = datetime.combine(day, time.min, zone).astimezone(timezone.utc)
    upper = datetime.combine(day + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
    reminders = snapshot["reminders"]
    if not isinstance(reminders, list):
        raise ValueError("Expected a Reminders list snapshot")
    blocks = {}
    for reminder in reminders:
        if not reminder["start"] and not reminder["end"]:
            continue
        start, end = timestamp(reminder["start"]), timestamp(reminder["end"])
        if end <= start or not isinstance(reminder["completed"], bool):
            raise ValueError("Invalid reminder range or completion status")
        if start >= upper or end <= lower:
            continue
        block = PlannedBlock(
            reminder["id"], reminder["name"],
            max(start, lower).astimezone(zone), min(end, upper).astimezone(zone),
            reminder["completed"],
        )
        if block.id in blocks and blocks[block.id] != block:
            raise ValueError(f"Conflicting records for Reminder {block.id}")
        blocks[block.id] = block
    return sorted(blocks.values(), key=lambda block: (block.start.timestamp(), block.id))


def planned_minutes(blocks: list[PlannedBlock]) -> int:
    intervals = sorted((block.start.timestamp(), block.end.timestamp()) for block in blocks)
    total = 0.0
    previous_end = float("-inf")
    for start, end in intervals:
        total += max(0, end - max(start, previous_end))
        previous_end = max(end, previous_end)
    return int(total // 60)


def range_label(block: PlannedBlock) -> str:
    start = block.start.strftime("%H:%M")
    end = "24:00" if block.end.date() > block.start.date() else block.end.strftime("%H:%M")
    if block.start.utcoffset() != block.end.utcoffset():
        return f"{start} {block.start.tzname()}–{end} {block.end.tzname()}"
    return f"{start}–{end}"
