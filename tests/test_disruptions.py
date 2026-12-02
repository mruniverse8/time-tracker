import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest

from productivity import disruptions
from productivity.storage import OriginalBlock, WorkSessionStore


START = "2026-12-01T13:00:00.000Z"
END = "2026-12-01T14:00:00.000Z"


def test_interruption_remains_on_original_date_with_calendar_unavailable(cli):
    args = ("interrupt", "Reading", START, END, "Urgent call", "--details", "Family", "--reminder-id", "reading")
    saved = cli(*args)
    assert cli(*args) == saved
    assert saved["status"] == "pending"
    assert saved["original_start"] == "2026-12-01T09:00:00-04:00"
    assert saved["affected_dates"] == ["2026-12-01"]
    assert cli("interruptions", "2026-12-02")["interruptions"] == []
    assert [row["id"] for row in cli("pending", "reading")["interruptions"]] == [saved["id"]]
    report = cli("report", "2026-12-01")["markdown"]
    assert "Urgent call. Family" in report
    assert "Urgent call" not in cli("report", "2026-12-02")["markdown"]


def test_interruption_without_reschedule_or_link_refreshes_existing_report(cli, tmp_path):
    cli("report", "2026-12-01", "--save")
    saved = cli("interrupt", "Reading", START, END, "Skipped")
    assert saved["status"] == "recorded"
    assert cli("pending")["interruptions"] == []
    cli("refresh", "2026-12-01")
    assert "Skipped" in (tmp_path / "reports" / "2026-12-01.md").read_text()


def test_annotation_updates_status_only_after_confirmation(cli):
    saved = cli("interrupt", "Reading", START, END, "Call", "--reminder-id", "reading")
    cli("annotation-verified", "-", data={"status": "pending", "interruption_id": saved["id"]}, ok=False)
    assert len(cli("pending")["interruptions"]) == 1
    proof = {"status": "annotated", "interruption_id": saved["id"]}
    cli("annotation-verified", "-", data=proof)
    cli("annotation-verified", "-", data=proof)
    assert cli("pending")["interruptions"] == []
    assert cli("interruptions", "2026-12-01")["interruptions"][0]["status"] == "annotated"


def test_concurrent_interruptions_keep_each_record(cli):
    def record(reason):
        return cli("interrupt", "Reading", START, END, reason, "--reminder-id", "reading")

    with ThreadPoolExecutor() as workers:
        saved = list(workers.map(record, ["Call", "Emergency", "Other work", "Call"]))
    assert len({row["id"] for row in saved}) == 3
    assert len(cli("interruptions", "2026-12-01")["interruptions"]) == 3


def test_backup_preserves_rows_and_legacy_pending_annotations(tracker, tmp_path):
    cli, destination = tracker
    legacy = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(legacy) as db:
        db.executescript("""
            CREATE TABLE work_sessions (id INTEGER PRIMARY KEY, area TEXT, date TEXT, minutes INTEGER);
            INSERT INTO work_sessions VALUES (7, 'Reading', '2026-12-01', 40);
            CREATE TABLE daily_recap_revisions (id INTEGER PRIMARY KEY, date TEXT, text TEXT);
            INSERT INTO daily_recap_revisions VALUES (1, '2026-12-01', 'Old'), (2, '2026-12-01', 'New');
            CREATE TABLE disruptions (id TEXT PRIMARY KEY, original_date TEXT, payload TEXT, status TEXT);
            INSERT INTO disruptions VALUES ('old-id', '2026-12-01', '{"moved_event_id": "old-event"}', 'pending');
        """)
    before = legacy.read_bytes()
    assert "database is missing" in cli("sessions", "2026-12-01", ok=False).stderr
    assert not destination.exists()
    result = cli("backup", legacy, "--pause-writes")
    assert result["counts"] == {"work_sessions": 1, "daily_recap_revisions": 2, "disruptions": 1, "pending_annotations": 1}
    assert cli("pending")["interruptions"] == [{"id": "old-id", "moved_event_id": "old-event", "status": "pending"}]
    assert cli("recap", "2026-12-01")["text"] == "New"
    assert cli("sessions", "2026-12-01")["sessions"][0]["id"] == 7
    assert legacy.read_bytes() == before
    cli("backup", legacy, ok=False)


def test_period_disruptions_keep_the_original_slot_through_move_and_cancellation(tmp_path, monkeypatch):
    monkeypatch.setenv("TZ", "America/La_Paz")
    store = WorkSessionStore(tmp_path / "tracker.sqlite3")
    store.initialize()
    original = OriginalBlock("reading", "ML", "Reading", START, END)
    store.record_original_blocks([original])
    first = date(2026, 12, 1)
    next_week = date(2026, 12, 8)
    moved_slot = {"start": "2026-12-08T15:00:00.000Z", "end": "2026-12-08T16:00:00.000Z"}
    moved = {
        "status": "saved", "reminder": {"id": "reading", **moved_slot},
        "schedule_change": {
            "kind": "moved", "from": {"start": START, "end": END}, "to": moved_slot, "reason": "", "details": "",
        },
    }
    assert disruptions.record_schedule_change(store, moved) == disruptions.record_schedule_change(store, moved)
    disruptions.record_disruption(store, "Reading", START, END, "Other task", "Stopped early", "reading")
    canceled = {
        "status": "saved", "reminder": {"id": "reading", "canceled": True, "due": None},
        "schedule_change": {
            "kind": "canceled", "from": moved_slot, "reason": "Other", "details": "Reviewer unavailable",
        },
    }
    disruptions.record_schedule_change(store, canceled)
    entries = disruptions.list_period_disruptions(store, first, first)
    assert {(item.get("kind"), item["reason"]) for item in entries} == {
        ("moved", ""), (None, "Other task"), ("canceled", "Other"),
    }
    assert {item["area"] for item in entries} == {"ML"}
    assert {item["original_start"] for item in entries} == {"2026-12-01T09:00:00-04:00"}
    assert disruptions.list_period_disruptions(store, next_week, next_week) == []
    assert store.record_original_blocks([original]) == [original]

    correction = disruptions.correct_original_block(store, "reading", "2026-12-09T09:00", "2026-12-09T11:00")
    assert (correction.start, correction.end) == ("2026-12-09T13:00:00+00:00", "2026-12-09T15:00:00+00:00")
    assert store.record_original_blocks([original]) == [correction]
    assert disruptions.list_period_disruptions(store, first, first) == []
    corrected_day = date(2026, 12, 9)
    updated_entries = disruptions.list_period_disruptions(store, corrected_day, corrected_day)
    assert len(updated_entries) == 3
    assert {item["original_end"] for item in updated_entries} == {"2026-12-09T11:00:00-04:00"}
    with pytest.raises(ValueError, match="No original plan"):
        disruptions.correct_original_block(store, "legacy", "2026-12-09T09:00", "2026-12-09T11:00")
