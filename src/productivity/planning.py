import re
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, time, timedelta
from uuid import uuid4

from productivity.areas import area_catalog, read_area_catalog, register_plan_areas
from productivity.daily_report import markdown_text
from productivity.planned_blocks import local_datetime, local_zone
from productivity.storage import WorkSessionStore

CLOCK = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d", re.ASCII)
PLAN_ID = re.compile(r"[0-9a-f]{32}")


@dataclass(frozen=True)
class DayBlock:
    start: str
    end: str
    title: str
    area: str | None
    topic: str | None


def optional_text(value: object, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Enter a nonempty {field}")
    return value.strip()


def read_day_blocks(day: date, draft: dict) -> list[DayBlock]:
    entries = draft["blocks"]
    if not isinstance(entries, list) or not entries:
        raise ValueError("Include at least one block in the day plan")
    zone = local_zone()
    blocks = []
    slots = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Each day plan block must be an object")
        start = entry.get("start")
        end = entry.get("end")
        if not isinstance(start, str) or not isinstance(end, str) or not (
            CLOCK.fullmatch(start) and CLOCK.fullmatch(end) and start != end
        ):
            raise ValueError("Enter distinct start and end times in 24-hour HH:MM format")
        title = optional_text(entry.get("title"), "activity title")
        if title is None:
            raise ValueError("Enter an activity title")
        end_day = day + timedelta(days=1) if end < start else day
        local_datetime(datetime.combine(day, time.fromisoformat(start)), zone)
        local_datetime(datetime.combine(end_day, time.fromisoformat(end)), zone)
        if (start, title) in slots:
            raise ValueError(f"More than one block uses {title} at {start}")
        slots.add((start, title))
        blocks.append(DayBlock(start, end, title, optional_text(entry.get("area"), "area"),
                               optional_text(entry.get("topic"), "topic")))
    return sorted(blocks, key=lambda block: block.start)


def preview_day_plan(store: WorkSessionStore, day: date, draft: dict) -> dict:
    blocks = read_day_blocks(day, draft)
    catalog = area_catalog(store)
    new_areas: dict[str, str] = {}
    unresolved = []
    previewed = []
    lines = [f"# Day plan for {day.isoformat()}", ""]
    for block in blocks:
        topic_areas = catalog.for_topic(block.topic) if block.topic else ()
        area = block.area
        if area is None and len(topic_areas) == 1:
            area = topic_areas[0]

        label = f"- {block.start}–{block.end}"
        if block.end < block.start:
            label += " (next day)"
        label += f" · {markdown_text(block.title)}"
        if area is None:
            existing = topic_areas or catalog.areas
            a_new_area = block.topic or block.title
            unresolved.append({
                "title": block.title, "start": block.start, "suggested_areas": list(existing),
                "suggested_new_area": a_new_area if not existing else None,
            })
            suggestions = ", ".join(map(markdown_text, existing))
            label += f" · Choose an area from {suggestions} or name a new one." if suggestions else (
                f" · Choose an area or create {markdown_text(a_new_area)}."
            )
        else:
            known = catalog.named(area)
            area = known or new_areas.setdefault(area.casefold(), area)
            label += f" · {markdown_text(area)}"
            if known is None:
                label += " (new area)"
        if block.topic:
            label += f" · {markdown_text(block.topic)}"
        lines.append(label)
        previewed.append(asdict(replace(block, area=area)))

    return {
        "status": "needs_area" if unresolved else "ready",
        "plan_id": uuid4().hex,
        "date": day.isoformat(),
        "blocks": previewed,
        "new_areas": list(new_areas.values()),
        "unresolved": unresolved,
        "markdown": "\n".join(lines) + "\n",
    }


def approve_day_plan(store: WorkSessionStore, preview: dict) -> dict:
    if preview.get("status") != "ready":
        raise ValueError("Resolve the missing areas and preview the day plan before approving it")
    plan_id = preview.get("plan_id")
    if not isinstance(plan_id, str) or not PLAN_ID.fullmatch(plan_id):
        raise ValueError("Use the plan ID from the reviewed preview")
    day = date.fromisoformat(preview["date"])
    if day.isoformat() != preview["date"]:
        raise ValueError("Use a valid YYYY-MM-DD date")
    blocks = read_day_blocks(day, preview)
    proposed = preview["new_areas"]
    named_areas = {block.area for block in blocks if block.area is not None}
    if not isinstance(proposed, list) or any(not isinstance(name, str) or name not in named_areas for name in proposed):
        raise ValueError("Preview the new areas before approving them")

    with store.connect(write=True) as db:
        db.execute("BEGIN IMMEDIATE")
        catalog = read_area_catalog(db)
        approved = []
        associations = []
        for block in blocks:
            if block.area is None:
                raise ValueError(f"Choose an area for {block.title} before approving it")
            canonical = catalog.named(block.area)
            if canonical is None and block.area not in proposed:
                raise ValueError(f"Preview {block.area} as a new area before approving it")
            area = canonical or block.area
            approved.append(asdict(replace(block, area=area)))
            associations.append((area, block.topic))
        register_plan_areas(db, associations)
    return {"status": "approved", "plan_id": plan_id, "date": day.isoformat(), "blocks": approved, "new_areas": proposed}
