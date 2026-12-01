import pytest


def test_log_and_review_backdated_sessions(cli):
    saved = cli("log", "2025-01-15", 45, " Machine learning ")
    assert saved == {"id": 1, "date": "2025-01-15", "minutes": 45, "area": "Machine learning"}
    cli("log", "2025-01-16", 20, "Calculus")
    assert cli("sessions", "2025-01-15") == {"sessions": [saved]}
    assert cli("sessions", "2025-01-14") == {"sessions": []}


@pytest.mark.parametrize(("day", "minutes", "area"), [
    ("2025-01-15", 45, ""),
    ("2025-01-15", 45, "  "),
    ("2025-02-30", 45, "Physics"),
    ("20250115", 45, "Physics"),
    ("2025-01-15", 0, "Physics"),
    ("2025-01-15", -10, "Physics"),
    ("2025-01-15", 1.5, "Physics"),
    ("2025-01-15", True, "Physics"),
])
def test_invalid_sessions_leave_no_records(cli, day, minutes, area):
    cli("log", day, minutes, area, ok=False)
    assert cli("sessions", "2025-01-15") == {"sessions": []}
