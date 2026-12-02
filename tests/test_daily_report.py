import json

import pytest


def test_daily_report_groups_saved_sessions_and_escapes_area(cli):
    day = "2026-12-01"
    cli("log", day, 30, "Physics")
    cli("log", day, 15, "Physics")
    cli("log", day, 20, "[Other] <script>")
    cli("log", "2026-12-02", 99, "Tomorrow")
    report = cli("report", day)["markdown"]
    assert "Apple Reminders unavailable" in report
    assert "Physics: 45 minutes" in report
    assert "\\[Other\\] &lt;script&gt;: 20 minutes" in report
    assert "Total recorded: 65 minutes" in report
    assert "Tomorrow" not in report


@pytest.mark.parametrize("day", ["20261201", "2026-02-30", "tomorrow"])
def test_report_requires_an_explicit_date(cli, day):
    cli("report", day, ok=False)


def test_report_counts_union_and_completion_separate_from_work(cli, remind):
    snapshot = {"reminders": [
        remind("long", "2026-12-02T03:00:00Z", "2026-12-02T05:00:00Z", completed=True),
        remind("overlap", "2026-12-02T03:30:00Z", "2026-12-02T06:30:00Z"),
        {"id": "untimed", "start": None, "end": None, "name": "Untimed task"},
    ]}
    previous = cli("report", "2026-12-01", "--reminders", "-", data=snapshot)["markdown"]
    next_day = cli("report", "2026-12-02", "--reminders", "-", data=snapshot)["markdown"]
    assert "Total planned: 60 minutes" in previous
    assert "Total planned: 150 minutes" in next_day
    assert "23:00–24:00 long (complete)" in previous
    assert "00:00–02:30 overlap (open)" in next_day
    assert "Total recorded: 0 minutes" in next_day
    assert "Untimed task" not in previous + next_day


def test_cross_date_move_refreshes_both_reports_and_only_existing_files(cli, remind, tmp_path):
    source, destination = "2026-12-01", "2026-12-02"
    before = {"reminders": [remind("read", "2026-12-01T13:00:00Z", "2026-12-01T14:00:00Z")]}
    after = {"reminders": [remind("read", "2026-12-02T13:00:00Z", "2026-12-02T14:00:00Z")]}
    saved = tmp_path / "reports" / (source + ".md")
    cli("report", source, "--save", "--reminders", "-", data=before)
    assert "Total planned: 60 minutes" in saved.read_text()
    cli("recap", source, "--save", "Original prose.\n\n**Planned activities**\n- 09:00–10:00 read\n")
    receipt = tmp_path / "change.json"
    receipt.write_text(json.dumps({"status": "saved", "affected_dates": [source, destination]}))
    result = cli("refresh", "--change", receipt, "--reminders", "-", data=after)
    assert [report["date"] for report in result["reports"]] == [source, destination]
    assert "Total planned: 0 minutes" in saved.read_text()
    assert "Total planned: 60 minutes" in result["reports"][1]["markdown"]
    assert not (saved.parent / (destination + ".md")).exists()
    assert cli("recap", source)["text"] == "Original prose.\n\n**Planned activities**\n"
    assert cli("recap", destination)["text"] == "**Planned activities**\n- 09:00–10:00 read\n"


@pytest.mark.parametrize(("day", "start", "end", "minutes"), [
    ("2026-03-08", "2026-03-08T06:30:00Z", "2026-03-08T08:30:00Z", 120),
    ("2026-11-01", "2026-11-01T05:30:00Z", "2026-11-01T06:30:00Z", 60),
    ("2026-11-01", "2026-11-01T03:00:00Z", "2026-11-02T06:00:00Z", 1500),
])
def test_report_counts_elapsed_minutes_across_dst(cli, remind, monkeypatch, day, start, end, minutes):
    monkeypatch.setenv("TZ", "America/New_York")
    report = cli("report", day, "--reminders", "-", data={"reminders": [remind("dst", start, end)]})
    assert f"Total planned: {minutes} minutes" in report["markdown"]


def test_read_only_report_preserves_database_and_saved_report(tracker, tmp_path):
    cli, db = tracker
    cli("init")
    cli("log", "2026-12-01", 30, "Writing")
    cli("recap", "2026-12-01", "--save", "Notes")
    cli("report", "2026-12-01", "--save")
    saved = tmp_path / "reports" / "2026-12-01.md"
    original = saved.read_bytes()
    before = db.read_bytes()
    assert "Total planned: 0 minutes" in cli(
        "report", "2026-12-01", "--reminders", "-", data={"reminders": []}
    )["markdown"]
    assert db.read_bytes() == before
    assert saved.read_bytes() == original


def test_refresh_does_not_erase_recap_when_reminders_are_unavailable(cli, tmp_path):
    day = "2026-12-01"
    recap = "Notes\n\nPlanned activities\n\n09:00–10:00 Reading\n"
    cli("recap", day, "--save", recap)
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps({"status": "saved", "affected_dates": [day]}))
    refreshed = cli("refresh", "--change", receipt)["reports"][0]
    assert refreshed["warnings"]
    assert "Apple Reminders unavailable" in refreshed["markdown"]
    assert cli("recap", day)["text"] == recap


def test_refresh_keeps_first_verified_original_plan_across_retries(cli, remind, tmp_path):
    day = "2026-12-01"
    cli("log", day, 30, "ML")
    metadata = {
        "area": "ML", "title": 'Train "baseline"',
        "start": "2026-12-01T14:00:00.000Z", "end": "2026-12-01T15:30:00.000Z",
    }
    reminder = remind("r1", metadata["start"], metadata["end"], metadata["title"])
    reminder["original_plan"] = metadata
    receipt = tmp_path / "change.json"
    receipt.write_text(json.dumps({
        "status": "uncertain", "affected_dates": [], "saved": [], "reminder": reminder,
    }))
    result = cli("refresh", day, "--change", receipt, "--reminders", "-", data={"reminders": [reminder]})
    assert "original_blocks" not in result

    invalid = {**reminder, "original_plan": {**metadata, "area": "Wrong area"}}
    receipt.write_text(json.dumps({
        "status": "saved", "affected_dates": [], "saved": [{"reminder": invalid}],
    }))
    assert "must include affected dates" in cli("refresh", day, "--change", receipt, ok=False).stderr
    receipt.write_text(json.dumps({
        "status": "saved", "affected_dates": [day],
        "saved": [{"reminder": reminder, "calendar": {"status": "pending"}}],
    }))
    cli("refresh", "--change", receipt, "--reminders", tmp_path / "missing.json", ok=False)
    expected = {
        "reminder_id": "r1", "area": "ML", "title": 'Train "baseline"',
        "start": "2026-12-01T14:00:00+00:00", "end": "2026-12-01T15:30:00+00:00",
    }
    reminder["start"] = metadata["start"] = "2026-12-02T16:00:00.000Z"
    reminder["end"] = metadata["end"] = "2026-12-02T17:30:00.000Z"
    receipt.write_text(json.dumps({
        "status": "saved", "affected_dates": ["2026-12-02"], "saved": [{"reminder": reminder}],
    }))
    assert cli("refresh", "--change", receipt)["original_blocks"] == [expected]
    assert cli("refresh", "--change", receipt)["original_blocks"] == [expected]
    assert cli("sessions", day)["sessions"][0]["minutes"] == 30
