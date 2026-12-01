from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from html import escape
import re

from productivity.storage import WorkSession


def render_daily_report(work_date: date, sessions: Iterable[WorkSession]) -> str:
    minutes_by_area: dict[str, int] = defaultdict(int)
    for session in sessions:
        minutes_by_area[session.area] += session.minutes
    lines = [
        f"# Daily report: {work_date.isoformat()}",
        "",
        "## Recorded productive time",
        "",
    ]
    lines.extend(
        f"- {markdown_text(area)}: {minutes} minutes"
        for area, minutes in sorted(minutes_by_area.items())
    )
    if not minutes_by_area:
        lines.append("No work sessions recorded.")
    lines.extend(["", f"**Total recorded: {sum(minutes_by_area.values())} minutes**", ""])
    return "\n".join(lines)


def markdown_text(value: str) -> str:
    text = escape(" ".join(value.split()), quote=False)
    return re.sub(r"([\\`*_{}\[\]()#+!|>~-])", r"\\\1", text)
