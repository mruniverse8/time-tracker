# Weekly and monthly report design

Weekly and monthly reports compare original planned time with recorded productive time by area. They also show dated achievements and schedule disruptions. Both reports run on request in the America/La_Paz time zone.

## Report periods

A week runs from Monday through Sunday. A month includes all dates in the calendar month. The monthly report includes a week-by-week table that counts only dates within that month.

An open period is labeled **In progress** and shows the local date and time of the report. The comparison uses original planned time through that time. A separate line shows original planned time for the full period, including upcoming blocks. A closed period compares the full original plan with all work sessions dated within the period.

## Planned and recorded time

Capture each block's original time range when it is first saved, including blocks added after a day plan is approved. A move or cancellation leaves the original time on its original date. An explicit correction can fix an error in the original plan. Show unknown original planned time as **Unavailable** and leave the corresponding difference unavailable. See the [reporting decision](adr/0003-keep-the-original-plan-for-period-reports.md).

The comparison includes blocks assigned to a productive area. List unassigned blocks under **Uncategorized blocks** for review. Count overlaps within the same area once. When different areas overlap, put the overlapping minutes in **Shared planned time** and count them once in the total. The difference is recorded productive time minus original planned time.

## Areas and daily planning

The report uses the same area names for planned blocks, work sessions, and achievements. A topic adds detail within an area. When a topic belongs to one known area, use that area. When the area is unclear, ask and suggest an existing area or a new one.

A request such as "plan today" produces a preview with the proposed blocks, times, areas, and any topics. Identify proposed new areas in that preview. Approving the preview accepts the named areas and authorizes saving the plan. An explicit request to save one block with a known area can go through directly. See the [glossary](../GLOSSARY.md).

## Achievements and schedule disruptions

An achievement records what happened and when. It has an area, a topic, or both. "Finished Homework 1" under ML and RL is an achievement even if you never set it as a goal.

Show disruptions on the original date with the activity, original time range, and any recorded reason and details. This covers work that stopped early, moved, or was canceled. Work sessions supply the actual minutes in the area table.

## Weekly example

**Weekly report · December 7 to 13, 2026**<br>
**In progress · As of December 10 at 18:00, La Paz**<br>
Illustrative figures.

| Area | Original planned through now | Recorded productive time | Difference |
| --- | ---: | ---: | ---: |
| ML | 4h | 3h 30m | −30m |
| MATH | 2h | 2h 30m | +30m |
| Project 1 | 1h 30m | 1h | −30m |
| Shared planned time | 30m | | |
| **Total** | **8h** | **7h** | **−1h** |

**Original planned time for the full week** · 11h

### Achievements

- December 9 · ML, RL · Finished Homework 1.

### Schedule disruptions and notes

- December 8 · ML, RL · Homework 1, originally 14:00 to 15:30 · Other task · Stopped early to take an urgent call.
- December 10 · Project 1 · Proposal review, originally 15:00 to 15:30 · Other · Canceled because the reviewer was unavailable.

## Monthly example

**Monthly report · December 2026**<br>
Illustrative figures. The monthly report uses the same area, achievement, and disruption sections, with the following week-by-week table after the area table.

| Dates in December | Original planned time | Recorded productive time | Difference |
| --- | ---: | ---: | ---: |
| December 1 to 6 | 4h | 3h | −1h |
| December 7 to 13 | 11h | 9h | −2h |
| December 14 to 20 | 8h | 8h | 0h |
| December 21 to 27 | 6h | 5h | −1h |
| December 28 to 31 | 3h | 2h | −1h |
| **Total** | **32h** | **27h** | **−5h** |
