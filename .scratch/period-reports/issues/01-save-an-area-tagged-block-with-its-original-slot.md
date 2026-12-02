# 01: Save an area-tagged block with its original slot

**What to build:** Schedule a single block for a known area through the normal Time Tracker workflow. Confirm the saved Reminder and record its original local time range for reporting.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] An explicit request for one block in a known area saves the Reminder and records its area, stable Reminder ID, and original time range.
- [x] A block added after a day plan is saved is eligible from its first verified save.
- [x] A failed or uncertain save becomes a reportable original block only after verification. Retrying a verified save reuses the same Reminder and original record.
- [x] Existing work sessions and Reminders remain readable. Previously scheduled blocks with unknown original slots retain unknown history.

## Answer

`add --area` saves the original plan on the Reminder. `time-tracker refresh --change` archives the verified original by Reminder ID in the SQLite `original_blocks` table. A retry of the receipt preserves the first archived record, including after a move. Reminders without original-plan metadata retain unknown history.

Implemented in `66ba5c8`. All 43 tests passed with a simulated Apple Reminders workflow. A separate CLI check verified that an older database still accepts original blocks and disruptions and retains work sessions.
