import json
import sqlite3
from datetime import date

from productivity.areas import read_area_catalog, register_plan_areas
from productivity.storage import WorkSessionStore, table_exists


def achievement_data(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["areas"] = json.loads(data["areas"])
    return data


def record_achievement(
    store: WorkSessionStore, day: date, description: str, *,
    areas: list[str], topic: str | None = None, topic_only: bool = False,
) -> dict:
    description = description.strip()
    if not description:
        raise ValueError("Enter an accomplishment")
    if topic is not None:
        topic = topic.strip()
        if not topic:
            raise ValueError("Enter a nonempty topic")
    if not areas and topic is None:
        raise ValueError("Enter an area, a topic, or both")
    if topic_only and (areas or topic is None):
        raise ValueError("Topic-only achievements require a topic without areas")

    with store.connect(write=True) as db:
        db.execute("BEGIN IMMEDIATE")
        catalog = read_area_catalog(db)
        names = {}
        for area in areas:
            name = catalog.named(area) or area.strip()
            if not name:
                raise ValueError("Enter a nonempty area name")
            names.setdefault(name.casefold(), name)
        area_names = list(names.values())
        if topic is not None and not area_names and not topic_only:
            matching = catalog.for_topic(topic)
            if len(matching) == 1:
                area_names = list(matching)
            else:
                suggestions = matching or catalog.areas
                return {
                    "status": "needs_area",
                    "question": f"Which area should this achievement use for {topic}, or should it use the topic alone?",
                    "suggested_areas": list(suggestions),
                    "suggested_new_area": None if suggestions else topic,
                }
        if area_names:
            register_plan_areas(db, [(name, None) for name in area_names])
        db.execute(
            "CREATE TABLE IF NOT EXISTS achievements (id INTEGER PRIMARY KEY, date TEXT NOT NULL, "
            "description TEXT NOT NULL, areas TEXT NOT NULL, topic TEXT)"
        )
        cursor = db.execute(
            "INSERT INTO achievements (date, description, areas, topic) VALUES (?, ?, ?, ?) "
            "RETURNING id, date, description, areas, topic",
            (day.isoformat(), description, json.dumps(area_names, ensure_ascii=False), topic),
        )
        saved = cursor.fetchone()
    return {"status": "saved", **achievement_data(saved)}


def list_achievements(store: WorkSessionStore, first: date, last: date) -> list[dict]:
    if last < first:
        raise ValueError("The last date must be on or after the first")
    with store.connect() as db:
        if not table_exists(db, "achievements"):
            return []
        rows = db.execute(
            "SELECT id, date, description, areas, topic FROM achievements "
            "WHERE date BETWEEN ? AND ? ORDER BY date, id",
            (first.isoformat(), last.isoformat()),
        ).fetchall()
    return [achievement_data(row) for row in rows]
