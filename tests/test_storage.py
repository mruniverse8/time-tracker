from datetime import date

import pytest

from productivity.storage import WorkSessionStore


def test_reporting_read_seam_includes_period_boundaries_and_preserves_sessions(tmp_path):
    store = WorkSessionStore(tmp_path / "sessions.sqlite3")
    store.initialize()
    store.log_work_session("Outside", date(2025, 1, 14), 10)
    first = store.log_work_session("Physics", date(2025, 1, 15), 45)
    last = store.log_work_session("Calculus", date(2025, 1, 16), 30)
    second = store.log_work_session("Physics", date(2025, 1, 15), 15)
    store.log_work_session("Outside", date(2025, 1, 17), 20)

    reopened = WorkSessionStore(tmp_path / "sessions.sqlite3")
    assert reopened.list_work_sessions(date(2025, 1, 15), date(2025, 1, 16)) == [
        first,
        second,
        last,
    ]
    assert reopened.list_work_sessions(date(2025, 1, 15)) == [first, second]


def test_reporting_read_seam_rejects_reversed_date_range(tmp_path):
    store = WorkSessionStore(tmp_path / "sessions.sqlite3")
    store.initialize()
    with pytest.raises(ValueError, match="end_date"):
        store.list_work_sessions(date(2025, 1, 16), date(2025, 1, 15))
