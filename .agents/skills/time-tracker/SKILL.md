---
name: time-tracker
description: Use the Time Tracker's productivity MCP to log work sessions, review recorded time, generate daily reports, save or read daily recaps, check the server, or find saved schedule disruptions.
---

# Time Tracker

Use the MCP server named `productivity`. Choose the tool from the request and pass dates in `YYYY-MM-DD` format. Resolve relative dates in the user's local time zone. Use local today for a short log or daily report request without a date.

Apple Calendar MCP is disabled for the Time Tracker. For calendar requests, tell the user the integration is planned for a future iteration. Do not connect to Apple Calendar, read or change events, record new schedule disruptions, or use a different calendar tool as a fallback. Continue with any requested SQLite-backed work.

| Request | Tool |
| --- | --- |
| Log 25 minutes under ML | `log_work_session` with the area, date, and positive whole minutes |
| What did I log yesterday? | `list_work_sessions` |
| Generate today's daily report | `generate_daily_report` |
| Save this as today's recap | `save_daily_recap` with the date and the user's wording |
| Show today's recap | `get_daily_recap` |
| Show saved disruptions for yesterday | `list_disruptions` for the original date |
| Is the tracker connected? | `connection_check` |

Each log call adds a session. If an identical request looks like a replay, check the day's sessions and ask whether to add another when a match exists. Confirm writes from successful tool results. After an uncertain write, check the stored record before retrying.

Return the report's recorded minutes and its Calendar-disabled status. Use the returned totals for a table if requested. Save the Markdown only when asked.
