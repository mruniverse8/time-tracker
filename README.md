# Personal productivity MCP

A local productivity server for Codex. The design uses Apple Calendar for the schedule, Apple Reminders for tasks, and SQLite for actual time, goals, and notes.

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

## Generate a daily report

Call `generate_daily_report` with `{"date": "2025-01-15"}`. The structured result contains `date` and `markdown`, with recorded minutes grouped by area and a daily total. A day without sessions reports zero recorded minutes. Every call reads the latest saved sessions, so calling again after logging time regenerates the report. The tool returns Markdown to Codex without saving a Markdown file. This report currently covers recorded work only; planned Calendar time is not included.

The renderer is `productivity.daily_report.render_daily_report(work_date, sessions)`, separate from the server's record lookup so future planned-time sections can be composed there.

## Planned daily workflow

1. Review today's Calendar blocks and due reminders before you begin. Changes that overlap another event prompt a warning in Codex.
2. Use Calendar alerts for time blocks and timed reminders for tasks. Use Siri or a separate script if you want a timer while you work.
3. Tell Codex how much time you spent and what interrupted the plan. Log time during the day or afterward.
4. Add or edit the daily recap. Generate a daily, weekly, or monthly Markdown report when you need it.

## Future work

**Weekly Priorities** is a conversation about what you want to get done in the coming week. Once you agree on the priorities, Codex can turn them into Calendar blocks and Reminders tasks. The daily workflow can review and change those same records.
