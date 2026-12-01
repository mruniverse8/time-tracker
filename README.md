# Personal productivity MCP

A local productivity server for Codex that stores recorded work time in SQLite.

**Apple Calendar MCP is disabled in this release.** The Time Tracker skill and productivity server leave Apple Calendar untouched, even if a provider is configured. You can still log work, review saved records, write daily recaps, and generate daily reports.

## Run the connection check

Install Python 3.12 or newer and `uv`. From the repository directory, set up the environment and register the server with Codex.

```sh
uv sync --locked
codex mcp add productivity -- "$(pwd)/.venv/bin/python" -m productivity
```

Open a fresh Codex conversation and ask it to call `connection_check` on the `productivity` server. The tool returns `{"status":"ok"}`. Codex starts the server as a local process and sends MCP messages over its standard input and output, called stdio.

Run the same discovery and call with `uv run --locked pytest`. If Codex cannot start the server, check that `codex mcp get productivity` points to this checkout's Python environment.

## Log and review work sessions

Ask Codex to call `log_work_session` with an area, a date in `YYYY-MM-DD` format, and a positive whole number of minutes. For example:

```json
{"area": "Machine learning", "date": "2025-01-15", "minutes": 45}
```

The tool returns the saved session's `id`, `area`, `date`, and `minutes`. Backdated entries are supported. Call `list_work_sessions` with `{"date": "2025-01-15"}` to receive `{"sessions": [...]}` for that day; days without records return an empty list. Each log call creates a separate session. Logging time never completes or changes an Apple reminder.

Sessions persist in `~/.local/share/productivity/productivity.sqlite3` across server restarts. Set `PRODUCTIVITY_DB_PATH` to a different SQLite file when registering the server; parent directories are created automatically:

```sh
codex mcp add productivity --env PRODUCTIVITY_DB_PATH="$HOME/.local/share/productivity/productivity.sqlite3" -- "$(pwd)/.venv/bin/python" -m productivity
```

The storage read interface for future reports is `productivity.storage.configured_store().list_work_sessions(start_date, end_date=None)`. It accepts Python `datetime.date` values and returns `WorkSession` records (`id`, `area`, `date`, `minutes`), ordered by date then ID. Both bounds are inclusive; omitting `end_date` reads one day. A reversed range raises `ValueError`.

## Use the Time Tracker skill

Run Codex from this checkout and start with `$time-tracker` followed by what you want to do. The skill selects the matching tool on the `productivity` server.

- `$time-tracker Log 25 minutes under ML today.`
- `$time-tracker What did I log yesterday?`
- `$time-tracker Generate today's daily report.`

The skill resolves relative dates in your local time zone. Logging is optional. Each log request adds a session, and reports count saved sessions only.

## Generate a daily report

Ask Codex to generate a report, or call `generate_daily_report` with `{"date": "2025-01-15"}`. The tool returns the date and Markdown. It groups recorded minutes by area, shows zero recorded minutes for a day without work sessions, and includes the current recap and any saved disruptions for that date.

The planned-time section says Apple Calendar MCP is disabled. Ask Codex to save the Markdown to a file if you want a copy.

## Save and review a daily recap

Ask Codex to save a recap for a date in `YYYY-MM-DD` format. Use `save_daily_recap` with `date` and `text` to add or edit the recap, and `get_daily_recap` with `date` to read the current wording. The read tool returns `text: null` when the date has no recap.

A recap is optional and can be saved on a day with no logged work. Editing a recap keeps the previous wording in SQLite. Regenerate the daily report to see the current recap.

### Try a recap in Codex

From the repository directory, launch Codex with a disposable database. The command applies these settings to this launch only.

```sh
recap_test_db="$(mktemp -d)/productivity.sqlite3"
codex \
  -c 'mcp_servers.productivity.enabled=false' \
  -c "mcp_servers.productivity_recap_test={command=\"$(pwd)/.venv/bin/python\",args=[\"-m\",\"productivity\"],env={PRODUCTIVITY_DB_PATH=\"$recap_test_db\"}}"
```

1. Ask the `productivity_recap_test` MCP to save “I planned to study but took an urgent call.” as the recap for `2026-12-01`.
2. Ask for the daily report for `2026-12-01`. Check that it includes your recap and marks Calendar MCP as disabled.
3. Ask to change the recap to “I took an urgent call and studied afterward.”
4. Ask to regenerate the report. Check that it shows the edited wording once.

To check persistence, exit Codex and run the `codex` command again from the same shell. Ask for the recap for `2026-12-01`.

## Future Apple Calendar integration

Reading planned blocks, creating or moving Calendar events, and annotating moved events are reserved for a future iteration. The current MCP exposes neither planned-block reads nor disruption recording. The [Calendar design decision](docs/adr/0002-report-from-the-current-calendar.md) describes how planned time and disruptions would work with an enabled provider.

Weekly priorities remain a future workflow for turning agreed plans into Calendar blocks and Reminders tasks.
