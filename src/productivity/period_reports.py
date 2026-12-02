from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from productivity.areas import AreaCatalog
from productivity.daily_report import markdown_text
from productivity.planned_blocks import timestamp
from productivity.storage import OriginalBlock, WorkSession

LA_PAZ = ZoneInfo("America/La_Paz")
DAY = timedelta(days=1)
ZERO = timedelta()


def midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, LA_PAZ)


@dataclass(frozen=True)
class Period:
    first: date
    stop: date

    @classmethod
    def week(cls, day: date) -> "Period":
        monday = day - timedelta(days=day.weekday())
        return cls(monday, monday + timedelta(days=7))

    @classmethod
    def month(cls, day: date) -> "Period":
        next_month = date(day.year + (day.month == 12), day.month % 12 + 1, 1)
        return cls(day.replace(day=1), next_month)

    @property
    def last(self) -> date:
        return self.stop - DAY

    def weeks(self):
        first = self.first
        while first < self.stop:
            stop = min(self.week(first).stop, self.stop)
            yield Period(first, stop)
            first = stop


@dataclass(frozen=True)
class UnverifiedBlock:
    title: str
    area: str | None
    start: datetime
    end: datetime


@dataclass(frozen=True)
class Comparison:
    planned: dict[str, timedelta]
    recorded: dict[str, timedelta]
    shared: timedelta
    unavailable: set[str]

    @property
    def planned_total(self) -> timedelta | None:
        if self.unavailable:
            return None
        return sum(self.planned.values(), self.shared)

    @property
    def recorded_total(self) -> timedelta:
        return sum(self.recorded.values(), ZERO)


def report_time(value: str | None) -> datetime:
    if value is None:
        return datetime.now(LA_PAZ).replace(second=0, microsecond=0)
    parsed = datetime.fromisoformat(value)
    return parsed.astimezone(LA_PAZ) if parsed.tzinfo else parsed.replace(tzinfo=LA_PAZ)


def unverified_blocks(period: Period, original_blocks: list[OriginalBlock],
                      snapshot: dict | None, catalog: AreaCatalog) -> list[UnverifiedBlock]:
    if snapshot is None:
        return []
    if (snapshot.get("from", period.first.isoformat()) > period.first.isoformat() or
            snapshot.get("to", period.last.isoformat()) < period.last.isoformat()):
        raise ValueError("The Reminders snapshot does not cover the full reporting period")
    items = snapshot["reminders"]
    if not isinstance(items, list):
        raise ValueError("Expected a Reminders list snapshot")
    archived = {block.reminder_id for block in original_blocks}
    unverified = []
    for item in items:
        if item["id"] in archived:
            continue
        plan = item.get("original_plan") or {}
        area = item.get("area") or plan.get("area")
        if area:
            area = catalog.named(area) or area
        if plan.get("start") and plan.get("end"):
            start, end = timestamp(plan["start"]), timestamp(plan["end"])
        elif item.get("start") and item.get("end"):
            start, end = timestamp(item["start"]), timestamp(item["end"])
        elif item.get("issue") and item.get("date"):
            day = date.fromisoformat(item["date"])
            start, end = midnight(day), midnight(day + DAY)
        else:
            continue
        if end <= start:
            raise ValueError("Invalid Reminder range")
        if start < midnight(period.stop) and end > midnight(period.first):
            unverified.append(UnverifiedBlock(item["name"], area, start, end))
    return unverified


def compare(period: Period, cutoff: datetime, blocks: list[OriginalBlock],
            sessions: list[WorkSession], unverified: list[UnverifiedBlock],
            missing_history: set[str] | None = None) -> Comparison:
    first, stop = midnight(period.first), min(cutoff, midnight(period.stop))
    events = defaultdict(Counter)
    planned = defaultdict(timedelta)
    for block in blocks:
        start, end = max(timestamp(block.start), first), min(timestamp(block.end), stop)
        if start < end:
            planned[block.area] += ZERO
            events[start][block.area] += 1
            events[end][block.area] -= 1

    active = Counter()
    shared = ZERO
    previous = first
    for moment, changes in sorted(events.items()):
        elapsed = moment - previous
        if len(active) == 1:
            planned[next(iter(active))] += elapsed
        elif len(active) > 1:
            shared += elapsed
        active.update(changes)
        for area in changes:
            if not active[area]:
                del active[area]
        previous = moment

    recorded = defaultdict(timedelta)
    for session in sessions:
        if period.first <= session.date < period.stop and midnight(session.date) <= cutoff:
            recorded[session.area] += timedelta(minutes=session.minutes)
    unavailable = {
        block.area for block in unverified
        if block.area and max(block.start, first) < min(block.end, stop)
    }
    if missing_history:
        unavailable.update(recorded.keys() & missing_history)
    return Comparison(dict(planned), dict(recorded), shared, unavailable)


def duration(value: timedelta | None, *, signed: bool = False) -> str:
    if value is None:
        return "Unavailable"
    prefix = "−" if value < ZERO else "+" if signed and value > ZERO else ""
    minutes, seconds = divmod(int(abs(value).total_seconds()), 60)
    hours, minutes = divmod(minutes, 60)
    parts = [f"{amount}{unit}" for amount, unit in ((hours, "h"), (minutes, "m"), (seconds, "s")) if amount]
    return prefix + (" ".join(parts) or "0h")


def difference(planned: timedelta | None, recorded: timedelta) -> str:
    return duration(None if planned is None else recorded - planned, signed=True)


def day_label(day: date) -> str:
    return f"{day:%B} {day.day}"


def range_label(first: date, last: date) -> str:
    if first == last:
        return day_label(first)
    last_label = str(last.day) if (first.year, first.month) == (last.year, last.month) else day_label(last)
    if first.year != last.year:
        return f"{day_label(first)}, {first.year} to {last_label}"
    return f"{day_label(first)} to {last_label}"


def area_rows(comparison: Comparison, full: Comparison) -> list[str]:
    rows = []
    areas = set(full.planned) | set(comparison.recorded) | full.unavailable
    for area in sorted(areas, key=lambda name: (name.casefold(), name)):
        planned = None if area in comparison.unavailable else comparison.planned.get(area, ZERO)
        recorded = comparison.recorded.get(area, ZERO)
        rows.append(f"| {markdown_text(area)} | {duration(planned)} | {duration(recorded)} | "
                    f"{difference(planned, recorded)} |")
    if comparison.shared:
        rows.append(f"| Shared planned time | {duration(comparison.shared)} | | |")
    rows.append(subtotal_row("Total", comparison))
    return rows


def subtotal_row(label: str, comparison: Comparison) -> str:
    planned, recorded = comparison.planned_total, comparison.recorded_total
    if label == "Total":
        return f"| **Total** | **{duration(planned)}** | **{duration(recorded)}** | **{difference(planned, recorded)}** |"
    return f"| {label} | {duration(planned)} | {duration(recorded)} | {difference(planned, recorded)} |"


def disruption_line(disruption: dict, catalog: AreaCatalog) -> str:
    original = bool(disruption.get("original_start"))
    start = datetime.fromisoformat(disruption["original_start" if original else "previous_start"])
    end = datetime.fromisoformat(disruption["original_end" if original else "previous_end"])
    end_label = f"{end:%H:%M}" if end.date() == start.date() else f"{day_label(end.date())} at {end:%H:%M}"
    title = markdown_text(disruption["original_label"])
    labels = [day_label(start.date())]
    area = disruption.get("area")
    if area:
        labels.append(markdown_text(catalog.named(area) or area))
    if original:
        labels.append(f"{title}, originally {start:%H:%M} to {end_label}")
    else:
        labels.append(f"{title}, previous slot {start:%H:%M} to {end_label} (original slot unavailable)")
    labels.extend(markdown_text(text) for text in (
        disruption.get("kind", "").capitalize(), disruption["reason"], disruption["details"],
    ) if text)
    return "- " + " · ".join(labels)


def render_period(period: Period, as_of: datetime, blocks: list[OriginalBlock],
                  sessions: list[WorkSession], snapshot: dict | None, *, monthly: bool,
                  achievements: list[dict], disruptions: list[dict], catalog: AreaCatalog) -> str:
    blocks = [replace(block, area=catalog.named(block.area) or block.area) for block in blocks]
    sessions = [replace(session, area=catalog.named(session.area) or session.area) for session in sessions]
    unverified = unverified_blocks(period, blocks, snapshot, catalog)
    full = compare(period, midnight(period.stop), blocks, sessions, unverified)
    missing_history = full.recorded.keys() - full.planned.keys() if snapshot is None else set()
    full = replace(full, unavailable=full.unavailable | missing_history)
    comparison = compare(period, as_of, blocks, sessions, unverified, missing_history)
    if monthly:
        title = f"Monthly report · {period.first:%B %Y}"
    else:
        title = f"Weekly report · {range_label(period.first, period.last)}, {period.last.year}"
    lines = [f"# {title}", ""]
    open_period = as_of < midnight(period.stop)
    if open_period:
        state = "Upcoming" if as_of < midnight(period.first) else "In progress"
        clock = as_of.strftime("%H:%M:%S" if as_of.second else "%H:%M")
        lines.extend([f"**{state} · As of {day_label(as_of.date())} at {clock}, La Paz**", ""])
    planned_column = "Original planned through now" if open_period else "Original planned time"
    lines.extend([f"| Area | {planned_column} | Recorded productive time | Difference |",
                  "| --- | ---: | ---: | ---: |", *area_rows(comparison, full), ""])
    if open_period:
        unit = "month" if monthly else "week"
        lines.extend([f"**Original planned time for the full {unit}** · {duration(full.planned_total)}", ""])
    if monthly:
        lines.extend(["### Weekly subtotals", "",
                      f"| Dates in {period.first:%B} | {planned_column} | Recorded productive time | Difference |",
                      "| --- | ---: | ---: | ---: |"])
        for week in period.weeks():
            lines.append(subtotal_row(range_label(week.first, week.last),
                                      compare(week, as_of, blocks, sessions, unverified, missing_history)))
        lines.extend([subtotal_row("Total", comparison), ""])
    if snapshot is None:
        lines.extend(["Apple Reminders unavailable. Older or uncategorized blocks may be missing.", ""])
    uncategorized = [block for block in unverified if block.area is None]
    if uncategorized:
        lines.extend(["### Uncategorized blocks", ""])
        for block in sorted(uncategorized, key=lambda item: item.start):
            day = max(period.first, block.start.astimezone(LA_PAZ).date())
            lines.append(f"- {day_label(day)} · {markdown_text(block.title)}")
        lines.append("")
    if achievements:
        lines.extend(["### Achievements", ""])
        for achievement in achievements:
            day = date.fromisoformat(achievement["date"])
            labels = [day_label(day)]
            if achievement["areas"]:
                labels.append(", ".join(map(markdown_text, achievement["areas"])))
            if achievement["topic"]:
                labels.append(markdown_text(achievement["topic"]))
            labels.append(markdown_text(achievement["description"]))
            lines.append("- " + " · ".join(labels))
        lines.append("")
    if disruptions:
        lines.extend(["### Schedule disruptions and notes", "",
                      *(disruption_line(disruption, catalog) for disruption in disruptions), ""])
    return "\n".join(lines)
