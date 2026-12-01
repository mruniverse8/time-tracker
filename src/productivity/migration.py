import os
import sqlite3
import tempfile
from contextlib import nullcontext
from pathlib import Path

from productivity.storage import WorkSessionStore, table_exists


def counts(db: sqlite3.Connection) -> dict[str, int]:
    result = {
        "work_sessions": db.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0],
        "daily_recap_revisions": db.execute("SELECT COUNT(*) FROM daily_recap_revisions").fetchone()[0],
        "disruptions": 0,
        "pending_annotations": 0,
    }
    if table_exists(db, "disruptions"):
        result["disruptions"] = db.execute("SELECT COUNT(*) FROM disruptions").fetchone()[0]
        result["pending_annotations"] = db.execute("SELECT COUNT(*) FROM disruptions WHERE status = 'pending'").fetchone()[0]
    return result


def backup(source: Path, destination: Path, *, pause_writes: bool = False) -> dict:
    if not source.is_file():
        raise ValueError(f"Source tracker database is missing at {source}")
    if destination.exists():
        raise ValueError(f"A tracker database already exists at {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    writer = WorkSessionStore(source).connect(write=True) if pause_writes else nullcontext()
    with writer as gate, tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        if gate is not None:
            gate.execute("BEGIN IMMEDIATE")
        copy = Path(staging) / "productivity.sqlite3"
        copy.touch(mode=0o600)
        with WorkSessionStore(source).connect() as original, WorkSessionStore(copy).connect(write=True) as target:
            original.execute("BEGIN")
            before = counts(original)
            original.backup(target)
            integrity = [row[0] for row in target.execute("PRAGMA integrity_check")]
            if integrity != ["ok"] or counts(target) != before:
                raise ValueError("SQLite backup failed integrity or row-count verification")
        os.link(copy, destination)
    return {"status": "verified", "database": str(destination.resolve()), "counts": before}
