import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DISRUPTIONS_SCHEMA = (
    "CREATE TABLE disruptions (id TEXT PRIMARY KEY, original_date TEXT NOT NULL, "
    "payload TEXT NOT NULL, status TEXT NOT NULL)"
)

ORIGINAL_BLOCKS_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS original_blocks (reminder_id TEXT PRIMARY KEY, "
    "area TEXT NOT NULL, title TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL CHECK (end > start))"
)

SCHEMA = (
    "CREATE TABLE work_sessions (id INTEGER PRIMARY KEY, area TEXT NOT NULL, "
    "date TEXT NOT NULL, minutes INTEGER NOT NULL CHECK (minutes > 0))",
    "CREATE TABLE daily_recap_revisions (id INTEGER PRIMARY KEY, date TEXT NOT NULL, text TEXT NOT NULL)",
    "CREATE INDEX daily_recap_date_revision ON daily_recap_revisions (date, id)",
    DISRUPTIONS_SCHEMA,
    ORIGINAL_BLOCKS_SCHEMA,
)


@dataclass(frozen=True)
class WorkSession:
    id: int
    area: str
    date: date
    minutes: int


@dataclass(frozen=True)
class OriginalBlock:
    reminder_id: str
    area: str
    title: str
    start: str
    end: str


class WorkSessionStore:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(mode=0o600, exist_ok=False)
        with self.connect(write=True) as db:
            for statement in SCHEMA:
                db.execute(statement)

    @contextmanager
    def connect(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        if not self.path.is_file():
            raise ValueError(f"Tracker database is missing at {self.path}. Run the backup setup first")
        uri = self.path.resolve().as_uri() + ("?mode=rw" if write else "?mode=ro")
        db = sqlite3.connect(uri, uri=True)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def current_recap(db: sqlite3.Connection, work_date: date) -> str | None:
        row = db.execute(
            "SELECT text FROM daily_recap_revisions WHERE date = ? ORDER BY id DESC LIMIT 1",
            (work_date.isoformat(),),
        ).fetchone()
        return row["text"] if row else None

    def update_recap(self, work_date: date, edit: Callable[[str | None], str | None]) -> str | None:
        with self.connect(write=True) as db:
            db.execute("BEGIN IMMEDIATE")
            current = self.current_recap(db, work_date)
            revised = edit(current)
            if revised is not None and revised != current:
                db.execute("INSERT INTO daily_recap_revisions (date, text) VALUES (?, ?)", (work_date.isoformat(), revised))
            return revised

    def save_daily_recap(self, work_date: date, text: str) -> str | None:
        return self.update_recap(work_date, lambda current: text)

    def get_daily_recap(self, work_date: date) -> str | None:
        with self.connect() as db:
            return self.current_recap(db, work_date)

    def log_work_session(self, area: str, work_date: date, minutes: int) -> WorkSession:
        with self.connect(write=True) as db:
            cursor = db.execute(
                "INSERT INTO work_sessions (area, date, minutes) VALUES (?, ?, ?)",
                (area, work_date.isoformat(), minutes),
            )
            return WorkSession(cursor.lastrowid, area, work_date, minutes)

    def list_work_sessions(self, start_date: date, end_date: date | None = None) -> list[WorkSession]:
        end_date = end_date or start_date
        if end_date < start_date:
            raise ValueError("end_date must be on or after start_date")
        with self.connect() as db:
            rows = db.execute(
                "SELECT id, area, date, minutes FROM work_sessions WHERE date >= ? AND date <= ? ORDER BY date, id",
                (start_date.isoformat(), end_date.isoformat()),
            ).fetchall()
        return [WorkSession(row["id"], row["area"], date.fromisoformat(row["date"]), row["minutes"]) for row in rows]

    def record_original_blocks(self, blocks: list[OriginalBlock]) -> list[OriginalBlock]:
        if not blocks:
            return []
        saved = []
        with self.connect(write=True) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(ORIGINAL_BLOCKS_SCHEMA)
            for block in blocks:
                db.execute(
                    "INSERT INTO original_blocks (reminder_id, area, title, start, end) VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(reminder_id) DO NOTHING",
                    (block.reminder_id, block.area, block.title, block.start, block.end),
                )
                row = db.execute("SELECT * FROM original_blocks WHERE reminder_id = ?", (block.reminder_id,)).fetchone()
                saved.append(OriginalBlock(**row))
        return saved

    def list_original_blocks(self) -> list[OriginalBlock]:
        with self.connect() as db:
            if not table_exists(db, "original_blocks"):
                return []
            rows = db.execute("SELECT * FROM original_blocks ORDER BY start, reminder_id").fetchall()
        return [OriginalBlock(**row) for row in rows]


def table_exists(db: sqlite3.Connection, name: str) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def configured_store() -> WorkSessionStore:
    path = Path(os.environ.get("PRODUCTIVITY_DB_PATH", "data/productivity.sqlite3")).expanduser()
    return WorkSessionStore(path)
