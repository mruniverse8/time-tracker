# A day with the Time Tracker

Plan a day across ML, MATH, and Project 1. Then move a block, optionally log your work, and generate a daily report. Replace `2026-12-02` with the date you want to try.

The tracker picks up your computer’s local time zone automatically. To change the time zone the tracker uses for Calendar, set `TZ` for the productivity MCP server to an IANA name such as `America/La_Paz`. You can leave the time zone out of the prompts below.

## 1. Plan three blocks in Apple Calendar

```text
Create three timed blocks on my productivity calendar for 2026-12-02.
09:00–09:45 for ML. Train a baseline model and note its validation score.
10:00–10:30 for MATH. Solve five derivative problems and check the answers.
14:00–15:00 for Project 1. Draft the proposal outline.
Check for overlaps before creating the blocks, then show me what was scheduled.
```

You should see three blocks in Apple Calendar. If Codex has no Calendar write access, create them in the Calendar app. Ask Codex to list the planned blocks for the date to check what the tracker can read.

## 2. Move a block and record the disruption

```text
An urgent call took the original slot for my Project 1 block on 2026-12-02.
Find the proposal block originally scheduled for 14:00–15:00.
Check whether 15:30–16:30 is free, then move the existing block there.
After the move, record a disruption for the original time with the reason "Other task".
Use "An urgent call took the original slot" as the details.
Confirm the new time and show the disruption for 2026-12-02.
```

If you moved the block yourself, give Codex the original title and times, the new time, and the reason. The disruption appears on the date of the original slot. The planned minutes follow the moved block.

## 3. Log time if you want a record of it

> **Warning.** Logging is optional. The report counts only the minutes you explicitly log. If you skip this step, you can still generate a report. A day with no saved sessions shows zero recorded minutes.

You can log several sessions together at the end of the day.

```text
Log three separate work sessions for 2026-12-02.
Log 40 minutes under ML for training the baseline model.
Log 25 minutes under MATH for solving and checking derivative problems.
Log 50 minutes under Project 1 for drafting the proposal outline.
List the saved sessions for that date and show the total.
```

You should see three entries totaling 115 minutes. Each logging call adds a session, so repeating this prompt adds another three entries.

## 4. Generate the daily report

You can say **“Generate today’s daily report.”** The tracker automatically calculates total planned time and lists recorded minutes by area. It also includes any saved disruption or daily recap. The built-in Markdown report uses headings and lists. Ask Codex for a table if you want the totals displayed that way.

```text
Generate the daily report for 2026-12-02.
Add a summary table with planned minutes, recorded minutes by area, and total recorded minutes.
Include the Project 1 disruption under the table.
If Calendar is unavailable, mark planned time as unavailable.
Save the Markdown to reports/2026-12-02.md and show me the path.
```

The tool returns Markdown in chat. The last line asks Codex to save a copy. With Calendar available and all three sessions logged, the summary table looks like this.

| Time | Minutes |
| --- | ---: |
| Total planned | 135 |
| ML recorded | 40 |
| MATH recorded | 25 |
| Project 1 recorded | 50 |
| Total recorded | 115 |

The report also shows that an urgent call took the original 14:00–15:00 Project 1 slot. Moving the full hour to later that day kept the planned total at 135 minutes.
