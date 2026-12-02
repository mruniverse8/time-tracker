import json


def archive(cli, tmp_path, reminder_id, area, start, end):
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps({
        "status": "saved",
        "affected_dates": [start[:10]],
        "saved": [{"reminder": {"id": reminder_id, "original_plan": {
            "title": reminder_id, "area": area, "start": start, "end": end,
        }}}],
    }))
    cli("refresh", "--change", receipt)


def test_weekly_report_reproduces_the_in_progress_example(cli, tmp_path):
    blocks = [
        ("ML study", "ML", "2026-12-07T09:00", "2026-12-07T13:30"),
        ("ML review", "ML", "2026-12-07T10:00", "2026-12-07T11:00"),
        ("MATH practice", "MATH", "2026-12-07T13:00", "2026-12-07T15:30"),
        ("Proposal", "Project 1", "2026-12-10T16:30", "2026-12-10T21:00"),
    ]
    for reminder_id, area, start, end in blocks:
        archive(cli, tmp_path, reminder_id, area, start + "-04:00", end + "-04:00")
    cli("log", "2026-12-07", 210, "ML")
    cli("log", "2026-12-09", 150, "MATH")
    cli("log", "2026-12-10", 60, "Project 1")
    cli("log", "2026-12-11", 90, "Project 1")

    report = cli("weekly", "2026-12-09", "--as-of", "2026-12-10T22:00Z",
                 "--reminders", "-", data={"reminders": []})["markdown"]
    assert "Weekly report · December 7 to 13, 2026" in report
    assert "In progress · As of December 10 at 18:00, La Paz" in report
    assert "| ML | 4h | 3h 30m | −30m |" in report
    assert "| MATH | 2h | 2h 30m | +30m |" in report
    assert "| Project 1 | 1h 30m | 1h | −30m |" in report
    assert "| Shared planned time | 30m | | |" in report
    assert "| **Total** | **8h** | **7h** | **−1h** |" in report
    assert "**Original planned time for the full week** · 11h" in report


def test_weekly_report_clips_midnight_and_preserves_unknown_history(cli, tmp_path, remind):
    archive(cli, tmp_path, "Overnight", "ML", "2026-12-07T03:30Z", "2026-12-07T05:00Z")
    cli("log", "2026-12-07", 60, "ML")
    cli("log", "2026-12-09", 20, "MATH")
    snapshot = {"reminders": [
        remind("Overnight", "2026-12-12T13:00Z", "2026-12-12T14:30Z"),
        {**remind("legacy", "2026-12-08T14:00Z", "2026-12-08T15:00Z"), "area": "MATH"},
        remind("Call", "2026-12-08T15:00Z", "2026-12-08T17:00Z"),
    ]}
    report = cli("weekly", "2026-12-13", "--as-of", "2026-12-14T00:00-04:00",
                 "--reminders", "-", data=snapshot)["markdown"]
    assert "| ML | 1h | 1h | 0h |" in report
    assert "| MATH | Unavailable | 20m | Unavailable |" in report
    assert "| **Total** | **Unavailable** | **1h 20m** | **Unavailable** |" in report
    assert "### Uncategorized blocks" in report
    assert "Call" in report
    assert "In progress" not in report


def test_monthly_report_reconciles_partial_weeks(cli, tmp_path):
    for first, planned, logged in [(1, 4, 3), (7, 11, 9), (14, 8, 8), (21, 6, 5), (31, 3, 2)]:
        date = f"2026-12-{first:02}"
        start = "21:00" if first == 31 else "06:00"
        end = "2027-01-01T01:00-04:00" if first == 31 else f"{date}T{6 + planned:02}:00-04:00"
        archive(cli, tmp_path, date, "ML", f"{date}T{start}-04:00", end)
        cli("log", date, logged * 60, "ML")
    archive(cli, tmp_path, "November", "ML", "2026-11-30T10:00-04:00", "2026-11-30T11:00-04:00")
    cli("log", "2027-01-01", 60, "ML")

    result = cli("monthly", "2026-12", "--as-of", "2027-01-01T00:00-04:00", "--save")
    report = result["markdown"]
    assert (result["from"], result["to"]) == ("2026-12-01", "2026-12-31")
    assert "Monthly report · December 2026" in report
    assert "| ML | 32h | 27h | −5h |" in report
    assert "| December 1 to 6 | 4h | 3h | −1h |" in report
    assert "| December 7 to 13 | 11h | 9h | −2h |" in report
    assert "| December 14 to 20 | 8h | 8h | 0h |" in report
    assert "| December 21 to 27 | 6h | 5h | −1h |" in report
    assert "| December 28 to 31 | 3h | 2h | −1h |" in report
    assert report.count("| **Total** | **32h** | **27h** | **−5h** |") == 2
    assert (tmp_path / "reports/month-2026-12.md").read_text() == report


def test_monthly_in_progress_folds_shared_minutes_into_the_week_once(cli, tmp_path):
    archive(cli, tmp_path, "First", "ML", "2026-12-07T10:00-04:00", "2026-12-07T12:00-04:00")
    archive(cli, tmp_path, "Second", "MATH", "2026-12-07T11:00-04:00", "2026-12-07T13:00-04:00")
    archive(cli, tmp_path, "Upcoming", "ML", "2026-12-28T09:00-04:00", "2026-12-28T10:00-04:00")
    report = cli("monthly", "2026-12", "--as-of", "2026-12-07T12:00")["markdown"]
    assert "In progress · As of December 7 at 12:00, La Paz" in report
    assert "| Shared planned time | 1h | | |" in report
    assert "| December 7 to 13 | 2h | 0h | −2h |" in report
    assert "| December 28 to 31 | 0h | 0h | 0h |" in report
    assert "**Original planned time for the full month** · 4h" in report


def test_achievements_appear_by_date_in_both_reports_without_logging_time(cli):
    draft = {"blocks": [{
        "start": "09:00", "end": "10:00", "title": "Study", "area": "ML", "topic": "RL",
    }]}
    preview = cli("plan-preview", "2026-12-09", "-", data=draft)
    cli("plan-approve", "-", data=preview)
    saved = cli("achievement", "2026-12-09", "Finished Homework 1", "--topic", "RL")
    assert saved["areas"] == ["ML"]
    cli("achievement", "2026-12-12", "Submitted the group project", "--area", "ML", "--area", "Writing")
    cli("achievement", "2026-12-14", "Started Homework 2", "--topic", "RL")
    cli("achievement", "2027-01-02", "January activity", "--area", "ML")

    weekly = cli("weekly", "2026-12-09", "--as-of", "2027-02-01")["markdown"]
    monthly = cli("monthly", "2026-12", "--as-of", "2027-02-01")["markdown"]
    for report in (weekly, monthly):
        assert "December 9 · ML · RL · Finished Homework 1" in report
        assert "December 12 · ML, Writing · Submitted the group project" in report
        assert "January activity" not in report
        assert "| **Total** | **0h** | **0h** | **0h** |" in report
    assert "Started Homework 2" not in weekly
    assert "December 14 · ML · RL · Started Homework 2" in monthly


def test_moves_cancellations_and_corrections_keep_comparisons_on_original_dates(cli, tmp_path):
    start, end = "2026-12-13T13:00:00Z", "2026-12-13T14:00:00Z"
    moved_start, moved_end = "2026-12-14T14:00:00Z", "2026-12-14T15:00:00Z"
    archive(cli, tmp_path, "Proposal", "Writing", start, end)
    archive(cli, tmp_path, "Review", "ML", start, end)
    cli("log", "2026-12-13", 30, "Writing")
    cli("interrupt", "Proposal", start, end, "Stopped early", "--details", "Power outage",
        "--reminder-id", "Proposal")
    receipt = tmp_path / "change.json"

    def refresh(reminder, kind, reason, details, destination=None):
        change = {"kind": kind, "from": {"start": start, "end": end}, "reason": reason, "details": details}
        if destination:
            change["to"] = {"start": destination[0], "end": destination[1]}
        receipt.write_text(json.dumps({
            "status": "saved", "affected_dates": ["2026-12-13"], "reminder": reminder, "schedule_change": change,
        }))
        return cli("refresh", "--change", receipt)["schedule_change"]

    move = refresh({"id": "Proposal", "start": moved_start, "end": moved_end},
                   "moved", "Other task", "Urgent call", (moved_start, moved_end))
    canceled = refresh({"id": "Review", "canceled": True, "due": None}, "canceled", "Other", "Unavailable reviewer")
    assert move["affected_dates"] == canceled["affected_dates"] == ["2026-12-13"]
    cli("log", "2026-12-14", 60, "Writing")
    previous = cli("weekly", "2026-12-13", "--as-of", "2027-01-01")["markdown"]
    next_week = cli("weekly", "2026-12-14", "--as-of", "2027-01-01", "--reminders", "-",
                    data={"reminders": []})["markdown"]
    assert "| Shared planned time | 1h | | |" in previous
    assert "| **Total** | **1h** | **30m** | **−30m** |" in previous
    assert "| Writing | 0h | 1h | +1h |" in next_week
    assert "December 13 · Writing · Proposal, originally 09:00 to 10:00 · Moved · Other task · Urgent call" in previous
    assert "December 13 · ML · Review, originally 09:00 to 10:00 · Canceled · Other · Unavailable reviewer" in previous
    assert "Power outage" in previous
    assert "Schedule disruptions" not in next_week

    cli("correct-original", "Proposal", "2026-12-12T09:00", "2026-12-12T10:30")
    archive(cli, tmp_path, "Proposal", "Writing", start, end)
    corrected = cli("weekly", "2026-12-13", "--as-of", "2027-01-01")["markdown"]
    assert "| Writing | 1h 30m | 30m | −1h |" in corrected
    assert "December 12 · Writing · Proposal, originally 09:00 to 10:30" in corrected
    assert "Shared planned time" not in corrected
    monthly = cli("monthly", "2026-12", "--as-of", "2027-01-01")["markdown"]
    assert "December 12 · Writing · Proposal" in monthly
    assert "December 13 · ML · Review" in monthly


def test_period_reports_treat_area_case_variants_as_one_area(cli, tmp_path):
    cli("log", "2026-12-08", 60, "ML")
    archive(cli, tmp_path, "Reading", "ml", "2026-12-08T09:00-04:00", "2026-12-08T10:00-04:00")
    archive(cli, tmp_path, "Writing", "ML", "2026-12-08T09:30-04:00", "2026-12-08T10:30-04:00")
    report = cli("weekly", "2026-12-08", "--as-of", "2027-01-01")["markdown"]
    assert "| ML | 1h 30m | 1h | −30m |" in report
    assert "| ml |" not in report
    assert "Shared planned time" not in report


def test_reports_preserve_unknown_history_without_reminders_and_clip_uncategorized_dates(cli, remind):
    cli("log", "2026-12-08", 60, "ML")
    monthly = cli("monthly", "2026-12", "--as-of", "2027-01-01")["markdown"]
    assert "| ML | Unavailable | 1h | Unavailable |" in monthly
    assert "| December 7 to 13 | Unavailable | 1h | Unavailable |" in monthly

    snapshot = {"reminders": [remind("Call", "2026-12-01T03:30Z", "2026-12-01T04:30Z")]}
    monthly = cli("monthly", "2026-12", "--as-of", "2027-01-01", "--reminders", "-", data=snapshot)["markdown"]
    assert "December 1 · Call" in monthly
    assert "November 30" not in monthly


def test_legacy_reminder_changes_preserve_reasons_without_inventing_original_history(cli, tmp_path):
    old = {"start": "2026-12-07T14:00Z", "end": "2026-12-07T15:00Z"}
    new = {"start": "2026-12-07T15:00Z", "end": "2026-12-07T16:00Z"}
    receipt = tmp_path / "legacy-change.json"
    for previous, destination, reason in ((old, new, "Call"), (new, old, "Freed up"), (old, new, "Class")):
        receipt.write_text(json.dumps({
            "status": "saved", "affected_dates": ["2026-12-07"],
            "reminder": {"id": "legacy", "name": "Legacy task", **destination},
            "schedule_change": {
                "kind": "moved", "from": previous, "to": destination, "reason": reason, "details": "",
            },
        }))
        assert cli("refresh", "--change", receipt)["schedule_change"]["reason"] == reason
    cli("refresh", "--change", receipt)

    report = cli("weekly", "2026-12-08", "--as-of", "2027-01-01")["markdown"]
    assert "Legacy task, previous slot 10:00 to 11:00 (original slot unavailable) · Moved · Call" in report
    assert report.count("Legacy task, previous slot 10:00 to 11:00 (original slot unavailable) · Moved · Class") == 1
    assert "Legacy task, previous slot 11:00 to 12:00 (original slot unavailable) · Moved · Freed up" in report
