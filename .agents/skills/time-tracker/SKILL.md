---
name: time-tracker
description: Schedule timed Apple Reminders, move activities, mark tasks complete, log productive work, record interruptions, and generate daily reports or recaps in this repo.
---

Run commands from the repo root. Resolve relative dates in the user's local time zone. Apple Reminders holds the current schedule. SQLite holds original slots for area-tagged blocks, work sessions, recap revisions, and interruptions. The optional writable Apple Calendar mirrors reminders and provides conflict checks.

## Plan and complete activities

Run Apple commands directly with the existing approval rule.

```sh
/usr/bin/osascript -l JavaScript scripts/reminders.js list YYYY-MM-DD
/usr/bin/osascript -l JavaScript scripts/reminders.js get ID
/usr/bin/osascript -l JavaScript scripts/reminders.js add YYYY-MM-DD HH:MM HH:MM "Title"
/usr/bin/osascript -l JavaScript scripts/reminders.js add --area "Area" YYYY-MM-DD HH:MM HH:MM "Title"
/usr/bin/osascript -l JavaScript scripts/reminders.js move ID ORIGINAL_START ORIGINAL_END YYYY-MM-DD HH:MM HH:MM
/usr/bin/osascript -l JavaScript scripts/reminders.js complete ID
```

Use the existing Reminders list. Ask when a title matches multiple records or an essential detail is missing. Use the stable ID and ISO start and end from the verified current record for a move. A time range whose end clock is earlier than its start continues into the next day. A save or move requested by the user runs directly. On a conflict, show the affected activities and ask whether to change the time or proceed. On approval, put `--allow-conflict` right after `add` or `move`. Confirm destructive or bulk edits with the user.

Use `add --area` when the user explicitly requests one block in a known area. If the save response is uncertain, inspect the destination and retry with the same date, times, title, and area to get a verified receipt. Refresh with that receipt to archive the original slot in SQLite, even if the fresh Reminders snapshot is unavailable. Check the `original_blocks` entry for the Reminder ID, area, and original time range. To retry the refresh after a verified save, reuse its receipt, including after the block moves.

Save the write output as a JSON receipt in a temporary directory. If the output is uncertain, read the original ID when available and list the destination before retrying. Reuse the original arguments, including the original range for a move. After a verified Reminder change, fetch a fresh `reminders.js list` snapshot covering every date in `affected_dates`. Save it as JSON and run `uv run --locked time-tracker refresh --change RECEIPT --reminders SNAPSHOT`. Review the reports for all affected dates and report any refresh errors or warnings. If Reminders becomes unavailable, refresh from SQLite and retry the recap update once the fresh snapshot is available. Skip the refresh when the receipt has no affected dates. Use the same procedure for completion. Log actual work separately.

A Calendar failure can leave a saved Reminder with `calendar.status: pending`. Report the pending sync and the stable Reminder ID. Retry with `/usr/bin/osascript -l JavaScript scripts/calendar.js sync ID`. This reads the current Reminder and reconciles the linked mirror. If Calendar returns conflicts, show them and get the user's decision. For a recurring conflict candidate, verify the occurrence in Calendar. When the user approves an overlap, append `--allow-conflict` to the sync command. Show Calendar as unavailable when setup or access fails. See the [setup guide](../../../README.md#optional-calendar-setup).

## Record and review work

```sh
uv run --locked time-tracker log YYYY-MM-DD MINUTES "Area"
uv run --locked time-tracker sessions YYYY-MM-DD
uv run --locked time-tracker recap YYYY-MM-DD
uv run --locked time-tracker recap YYYY-MM-DD --save "User's recap"
uv run --locked time-tracker report YYYY-MM-DD --reminders SNAPSHOT
```

For a report, save the output from `reminders.js list YYYY-MM-DD` as the snapshot. Omit `--reminders` if the app is unavailable, and identify the missing source. Use `--save` only when the user wants a saved report. For a recap correction, preserve sections and wording outside the requested edit. Use the SQLite backup setup in the README if the database is missing.

## Record interruptions

Use the original slot's title, start, and end, even when the user skipped the activity or moved it to another date. If a move is requested, preserve the original range before the move. Record the interruption independently so it survives an unavailable Calendar or a failed reschedule.

```sh
uv run --locked time-tracker interrupt "Original title" ORIGINAL_START ORIGINAL_END "Reason" --details "Details" --reminder-id ID
uv run --locked time-tracker interruptions YYYY-MM-DD
uv run --locked time-tracker pending ID
```

Supply ISO date-times and include the offset when available. Omit `--details` and `--reminder-id` when absent. Use one JSON object from the `interrupt` result or the `pending` list as the annotation input.

```sh
/usr/bin/osascript -l JavaScript scripts/calendar.js annotate INTERRUPTION_JSON
uv run --locked time-tracker annotation-verified ANNOTATION_RESULT_JSON
```

Run `annotation-verified` after Calendar returns `annotated`. A failed annotation stays pending. A retry can reconcile a pending mirror first and then annotate it. An old pending interruption without a Reminder ID remains visible by its original date. Refresh the report for the original date with `uv run --locked time-tracker refresh YYYY-MM-DD --reminders SNAPSHOT`. Add the move receipt to that command if a reschedule also succeeded. Verify both dates.
