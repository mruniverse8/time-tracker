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

## Use cases

Try the [practice tutorial](TUTORIAL.md) with a disposable Reminders list and SQLite database.

- **Schedule one activity.** `$time-tracker Save a Physics block for reading tomorrow from 09:00 to 10:00.` Time Tracker verifies the Reminder and archives its original slot for reporting.
- **Preview a day plan.** `$time-tracker Plan tomorrow for reinforcement learning, calculus, and the proposal. Show me the plan before saving.` Review the times, areas, topics, and any proposed new areas. Approve the preview when it is ready to save.
- **Record completed work.** `$time-tracker Mark the reading complete and log 45 minutes under Physics.` You can also log work independently of a Reminder.
- **Record an achievement.** `$time-tracker Record that I finished Homework 1 on December 9 under ML with the topic RL.` It appears in the week and month that contain that date.
- **Explain a schedule change.** `$time-tracker Move the Physics reading to Friday at 14:00 because an urgent call took the original slot.` Reports keep the original plan and show the reason on the original date. You can also cancel a block, record that you stopped early, or explicitly correct its original slot.
- **Review the period.** `$time-tracker Save this week's report and last month's report.` The reports compare original planned time with logged work by area. Monthly reports also show weekly subtotals.

### Generate reports from the terminal

Get a Reminders snapshot for the full period, then pass it to the CLI. A weekly report accepts any date in the Monday-through-Sunday week. A monthly report accepts a year and month. Both use La Paz time.

```sh
snapshot_dir="$(mktemp -d)"
/usr/bin/osascript -l JavaScript scripts/reminders.js list 2026-12-07 2026-12-13 > "$snapshot_dir/week.json"
uv run --locked time-tracker weekly 2026-12-09 --reminders "$snapshot_dir/week.json" --save

/usr/bin/osascript -l JavaScript scripts/reminders.js list 2026-12-01 2026-12-31 > "$snapshot_dir/month.json"
uv run --locked time-tracker monthly 2026-12 --reminders "$snapshot_dir/month.json" --save
```

Open periods show the plan through the report time and the full original plan separately. Shared planned time counts once in the total. Older blocks with unknown original slots stay unavailable, and unassigned blocks appear for review outside the productive totals. Run without `--reminders` to report from the archive and work records when Reminders is unavailable. See the [period report examples](docs/period-reports.md).

Ask for a daily report to review the current schedule, interruptions, and recap. The CLI preserves recap revisions and refreshes saved daily reports after verified changes. The `--save` flag writes Markdown to `reports/`. Set `PRODUCTIVITY_REPORTS_DIR` to choose a different directory.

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
