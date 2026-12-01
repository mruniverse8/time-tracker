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

Call `generate_daily_report` with `{"date": "2025-01-15"}`. The structured result contains `date` and `markdown`. Each call reads the current Calendar schedule and saved work sessions. Planned minutes follow blocks when they move, and overlapping planned minutes count once. Recorded minutes are grouped by area and total zero on a day without work sessions.

Recorded schedule disruptions appear on the original day, even after the block moves. If Apple Calendar is unavailable, the report flags planned time as unavailable and still shows the SQLite-backed sections. The tool returns Markdown to Codex without saving a Markdown file.

## Save and review a daily recap

Ask Codex to save a recap for a date in `YYYY-MM-DD` format. Use `save_daily_recap` with `date` and `text` to add or edit the recap, and `get_daily_recap` with `date` to read the current wording. The read tool returns `text: null` when the date has no recap.

A recap is optional and can be saved on a day with no logged work or planned blocks. Editing a recap keeps the previous wording in SQLite. Regenerate the daily report to see the current recap, including when Apple Calendar is unavailable.

### Try a recap in Codex

From the repository directory, launch Codex with a disposable database and Calendar disabled. The command applies these settings to this launch only.

```sh
recap_test_db="$(mktemp -d)/productivity.sqlite3"
codex \
  -c 'mcp_servers.productivity.enabled=false' \
  -c "mcp_servers.productivity_recap_test={command=\"$(pwd)/.venv/bin/python\",args=[\"-m\",\"productivity\"],env={PRODUCTIVITY_DB_PATH=\"$recap_test_db\",PRODUCTIVITY_CALENDAR=\"\"}}"
```

1. Ask the `productivity_recap_test` MCP to save “I planned to study but took an urgent call.” as the recap for `2026-12-01`.
2. Ask for the daily report for `2026-12-01`. Check that it shows your recap and flags Calendar as unavailable.
3. Ask to change the recap to “I took an urgent call and studied afterward.”
4. Ask to regenerate the report. Check that it shows the edited wording once.

To check persistence, exit Codex and run the `codex` command again from the same shell. Ask for the recap for `2026-12-01`.

## Planned daily workflow

1. Review today's Calendar blocks and due reminders before you begin. Changes that overlap another event prompt a warning in Codex.
2. Use Calendar alerts for time blocks and timed reminders for tasks. Use Siri or a separate script if you want a timer while you work.
3. Tell Codex how much time you spent and what interrupted the plan. Log time during the day or afterward.
4. Add or edit the daily recap. Generate a daily, weekly, or monthly Markdown report when you need it.

## Future work

**Weekly Priorities** is a conversation about what you want to get done in the coming week. Once you agree on the priorities, Codex can turn them into Calendar blocks and Reminders tasks. The daily workflow can review and change those same records.

## Read planned Calendar blocks

`list_planned_blocks(date="2026-12-01")` reads timed events intersecting the selected local day. Configure the productivity server process with `PRODUCTIVITY_APPLE_CALENDAR_MCP` set to an absolute path to an already installed [Puhavik/apple-calendar-mcp](https://github.com/Puhavik/apple-calendar-mcp) executable, and `PRODUCTIVITY_CALENDAR` set to the productivity calendar name. For duplicate names, use the provider's `Title (Source)` form. The server never installs this provider or changes Codex configuration.

The adapter was checked against [`main.swift` at ec2cd37634ea95a93b674f791c9b2de05ef27a67](https://github.com/Puhavik/apple-calendar-mcp/blob/ec2cd37634ea95a93b674f791c9b2de05ef27a67/main.swift). `list_planned_blocks` calls `list_events` with `from` and `to` at midnight and reads the `structuredContent.events` payload. The upstream executable requests Calendar and Reminders permissions at startup; configure and authorize it separately. The automated tests use an isolated stdio fixture with the upstream request and response shapes and do not read or change Calendar data.

Dates and provider timestamps use the host's local IANA time zone, taken from `TZ` when set or `/etc/localtime`. The time zone is passed as `TZ` to the provider alongside the MCP SDK's standard subprocess environment; other project environment variables are not forwarded. Use an IANA name such as `America/La_Paz` for `TZ`. Results expose `time_zone`, aware ISO `day_start` and `day_end`, and each block's original `start` and `end`, plus `clipped_start` and `clipped_end` within the half-open day. All-day events and events touching only a day boundary are excluded. Each block retains the provider's event `id`, calendar title, and raw `occurrence_start` for a recurring occurrence; these must travel together when resolving a later change. Overlaps remain separate for a report to union their intervals.

An empty day returns `status="available"` with `blocks=[]`. Missing configuration, provider errors, a 15-second timeout, malformed events, and ambiguous or nonexistent local timestamps return `status="unavailable"` with a reason and no blocks. The provider's minute-resolution, offset-free timestamps cannot disambiguate a repeated daylight-saving hour. This tool performs no Calendar writes.
