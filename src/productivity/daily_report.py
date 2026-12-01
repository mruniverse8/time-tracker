from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, timezone
import re
from html import escape
from typing import Any

from productivity.storage import WorkSession


def render_daily_report(
    work_date: date,
    sessions: Iterable[WorkSession],
    planned: dict[str, Any],
    disruptions: list[dict[str, Any]],
    recap: str | None = None,
) -> str:
    minutes_by_area: dict[str, int] = defaultdict(int)
    for session in sessions:
        minutes_by_area[session.area] += session.minutes
    lines = [
        f"# Daily report: {work_date.isoformat()}",
        "",
        "## Planned time",
        "",
    ]
    if planned["status"] == "available":
        lines.append(f"**Total planned: {planned_minutes(planned['blocks'])} minutes**")
    elif planned["status"] == "disabled":
        lines.append("Apple Calendar MCP is disabled. Planned time is unavailable.")
    else:
        lines.append("Apple Calendar unavailable. Planned time could not be loaded.")
    lines.extend(["", "## Recorded productive time", ""])
    lines.extend(
        f"- {markdown_text(area)}: {minutes} minutes"
        for area, minutes in sorted(minutes_by_area.items())
    )
    if not minutes_by_area:
        lines.append("No work sessions recorded.")
    lines.extend(["", f"**Total recorded: {sum(minutes_by_area.values())} minutes**", ""])
    if disruptions:
        lines.extend(["## Schedule disruptions", ""])
        for disruption in disruptions:
            label = markdown_text(disruption["original_label"])
            start = disruption["original_start"].replace("T", " ")
            end = disruption["original_end"].replace("T", " ")
            reason = markdown_text(disruption["reason"])
            details = markdown_text(disruption["details"])
            entry = f"- {label} from {start} to {end}. {reason}"
            if details:
                entry += f". {details}"
            lines.append(entry)
        lines.append("")
    if recap is not None:
        lines.extend(["## Daily recap", "", markdown_prose(recap), ""])
    return "\n".join(lines)


def markdown_text(value: str) -> str:
    text = escape(" ".join(value.split()), quote=False)
    return re.sub(r"([\\`*_{}\[\]()#+!|>~-])", r"\\\1", text)


def markdown_prose(value: str) -> str:
    text = escape(value.replace("\r\n", "\n").replace("\r", "\n"), quote=False)
    text = re.sub(r"([\\`*_{}\[\]()#+!|>~.=\-])", r"\\\1", text)
    return re.sub(
        r"^[ \t]+",
        lambda match: "".join(f"&#{ord(character)};" for character in match[0]),
        text,
        flags=re.MULTILINE,
    )


def planned_minutes(blocks: Iterable[dict[str, Any]]) -> int:
    intervals = sorted(
        (
            datetime.fromisoformat(block["clipped_start"]).astimezone(timezone.utc),
            datetime.fromisoformat(block["clipped_end"]).astimezone(timezone.utc),
        )
        for block in blocks
    )
    total_seconds = 0.0
    previous_end = None
    for start, end in intervals:
        uncovered_start = max(start, previous_end) if previous_end is not None else start
        if end > uncovered_start:
            total_seconds += (end - uncovered_start).total_seconds()
        previous_end = max(end, previous_end) if previous_end is not None else end
    return int(total_seconds // 60)
