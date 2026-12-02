# 04: Explain schedule disruptions and correct the original plan

**What to build:** Keep the original comparison meaningful after work stops early, moves, or is canceled. Show the reason on the original date and support an explicit correction when the original plan contains an error.

**Blocked by:** [02 Compare planned and logged time in the weekly report](02-compare-planned-and-logged-time-in-the-weekly-report.md)

**Status:** resolved

- [x] Moving a block to another week updates the current Reminder and keeps the original planned time in the source week. The destination week adds only separately planned blocks or recorded work.
- [x] Canceling a block preserves its original planned time. Show the activity, original slot, and any recorded reason and details on the original date.
- [x] A reason recorded for stopping early appears on the original date. Recorded productive minutes still come from work sessions for the area.
- [x] An explicit correction updates the original plan. Regenerating the affected weekly report reflects the corrected minutes.

## Answer

Verified moves and cancellations record notes on the original date. The existing interruption command records early stops. `correct-original` updates the archived slot and a replayed receipt preserves the correction.
