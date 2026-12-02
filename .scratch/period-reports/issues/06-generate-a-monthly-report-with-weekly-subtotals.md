# 06: Generate a monthly report with weekly subtotals

**What to build:** Generate a calendar-month Markdown report on request with the area comparison, achievements, disruption notes, and weekly subtotals.

**Blocked by:** [04 Explain schedule disruptions and correct the original plan](04-explain-schedule-disruptions-and-correct-the-original-plan.md), [05 Record and report dated achievements](05-record-and-report-dated-achievements.md)

**Status:** resolved

- [x] The monthly report uses La Paz dates and includes only days in the selected calendar month. The first and last weekly rows count only dates inside that month.
- [x] Weekly subtotals reconcile to the monthly totals when the underlying planned time is available. The same rules apply to shared planned time, uncategorized blocks, and unavailable history.
- [x] An in-progress month compares the original plan through the report time and shows the full month's plan separately.
- [x] Achievements appear by achievement date. Disruption notes appear by original planned date.
- [x] A report for a month that begins or ends midweek demonstrates the clipped weekly subtotals.

## Answer

`time-tracker monthly YYYY-MM` uses La Paz month boundaries and clips each weekly subtotal to that month. It uses the same comparison and date rules as the weekly report. Tests reproduce the monthly design example.
