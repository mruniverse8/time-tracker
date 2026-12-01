from datetime import date

import pytest

from productivity.planned_blocks import planned_blocks


def test_available_empty_day():
    assert planned_blocks(date(2026, 12, 1), {"reminders": []}) == []


@pytest.mark.parametrize(("start", "end", "completed"), [
    ("2026-12-01T10:00:00", "2026-12-01T11:00:00Z", False),
    ("2026-12-01T12:00:00Z", "2026-12-01T11:00:00Z", False),
    ("2026-12-01T10:00:00Z", "2026-12-01T11:00:00Z", "yes"),
])
def test_malformed_reminder_ranges_are_rejected(remind, start, end, completed):
    with pytest.raises(ValueError):
        planned_blocks(date(2026, 12, 1), {"reminders": [remind("invalid", start, end, completed=completed)]})


def test_duplicate_snapshot_rows_must_agree(remind, monkeypatch):
    monkeypatch.setenv("TZ", "America/La_Paz")
    start, end = "2026-12-01T10:00:00Z", "2026-12-01T11:00:00Z"
    original = remind("same", start, end)
    different = remind("same", start, end, completed=True)
    assert len(planned_blocks(date(2026, 12, 1), {"reminders": [original, original]})) == 1
    with pytest.raises(ValueError, match="Conflicting"):
        planned_blocks(date(2026, 12, 1), {"reminders": [original, different]})
