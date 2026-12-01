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
        connection.execute(
            "CREATE TABLE IF NOT EXISTS daily_recap_revisions ("
            "id INTEGER PRIMARY KEY, date TEXT NOT NULL, text TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS daily_recap_date_revision "
            "ON daily_recap_revisions (date, id)"
        )
        return connection

    def save_daily_recap(self, work_date: date, text: str) -> str:
        connection = self._connect()
        try:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                current = connection.execute(
                    "SELECT text FROM daily_recap_revisions "
                    "WHERE date = ? ORDER BY id DESC LIMIT 1",
                    (work_date.isoformat(),),
                ).fetchone()
                if current is None or current[0] != text:
                    connection.execute(
                        "INSERT INTO daily_recap_revisions (date, text) VALUES (?, ?)",
                        (work_date.isoformat(), text),
                    )
            return text
        finally:
            connection.close()

    def get_daily_recap(self, work_date: date) -> str | None:
        connection = self._connect()
        try:
            current = connection.execute(
                "SELECT text FROM daily_recap_revisions "
                "WHERE date = ? ORDER BY id DESC LIMIT 1",
                (work_date.isoformat(),),
            ).fetchone()
            return current[0] if current is not None else None
        finally:
            connection.close()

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
