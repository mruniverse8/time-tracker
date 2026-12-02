---
name: time-tracker
description: Preview day plans, schedule Apple Reminders, record work and achievements, and generate daily, weekly, and monthly reports.
---

Run commands from the repo root. Resolve relative dates in the user's local time zone. Apple Reminders holds the current schedule. SQLite holds original slots for area-tagged blocks, work sessions, recap revisions, achievements, and disruptions. The optional writable Apple Calendar mirrors reminders and provides conflict checks.

## Plan and complete activities

Run Apple commands directly with the existing approval rule.

```sh
/usr/bin/osascript -l JavaScript scripts/reminders.js list YYYY-MM-DD
/usr/bin/osascript -l JavaScript scripts/reminders.js get ID
/usr/bin/osascript -l JavaScript scripts/reminders.js add YYYY-MM-DD HH:MM HH:MM "Title"
/usr/bin/osascript -l JavaScript scripts/reminders.js add --area "Area" YYYY-MM-DD HH:MM HH:MM "Title"
/usr/bin/osascript -l JavaScript scripts/reminders.js move ID ORIGINAL_START ORIGINAL_END YYYY-MM-DD HH:MM HH:MM
/usr/bin/osascript -l JavaScript scripts/reminders.js cancel ID CURRENT_START CURRENT_END
/usr/bin/osascript -l JavaScript scripts/reminders.js complete ID
```

Use the existing Reminders list. Ask when a title matches multiple records or an essential detail is missing. Use the stable ID and ISO start and end from the verified current record for a move or cancellation. A time range whose end clock is earlier than its start continues into the next day. On a conflict, show the affected activities and ask whether to change the time or proceed. On approval, put `--allow-conflict` right after `add`, `add-plan`, or `move`. Confirm destructive or bulk edits with the user.

Use `add --area` when the user explicitly requests one block in a known area. If the save response is uncertain, inspect the destination and retry with the same date, times, title, and area to get a verified receipt. Refresh with that receipt to archive the original slot in SQLite, even if the fresh Reminders snapshot is unavailable. Check the `original_blocks` entry for the Reminder ID, area, and original time range. To retry the refresh after a verified save, reuse its receipt, including after the block moves.

Save the write output as a JSON receipt in a temporary directory. If the output is uncertain, read the original ID when available and list the destination before retrying. Reuse the original arguments, including the original range for a move. After a verified Reminder change, fetch a fresh `reminders.js list` snapshot covering every date in `affected_dates`. Save it as JSON and run `uv run --locked time-tracker refresh --change RECEIPT --reminders SNAPSHOT`. Review the reports for all affected dates and report any refresh errors or warnings. If Reminders becomes unavailable, refresh from SQLite and retry the recap update once the fresh snapshot is available. Skip the refresh when the receipt has no affected dates. Use the same procedure for completion. Log actual work separately.

A Calendar failure can leave a saved Reminder with `calendar.status: pending`. Report the pending sync and the stable Reminder ID. Retry with `/usr/bin/osascript -l JavaScript scripts/calendar.js sync ID`. This reads the current Reminder and reconciles the linked mirror. If Calendar returns conflicts, show them and get the user's decision. For a recurring conflict candidate, verify the occurrence in Calendar. When the user approves an overlap, append `--allow-conflict` to the sync command. Show Calendar as unavailable when setup or access fails. See the [setup guide](../../../README.md#optional-calendar-setup).

## Preview and save a day plan

Write a draft JSON object with a `blocks` array. Each block has `start`, `end`, and `title`, plus `area` and `topic` when supplied.

```sh
uv run --locked time-tracker plan-preview YYYY-MM-DD DRAFT > PREVIEW
uv run --locked time-tracker plan-approve PREVIEW > APPROVED
/usr/bin/osascript -l JavaScript scripts/reminders.js add-plan APPROVED > RECEIPT
```

Show the preview's Markdown, including newly proposed areas. If it returns `needs_area`, show its suggestions and ask which area to use, then preview the updated draft. After the user approves the preview, run `plan-approve`, save the approved blocks, and refresh using the verified receipt. When only some blocks verify, archive those saves and retry the same approved plan to recover the remaining blocks.

## Record and review work

```sh
uv run --locked time-tracker log YYYY-MM-DD MINUTES "Area"
uv run --locked time-tracker sessions YYYY-MM-DD
uv run --locked time-tracker recap YYYY-MM-DD
uv run --locked time-tracker recap YYYY-MM-DD --save "User's recap"
uv run --locked time-tracker report YYYY-MM-DD --reminders SNAPSHOT
uv run --locked time-tracker weekly YYYY-MM-DD --reminders SNAPSHOT
uv run --locked time-tracker monthly YYYY-MM --reminders SNAPSHOT
uv run --locked time-tracker achievement YYYY-MM-DD "Accomplishment" --area "Area" --topic "Topic"
```

For a report, save the output from `reminders.js list YYYY-MM-DD` as the snapshot. Omit `--reminders` if the app is unavailable, and identify the missing source. Use `--save` only when the user wants a saved report. For a recap correction, preserve sections and wording outside the requested edit. Use the SQLite backup setup in the README if the database is missing.

For period reports, use `reminders.js list FIRST LAST` with the full La Paz week or month. A weekly date selects its Monday-through-Sunday week. Add `--as-of` for an explicit report time. Run the report again when the user wants it regenerated.

For an achievement, pass `--area` once per area and include `--topic` if the user names one. When `achievement` returns `needs_area`, ask its question and show its suggestions. Use `--topic-only` after the user confirms that the topic should stand alone.

## Record interruptions

For a move or cancellation, append `--reason "Reason" --details "Details"` when the user provides those values. Refresh with the verified receipt to record the change against the original plan. To record that work stopped early or that a disruption occurred regardless of rescheduling, log the interruption separately using the original title and time range.

```sh
uv run --locked time-tracker interrupt "Original title" ORIGINAL_START ORIGINAL_END "Reason" --details "Details" --reminder-id ID
uv run --locked time-tracker interruptions YYYY-MM-DD
uv run --locked time-tracker pending ID
uv run --locked time-tracker correct-original ID ORIGINAL_START ORIGINAL_END
```

Supply ISO date-times and include the offset when available. Omit `--details` and `--reminder-id` when absent. Use one JSON object from the `interrupt` result or the `pending` list as the annotation input.

Use `correct-original` when the user explicitly corrects the original slot. The command updates the reporting archive. Use `move` for a change to the current schedule.

```sh
/usr/bin/osascript -l JavaScript scripts/calendar.js annotate INTERRUPTION_JSON
uv run --locked time-tracker annotation-verified ANNOTATION_RESULT_JSON
```

Run `annotation-verified` after Calendar returns `annotated`. A failed annotation stays pending. A retry can reconcile a pending mirror first and then annotate it. An old pending interruption without a Reminder ID remains visible by its original date. Refresh the report for the original date with `uv run --locked time-tracker refresh YYYY-MM-DD --reminders SNAPSHOT`. Add the move receipt to that command if a reschedule also succeeded. Verify both dates.
