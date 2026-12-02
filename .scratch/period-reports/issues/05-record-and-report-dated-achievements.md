# 05: Record and report dated achievements

**What to build:** Record a dated accomplishment from the Time Tracker workflow and show it in the report for the period when it happened. For example, "Finished Homework 1" appears under ML and RL.

**Blocked by:** [02 Compare planned and logged time in the weekly report](02-compare-planned-and-logged-time-in-the-weekly-report.md), [03 Preview day plans and approve area suggestions](03-preview-day-plans-and-approve-area-suggestions.md)

**Status:** resolved

- [x] An achievement can be saved with an area, a topic, or both. A known topic with one area uses that area, and an unclear area triggers a suggestion and a question.
- [x] A user can record an achievement independently of any goal, work session, or Reminder completion.
- [x] The weekly report shows the achievement date, area, topic if supplied, and accomplishment. Its date determines which week includes it.

## Answer

`time-tracker achievement` saves a dated accomplishment with areas, a topic, or both. It infers a uniquely mapped area and asks for a choice when the topic is ambiguous. Reports include achievements by date.
