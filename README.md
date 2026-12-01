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

## Planned daily workflow

1. Review today's Calendar blocks and due reminders before you begin. Changes that overlap another event prompt a warning in Codex.
2. Use Calendar alerts for time blocks and timed reminders for tasks. Use Siri or a separate script if you want a timer while you work.
3. Tell Codex how much time you spent and what interrupted the plan. Log time during the day or afterward.
4. Add or edit the daily recap. Generate a daily, weekly, or monthly Markdown report when you need it.

## Future work

**Weekly Priorities** is a conversation about what you want to get done in the coming week. Once you agree on the priorities, Codex can turn them into Calendar blocks and Reminders tasks. The daily workflow can review and change those same records.
