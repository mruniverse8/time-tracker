import hashlib
import json
import re
from datetime import date, datetime, timezone

from productivity.planned_blocks import local_datetime, local_zone
from productivity.storage import DISRUPTIONS_SCHEMA, WorkSessionStore, table_exists


def original_time(value: str) -> datetime:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?", value):
        raise ValueError("Enter the original times as ISO date-times, with optional UTC offsets")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = local_datetime(parsed, local_zone())
    return parsed.astimezone(local_zone())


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
    identifier = hashlib.sha256(json.dumps(key).encode()).hexdigest()
    with store.connect(write=True) as db:
        db.execute("BEGIN IMMEDIATE")
        if not table_exists(db, "disruptions"):
            db.execute(DISRUPTIONS_SCHEMA)
        db.execute(
            "INSERT OR IGNORE INTO disruptions VALUES (?, ?, ?, ?)",
            (identifier, start.date().isoformat(), json.dumps(data), "pending" if reminder_id else "recorded"),
        )
        saved = db.execute("SELECT * FROM disruptions WHERE id = ?", (identifier,)).fetchone()
    return {**disruption_data(saved), "affected_dates": [saved["original_date"]]}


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
