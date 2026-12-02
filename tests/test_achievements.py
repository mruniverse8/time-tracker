from datetime import date

import pytest

from productivity.achievements import list_achievements, record_achievement
from productivity.planning import approve_day_plan, preview_day_plan
from productivity.storage import WorkSessionStore


@pytest.fixture
def store(tmp_path):
    store = WorkSessionStore(tmp_path / "tracker.sqlite3")
    store.initialize()
    return store


def test_saves_an_achievement_in_multiple_areas_on_its_own_date(store):
    sunday, monday = date(2026, 12, 6), date(2026, 12, 7)
    assert list_achievements(store, sunday, monday) == []
    saved = record_achievement(store, monday, "Finished Homework 1", areas=["ML", "RL"])
    assert saved == {
        "status": "saved", "id": 1, "date": "2026-12-07",
        "description": "Finished Homework 1", "areas": ["ML", "RL"], "topic": None,
    }
    reloaded = WorkSessionStore(store.path)
    assert list_achievements(reloaded, sunday, sunday) == []
    assert list_achievements(reloaded, monday, monday) == [
        {"id": 1, "date": "2026-12-07", "description": "Finished Homework 1",
         "areas": ["ML", "RL"], "topic": None},
    ]


def test_uses_the_single_area_approved_for_a_topic(store, monkeypatch):
    monkeypatch.setenv("TZ", "America/La_Paz")
    day = date(2026, 12, 9)
    preview = preview_day_plan(store, day, {
        "blocks": [{"start": "10:00", "end": "11:30", "title": "Homework",
                    "area": "ML", "topic": "Reinforcement learning"}],
    })
    approve_day_plan(store, preview)
    saved = record_achievement(
        store, day, "Finished Homework 1", areas=[], topic="Reinforcement Learning",
    )
    assert saved["areas"] == ["ML"]
    assert saved["topic"] == "Reinforcement Learning"


def test_asks_before_saving_ambiguous_achievement_and_allows_topic_only(store, monkeypatch):
    monkeypatch.setenv("TZ", "America/La_Paz")
    day = date(2026, 12, 9)
    preview = preview_day_plan(store, day, {"blocks": [
        {"start": "09:00", "end": "10:00", "title": "Study", "area": "ML", "topic": "Research"},
        {"start": "10:00", "end": "11:00", "title": "Read", "area": "Project 1", "topic": "Research"},
    ]})
    approve_day_plan(store, preview)

    unresolved = record_achievement(store, day, "Sent draft", areas=[], topic="Research")
    assert unresolved["status"] == "needs_area"
    assert unresolved["question"].endswith("?")
    assert unresolved["suggested_areas"] == ["ML", "Project 1"]
    assert list_achievements(store, day, day) == []

    topic_only = record_achievement(
        store, day, "Sent draft", areas=[], topic="Research", topic_only=True,
    )
    assert topic_only["areas"] == []
    assert topic_only["topic"] == "Research"
    named = record_achievement(
        store, day, "Finished Homework 1", areas=["ml", "ML", "Project 1"], topic="Research",
    )
    assert named["areas"] == ["ML", "Project 1"]


def test_suggests_a_new_area_when_the_catalog_has_no_existing_options(store):
    day = date(2026, 12, 9)
    unresolved = record_achievement(store, day, "Finished set 1", areas=[], topic="Geometry")
    assert unresolved["status"] == "needs_area"
    assert unresolved["suggested_areas"] == []
    assert unresolved["suggested_new_area"] == "Geometry"
    assert list_achievements(store, day, day) == []
