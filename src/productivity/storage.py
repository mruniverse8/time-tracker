import os
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class WorkSession:
    id: int
    area: str
    date: date
    minutes: int


class WorkSessionStore:
    def __init__(self, path: Path):
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.execute(
            "CREATE TABLE IF NOT EXISTS work_sessions ("
            "id INTEGER PRIMARY KEY, area TEXT NOT NULL, "
            "date TEXT NOT NULL, minutes INTEGER NOT NULL CHECK (minutes > 0))"
        )
        return connection

    def log_work_session(self, area: str, work_date: date, minutes: int) -> WorkSession:
        connection = self._connect()
        try:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO work_sessions (area, date, minutes) VALUES (?, ?, ?)",
                    (area, work_date.isoformat(), minutes),
                )
                return WorkSession(cursor.lastrowid, area, work_date, minutes)
        finally:
            connection.close()

    def list_work_sessions(
        self, start_date: date, end_date: date | None = None
    ) -> list[WorkSession]:
        end_date = end_date or start_date
        if end_date < start_date:
            raise ValueError("end_date must be on or after start_date")
        connection = self._connect()
        try:
            rows = connection.execute(
                "SELECT id, area, date, minutes FROM work_sessions "
                "WHERE date >= ? AND date <= ? ORDER BY date, id",
                (start_date.isoformat(), end_date.isoformat()),
            ).fetchall()
            return [
                WorkSession(identifier, area, date.fromisoformat(work_date), minutes)
                for identifier, area, work_date, minutes in rows
            ]
        finally:
            connection.close()


def configured_store() -> WorkSessionStore:
    path = os.environ.get("PRODUCTIVITY_DB_PATH")
    return WorkSessionStore(
        Path(path).expanduser()
        if path
        else Path.home() / ".local" / "share" / "productivity" / "productivity.sqlite3"
    )
