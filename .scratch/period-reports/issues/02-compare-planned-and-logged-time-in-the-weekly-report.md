# 02: Compare planned and logged time in the weekly report

**What to build:** Generate a Markdown report on request for a Monday-through-Sunday week in La Paz time. Compare original planned time with recorded productive time by area.

**Blocked by:** [01 Save an area-tagged block with its original slot](01-save-an-area-tagged-block-with-its-original-slot.md)

**Status:** resolved

- [x] Each area shows original planned time, recorded productive time, and the difference as recorded minus planned. A closed week uses the full period.
- [x] An in-progress week shows the local report time, compares the original plan through that time, and shows the full week's original planned total separately.
- [x] Count only the part of a block inside the comparison period. Count overlaps within one area once. Put overlap across areas in Shared planned time and include it once in the total.
- [x] List unassigned blocks for review outside productive totals. Where the original plan is unknown, show the affected planned time and difference as unavailable while retaining recorded work.
- [x] Time figures agree with the weekly example in the report design.

## Answer

`time-tracker weekly YYYY-MM-DD` compares archived planned time with recorded work in a La Paz week. The report clips intervals, counts shared time once, and shows unavailable history and uncategorized blocks. Tests reproduce the weekly design example.
