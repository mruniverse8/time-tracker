# Time Tracker

Use `$time-tracker` in Codex from this repository to plan activities in Apple Reminders and keep local work records. The skill runs Apple scripts and the SQLite CLI directly. Calendar mirroring is optional.

## Set up

Install macOS, Python 3.12 or newer, and `uv`. Run from the repo root.

```sh
uv sync --locked
/usr/bin/osascript -l JavaScript scripts/reminders.js lists
```

On first use, macOS may ask for permission to control Reminders. Allow the request for the app that runs the command. Review it in **System Settings → Privacy & Security → Automation**. Use the same host app for setup and subsequent requests. The default list is named **Reminders**. Use `--list-id ID` before the command to target a separate list during testing.

For an existing tracker, pause writes to the old integration, then verify and copy its database.

```sh
uv run --locked time-tracker backup "$HOME/.local/share/productivity/productivity.sqlite3" --pause-writes
```

The command holds the source database write lock during the copy, checks SQLite integrity and compares work-session, recap-revision, interruption, and pending-annotation counts. It copies to Git-ignored `data/productivity.sqlite3` and keeps the original database. The CLI reports a setup error when its database is absent. To start a new tracker intentionally, run `uv run --locked time-tracker init`. Set `PRODUCTIVITY_DB_PATH` to use a disposable database.

## Use the skill

- `$time-tracker Schedule reading from 9 to 10 tomorrow.`
- `$time-tracker Move reading to Friday from 2 to 3.`
- `$time-tracker Mark reading complete and log 45 minutes under Physics.`
- `$time-tracker Record that an urgent call interrupted the original reading slot.`
- `$time-tracker Generate and save today's report.`

Reports group recorded minutes by area and count overlaps in planned time once. Reminders show completion separately. The CLI preserves recap revisions and refreshes existing daily Markdown files in `reports/` after verified changes. Set `PRODUCTIVITY_REPORTS_DIR` to use a different directory. A read-only report leaves SQLite and saved reports untouched.

## Optional Calendar setup

Run `/usr/bin/osascript -l JavaScript scripts/calendar.js list` and allow the separate macOS Automation request for **Calendar**. In Calendar, create a disposable writable calendar with a name beginning with `Time Tracker Test `. Select a separate writable calendar for mirrors. Use the stable IDs returned by `list`.

```sh
probe_token="$(openssl rand -hex 32)"
/usr/bin/osascript -l JavaScript scripts/calendar.js setup DEST_ID TEST_ID "$probe_token" \
  2027-01-15T13:00:00.000Z 2027-01-15T14:00:00.000Z \
  2027-01-16T13:00:00.000Z 2027-01-16T14:00:00.000Z
```

Choose two free slots on the disposable calendar. Setup must create, read, move, and annotate a linked test event before it writes Git-ignored `data/calendar.json`. After a successful test, you can remove the disposable calendar in Calendar. If discovery fails to return a stable ID or the probe fails, Calendar stays unavailable and the Reminders workflow remains available.

The selected calendar's timed events are checked for overlap, including events created directly in Calendar. Calendar scripting can return series masters in place of expanded occurrences. For each timed recurring series that could overlap, review the occurrence in Calendar before accepting the conflict check. Calendar writes affect only nonrecurring mirrors linked by Reminder ID. Use `calendar.js status` to check setup.

See the [skill command reference](.agents/skills/time-tracker/SKILL.md) for direct Apple and SQLite commands. Run `uv run --locked pytest` for the local suite. Install Node.js to include the Apple-script fixture tests.
