from collections import defaultdict
from collections.abc import Iterable
from datetime import date
import re
from html import escape
from typing import Any

from productivity.planned_blocks import PlannedBlock, planned_minutes, range_label
from productivity.storage import WorkSession


def render_daily_report(
    work_date: date,
    sessions: Iterable[WorkSession],
    planned: list[PlannedBlock] | None,
    disruptions: list[dict[str, Any]],
    recap: str | None = None,
    issues: Iterable[str] = (),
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
    if planned is None:
        lines.append("Apple Reminders unavailable. Planned time could not be loaded.")
    else:
        lines.append(f"**Total planned: {planned_minutes(planned)} minutes**")
        for block in planned:
            status = "complete" if block.completed else "open"
            lines.append(f"- {range_label(block)} {markdown_text(block.title)} ({status})")
        for issue in issues:
            lines.append(f"- {markdown_text(issue)}")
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
            if "original_label" not in disruption:
                continue
            label = markdown_text(disruption["original_label"])
            original = bool(disruption.get("original_start"))
            prefix = "original" if original else "previous"
            start = disruption[prefix + "_start"].replace("T", " ")
            end = disruption[prefix + "_end"].replace("T", " ")
            reason = markdown_text(disruption["reason"])
            details = markdown_text(disruption["details"])
            kind = disruption.get("kind", "").capitalize()
            slot = f"from {start} to {end}" if original else f"previously {start} to {end} (original slot unavailable)"
            entry = [f"- {label} {slot}", kind, reason, details]
            lines.append(". ".join(part for part in entry if part))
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
