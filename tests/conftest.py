import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def tracker(tmp_path, monkeypatch):
    monkeypatch.setenv("PRODUCTIVITY_DB_PATH", str(tmp_path / "data" / "productivity.sqlite3"))
    monkeypatch.setenv("PRODUCTIVITY_REPORTS_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("TZ", "America/La_Paz")
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parents[1] / "src"))

    def command(*args, ok=True, data=None):
        result = subprocess.run(
            [sys.executable, "-m", "productivity", *map(str, args)],
            input=json.dumps(data) if data is not None else None,
            text=True, capture_output=True, timeout=10,
        )
        if not ok:
            assert result.returncode != 0, result.stdout
            return result
        assert result.returncode == 0, result.stderr or result.stdout
        return json.loads(result.stdout)

    return command, Path(os.environ["PRODUCTIVITY_DB_PATH"])


@pytest.fixture
def cli(tracker):
    command, _ = tracker
    command("init")
    return command


@pytest.fixture
def remind():
    def reminder(id, start, end, name=None, completed=False):
        return {"id": id, "start": start, "end": end, "name": name or id, "completed": completed}
    return reminder
