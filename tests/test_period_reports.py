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
