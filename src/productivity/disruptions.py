import hashlib
import json
import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from productivity.planned_blocks import local_datetime, local_zone, timestamp
from productivity.storage import DISRUPTIONS_SCHEMA, OriginalBlock, WorkSessionStore, table_exists

LA_PAZ = ZoneInfo("America/La_Paz")


def original_time(value: str, zone: ZoneInfo | None = None) -> datetime:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?", value):
        raise ValueError("Enter the original times as ISO date-times, with optional UTC offsets")
    parsed = datetime.fromisoformat(value)
    zone = zone or local_zone()
    if parsed.tzinfo is None:
        parsed = local_datetime(parsed, zone)
    return parsed.astimezone(zone)


def disruption_data(row) -> dict:
    return {"id": row["id"], **json.loads(row["payload"]), "status": row["status"]}


def list_disruptions(store: WorkSessionStore, day: date | None = None, reminder_id: str | None = None) -> list[dict]:
    with store.connect() as db:
        if not table_exists(db, "disruptions"):
            return []
        if day is not None:
            rows = db.execute("SELECT * FROM disruptions WHERE original_date = ? ORDER BY id", (day.isoformat(),)).fetchall()
        else:
            rows = db.execute("SELECT * FROM disruptions WHERE status = 'pending' ORDER BY original_date, id").fetchall()
    data = [disruption_data(row) for row in rows]
    return [item for item in data if reminder_id is None or item.get("reminder_id") == reminder_id]


def list_period_disruptions(store: WorkSessionStore, start_date: date, end_date: date) -> list[dict]:
    with store.connect() as db:
        db.execute("BEGIN")
        if not table_exists(db, "disruptions"):
            return []
        rows = db.execute("SELECT id, payload, status FROM disruptions").fetchall()
        originals = {}
        if table_exists(db, "original_blocks"):
            originals = {
                row["reminder_id"]: row
                for row in db.execute("SELECT reminder_id, area, title, start, end FROM original_blocks")
            }

    entries = []
    for row in rows:
        entry = disruption_data(row)
        if not isinstance(entry.get("original_label"), str):
            continue
        plan = originals.get(entry.get("reminder_id"))
        if plan is not None:
            entry.update(area=plan["area"], original_label=plan["title"],
                         original_start=plan["start"], original_end=plan["end"])
        prefix = "original" if entry.get("original_start") else "previous"
        start_value, end_value = entry.get(prefix + "_start"), entry.get(prefix + "_end")
        if not isinstance(start_value, str) or not isinstance(end_value, str):
            continue
        start = original_time(start_value, LA_PAZ)
        if start_date <= start.date() <= end_date:
            entry[prefix + "_start"] = start.isoformat()
            entry[prefix + "_end"] = original_time(end_value, LA_PAZ).isoformat()
            entries.append(entry)
    return sorted(entries, key=lambda entry: (
        entry.get("original_start") or entry["previous_start"], entry["original_label"], entry["id"],
    ))


def correct_original_block(store: WorkSessionStore, reminder_id: str, start: str, end: str) -> OriginalBlock:
    corrected_start = original_time(start, LA_PAZ).astimezone(timezone.utc)
    corrected_end = original_time(end, LA_PAZ).astimezone(timezone.utc)
    if corrected_end <= corrected_start:
        raise ValueError("The corrected end must be after the corrected start")
    with store.connect(write=True) as db:
        row = None
        if table_exists(db, "original_blocks"):
            row = db.execute(
                "UPDATE original_blocks SET start = ?, end = ? WHERE reminder_id = ? "
                "RETURNING reminder_id, area, title, start, end",
                (corrected_start.isoformat(), corrected_end.isoformat(), reminder_id),
            ).fetchone()
        if row is None:
            raise ValueError(f"No original plan is recorded for Reminder {reminder_id}")
        return OriginalBlock(**row)


def save_disruption(db, key: list, data: dict, day: date, status: str) -> dict:
    identifier = hashlib.sha256(json.dumps(key).encode()).hexdigest()
    if not table_exists(db, "disruptions"):
        db.execute(DISRUPTIONS_SCHEMA)
    db.execute(
        "INSERT OR IGNORE INTO disruptions VALUES (?, ?, ?, ?)",
        (identifier, day.isoformat(), json.dumps(data), status),
    )
    saved = db.execute("SELECT * FROM disruptions WHERE id = ?", (identifier,)).fetchone()
    return {**disruption_data(saved), "affected_dates": [saved["original_date"]]}


def record_disruption(
    store: WorkSessionStore, label: str, original_start: str, original_end: str,
    reason: str, details: str, reminder_id: str | None,
) -> dict:
    start, end = original_time(original_start), original_time(original_end)
    if end.astimezone(timezone.utc) <= start.astimezone(timezone.utc):
        raise ValueError("The original end must be after the start")
    if not label.strip() or not reason.strip() or (reminder_id is not None and not reminder_id.strip()):
        raise ValueError("An interruption needs a label and reason, and any supplied Reminder ID must be nonempty")
    data = {
        "reminder_id": reminder_id, "original_label": label,
        "original_start": start.isoformat(), "original_end": end.isoformat(),
        "reason": reason, "details": details,
    }
    key = [reminder_id, label, start.astimezone(timezone.utc).isoformat(),
           end.astimezone(timezone.utc).isoformat(), reason, details]
    with store.connect(write=True) as db:
        db.execute("BEGIN IMMEDIATE")
        return save_disruption(db, key, data, start.date(), "pending" if reminder_id else "recorded")


def change_range(slot: dict) -> tuple[datetime, datetime]:
    start, end = timestamp(slot["start"]), timestamp(slot["end"])
    if end <= start:
        raise ValueError("Schedule change ranges must be increasing")
    return start, end


def record_schedule_change(store: WorkSessionStore, receipt: dict) -> dict | None:
    change = receipt.get("schedule_change")
    if change is None or receipt.get("status") != "saved":
        return None
    reminder = receipt["reminder"]
    reminder_id, kind = reminder["id"], change["kind"]
    reason, details = change["reason"], change["details"]
    if not all(isinstance(value, str) for value in (reminder_id, reason, details)) or not reminder_id.strip():
        raise ValueError("A verified schedule change must include a Reminder ID and text notes")
    source = change_range(change["from"])
    destination = None
    if kind == "moved":
        destination = change_range(change["to"])
        if destination == source or destination != change_range(reminder) or reminder.get("canceled"):
            raise ValueError("The verified Reminder does not match the move")
    elif kind != "canceled" or reminder.get("canceled") is not True or reminder.get("due") is not None:
        raise ValueError("Expected a verified move or cancellation")

    with store.connect(write=True) as db:
        db.execute("BEGIN IMMEDIATE")
        data = {
            "reminder_id": reminder_id, "kind": kind, "reason": reason, "details": details,
        }
        plan = None
        if table_exists(db, "original_blocks"):
            plan = db.execute(
                "SELECT area, title, start, end FROM original_blocks WHERE reminder_id = ?", (reminder_id,),
            ).fetchone()
        if plan is None:
            if not (reason or details):
                return None
            start, end = (instant.astimezone(LA_PAZ) for instant in source)
            title = reminder["name"]
            if not isinstance(title, str) or not title.strip():
                raise ValueError("A verified schedule change must include the activity title")
            data.update(original_label=title, previous_start=start.isoformat(), previous_end=end.isoformat())
        else:
            start = original_time(plan["start"], LA_PAZ)
            end = original_time(plan["end"], LA_PAZ)
            data.update(original_label=plan["title"], original_start=start.isoformat(),
                        original_end=end.isoformat(), area=plan["area"])
        key = ["schedule", reminder_id, kind, [point.isoformat() for point in source],
               [point.isoformat() for point in destination] if destination else None, reason, details]
        return save_disruption(db, key, data, start.date(), "recorded")


def mark_annotated(store: WorkSessionStore, proof: dict) -> dict:
    if proof.get("status") != "annotated" or not proof.get("interruption_id"):
        raise ValueError("Expected verification from the Calendar annotation command")
    identifier = proof["interruption_id"]
    with store.connect(write=True) as db:
        db.execute("BEGIN IMMEDIATE")
        saved = db.execute("SELECT * FROM disruptions WHERE id = ?", (identifier,)).fetchone()
        if not saved or not disruption_data(saved).get("reminder_id"):
            raise ValueError("Could not find an interruption linked to a Reminder")
        db.execute("UPDATE disruptions SET status = 'annotated' WHERE id = ?", (identifier,))
    return {**disruption_data(saved), "status": "annotated", "affected_dates": [saved["original_date"]]}
