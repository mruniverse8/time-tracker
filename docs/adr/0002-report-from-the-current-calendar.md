# Report from the current calendar

This describes the design for a future enabled integration. The current release has Apple Calendar MCP disabled and generates reports from stored records.

Planned time follows the current Calendar schedule, so moving a block moves its planned minutes to the new date. A recorded disruption retains the original block's label and time so the report for the original date can still explain what happened. This keeps the explanation without requiring a history of every Calendar edit.

The productivity server reads Calendar and Reminders through the Apple MCP when generating a combined report. Each unavailable Apple source is identified in the report, and sections backed by SQLite remain available.

A disruption is recorded against an already moved block using its current event ID and, for a recurring block, its exact moved occurrence start. The caller supplies the original label and explicit ISO start and end date-times when no original snapshot is available; the server never reconstructs them from the moved event. Offset-free ISO times use the configured local time zone and reject ambiguous or nonexistent times. SQLite retains the original date and report even when Calendar is unavailable.

The moved block's notes contain the disruption report (original label and time, reason, and optional details), not the full daily report. Existing notes are preserved. Apple MCP exposes no tag field, so one `⚠️ ` title prefix serves as the warning marker. Updates use `span=this` and change only title and notes. Event identity, calendar source when configured, writability, and occurrence are checked before writing.

The server persists a pending disruption before requesting the Calendar update. A stable report marker identifies its annotation, so retries after a lost response reuse the record and preserve a single warning and report. A fresh read verifies the annotation before marking it complete. Review by original date includes pending records. Retrying the same original block with different report details fails for explicit review instead of replacing a recorded explanation.

Calendar annotations are serialized within one server process to preserve notes across concurrent requests. The provider offers no compare-and-swap operation, so edits from other Calendar clients or separate server processes can still race with annotation; verification detects differing results when observable.
