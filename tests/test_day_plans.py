from datetime import date

import pytest

from productivity.areas import area_catalog
from productivity.planning import approve_day_plan, preview_day_plan
from productivity.storage import configured_store


def test_preview_names_new_areas_then_approval_teaches_the_topic(tracker):
    cli, database = tracker
    cli("init")
    cli("log", "2026-11-30", 25, "ML")
    store = configured_store()
    day = date(2026, 12, 1)
    original = database.read_bytes()
    draft = {"blocks": [
        {"start": "09:00", "end": "10:00", "title": "Train baseline", "area": "ml"},
        {"start": "10:00", "end": "11:00", "title": "Read proof", "area": "Math", "topic": "Analysis"},
    ]}

    preview = cli("plan-preview", day, "-", data=draft)
    assert preview["status"] == "ready"
    assert preview["new_areas"] == ["Math"]
    assert preview["blocks"][0]["area"] == "ML"
    assert "10:00–11:00" in preview["markdown"]
    assert "Math (new area)" in preview["markdown"]
    assert "Analysis" in preview["markdown"]
    assert database.read_bytes() == original

    approved = cli("plan-approve", "-", data=preview)
    assert approved["status"] == "approved"
    assert approved["blocks"][1]["area"] == "Math"
    assert approve_day_plan(store, preview) == approved
    assert area_catalog(store).for_topic("analysis") == ("Math",)

    draft["blocks"][1].pop("area")
    next_preview = preview_day_plan(store, date(2026, 12, 2), draft)
    assert next_preview["blocks"][1]["area"] == "Math"
    assert next_preview["new_areas"] == []


def test_unresolved_topics_suggest_areas_and_keep_the_plan_read_only(cli):
    store = configured_store()
    day = date(2026, 12, 1)
    block = {"start": "11:00", "end": "12:30", "title": "Study optimization", "topic": "Optimization"}

    preview = preview_day_plan(store, day, {"blocks": [block]})
    assert preview["status"] == "needs_area"
    assert preview["unresolved"][0]["suggested_new_area"] == "Optimization"
    assert "Choose an area" in preview["markdown"]
    with pytest.raises(ValueError, match="Resolve the missing areas"):
        approve_day_plan(store, preview)
    assert area_catalog(store).areas == ()

    for area in ("ML", "Math", "Writing"):
        proposal = {**block, "area": area}
        if area == "Writing":
            proposal["topic"] = None
        approve_day_plan(store, preview_day_plan(store, day, {"blocks": [proposal]}))

    preview = preview_day_plan(store, day, {"blocks": [block]})
    assert preview["status"] == "needs_area"
    assert preview["blocks"][0]["area"] is None
    assert preview["unresolved"][0]["suggested_areas"] == ["Math", "ML"]
    assert preview["new_areas"] == []
