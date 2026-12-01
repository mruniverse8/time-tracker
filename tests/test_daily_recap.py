import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest


DAY = "2026-12-01"


def test_recap_create_edit_and_persist_revisions(tracker):
    cli, database = tracker
    cli("init")
    original = "  I finished the plan.\nAn interruption slowed me down.\n\nStill a useful day.  "
    edited = "A corrected account.\n\nI also finished the reading."
    assert cli("recap", DAY)["text"] is None
    assert "## Daily recap" not in cli("report", DAY)["markdown"]
    assert cli("recap", DAY, "--save", original)["text"] == original
    assert cli("recap", DAY)["text"] == original
    assert "An interruption slowed me down\\." in cli("report", DAY)["markdown"]
    cli("recap", DAY, "--save", edited)
    cli("recap", DAY, "--save", edited)
    regenerated = cli("report", DAY)["markdown"]
    assert regenerated.count("## Daily recap") == 1
    assert "I also finished the reading\\." in regenerated
    assert "An interruption" not in regenerated
    assert cli("recap", "2026-12-02")["text"] is None
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT text FROM daily_recap_revisions ORDER BY id").fetchall() == [(original,), (edited,)]


@pytest.mark.parametrize("invalid", ["", " \n\t "])
def test_invalid_recap_does_not_change_existing_wording(cli, invalid):
    cli("recap", DAY, "--save", "Original wording")
    cli("recap", DAY, "--save", invalid, ok=False)
    assert cli("recap", DAY)["text"] == "Original wording"


@pytest.mark.parametrize("separator", ["\n", "\r", "\r\n"])
def test_recap_markdown_and_html_remain_prose(cli, separator):
    text = "# Heading\n1. list\n> quote\n<script>alert('x')</script> & <https://example.com>\n[label](https://example.com) *bold*\n    indented\n\tmore\n```python\ncode\n```\nSetext\n===\n---"
    text = text.replace("\n", separator)
    assert cli("recap", DAY, "--save", text)["text"] == text
    recap = cli("report", DAY)["markdown"].split("## Daily recap\n\n")[1]
    assert recap == (
        "\\# Heading\n1\\. list\n&gt; quote\n"
        "&lt;script&gt;alert\\('x'\\)&lt;/script&gt; &amp; &lt;https://example\\.com&gt;\n"
        "\\[label\\]\\(https://example\\.com\\) \\*bold\\*\n"
        "&#32;&#32;&#32;&#32;indented\n&#9;more\n"
        "\\`\\`\\`python\ncode\n\\`\\`\\`\nSetext\n\\=\\=\\=\n\\-\\-\\-\n"
    )


def test_concurrent_retries_converge_and_reverting_keeps_history(tracker):
    cli, database = tracker
    cli("init")
    with ThreadPoolExecutor() as workers:
        for text in ("Original", "Edited", "Original"):
            replies = workers.map(lambda _: cli("recap", DAY, "--save", text), range(6))
            assert all(reply["text"] == text for reply in replies)
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT text FROM daily_recap_revisions ORDER BY id").fetchall() == [
            ("Original",), ("Edited",), ("Original",)
        ]


def test_refresh_updates_only_managed_section_and_keeps_prose(tracker, remind, tmp_path):
    cli, database = tracker
    cli("init")
    original = "  Keep this.\r\n\r\n**Planned activities**\r\n- 9:00–10:00 a.m. Old title\r\n\r\nThis paragraph stays.  \r\n## My notes\r\n  Also keep this."
    cli("recap", DAY, "--save", original)
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps({"status": "saved", "affected_dates": [DAY]}))
    data = {"reminders": [remind("new", "2026-12-01T15:00:00Z", "2026-12-01T16:00:00Z", "New title")]}
    for _ in range(2):
        cli("refresh", "--change", receipt, "--reminders", "-", data=data)
    updated = original.replace("- 9:00–10:00 a.m. Old title", "- 11:00–12:00 New title")
    assert cli("recap", DAY)["text"] == updated
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT text FROM daily_recap_revisions ORDER BY id").fetchall() == [(original,), (updated,)]


def test_refresh_replaces_legacy_plain_heading_entries_separated_by_blank_lines(cli, remind, tmp_path):
    original = "Morning notes\n\nPlanned activities\n\n9:00–10:00 a.m. Old\n\n11:00–12:00 p.m. Other\n\nWhat I learned.\n"
    cli("recap", DAY, "--save", original)
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps({"status": "saved", "affected_dates": [DAY]}))
    data = {"reminders": [remind("new", "2026-12-01T15:00:00Z", "2026-12-01T16:00:00Z", "New title")]}
    cli("refresh", "--change", receipt, "--reminders", "-", data=data)
    assert cli("recap", DAY)["text"] == "Morning notes\n\nPlanned activities\n\n- 11:00–12:00 New title\n\nWhat I learned.\n"
