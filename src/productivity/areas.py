import sqlite3
from dataclasses import dataclass

from productivity.storage import WorkSessionStore, table_exists


@dataclass(frozen=True)
class AreaCatalog:
    areas: tuple[str, ...]
    topic_areas: dict[str, tuple[str, ...]]

    def named(self, area: str) -> str | None:
        key = area.strip().casefold()
        return next((name for name in self.areas if name.casefold() == key), None)

    def for_topic(self, topic: str) -> tuple[str, ...]:
        return self.topic_areas.get(topic.strip().casefold(), ())


def read_area_catalog(db: sqlite3.Connection) -> AreaCatalog:
    names: dict[str, str] = {}
    sources = (
        ("areas", "SELECT name FROM areas ORDER BY name"),
        ("work_sessions", "SELECT DISTINCT area FROM work_sessions ORDER BY area"),
        ("original_blocks", "SELECT DISTINCT area FROM original_blocks ORDER BY area"),
    )
    for table, query in sources:
        if table_exists(db, table):
            for row in db.execute(query):
                name = row[0].strip()
                if name:
                    names.setdefault(name.casefold(), name)

    associations: dict[str, set[str]] = {}
    if table_exists(db, "area_topics"):
        for area, topic in db.execute("SELECT area, topic FROM area_topics"):
            associations.setdefault(topic.casefold(), set()).add(names[area.casefold()])

    return AreaCatalog(
        tuple(sorted(names.values(), key=str.casefold)),
        {topic: tuple(sorted(areas, key=str.casefold)) for topic, areas in associations.items()},
    )


def area_catalog(store: WorkSessionStore) -> AreaCatalog:
    with store.connect() as db:
        return read_area_catalog(db)


def register_plan_areas(db: sqlite3.Connection, associations: list[tuple[str, str | None]]) -> None:
    db.execute("CREATE TABLE IF NOT EXISTS areas (name TEXT PRIMARY KEY)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS area_topics (area TEXT NOT NULL, topic TEXT NOT NULL, PRIMARY KEY (area, topic))"
    )
    db.executemany("INSERT INTO areas (name) VALUES (?) ON CONFLICT DO NOTHING",
                   [(area,) for area, _ in associations])
    db.executemany("INSERT INTO area_topics (area, topic) VALUES (?, ?) ON CONFLICT DO NOTHING",
                   [(area, topic.casefold()) for area, topic in associations if topic])
