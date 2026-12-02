# A day with Time Tracker

Plan a day across ML, MATH, and Project 1. Move one activity after an interruption, record an achievement, and compare the original plan with your logged work.

## Set up a practice tracker

Run the first two commands in the [setup instructions](README.md#set-up) to install the CLI and grant macOS Automation access to Reminders. You will create a practice database below. Keep one terminal open at the repo root for all the commands below.

Create a fresh list named **Time Tracker Tutorial** in Apple Reminders. Find its ID in the output of this command.

```bash
/usr/bin/osascript -l JavaScript scripts/reminders.js lists
```

Paste the ID into `list_id`. Use the sample date or choose another day in your local time zone.

```bash
list_id='PASTE_LIST_ID_HERE'
day='2026-12-02'
tutorial_dir="$(mktemp -d)"
export PRODUCTIVITY_DB_PATH="$tutorial_dir/productivity.sqlite3"
export PRODUCTIVITY_REPORTS_DIR="$tutorial_dir/reports"
uv run --locked time-tracker init
```

The command prints the path to your practice database. The Apple commands use the tutorial list through `--list-id`. Calendar mirroring applies to the default Reminders list, so the tutorial works with either Calendar setting.

## Plan three activities

Draft time to train a baseline model, solve derivative problems, and draft a proposal outline. Preview the schedule before saving it.

```bash
cat > "$tutorial_dir/draft.json" <<'JSON'
{
  "blocks": [
    {"start": "09:00", "end": "09:45", "title": "Train a baseline model", "area": "ML", "topic": "RL"},
    {"start": "10:00", "end": "10:30", "title": "Solve five derivative problems", "area": "MATH"},
    {"start": "14:00", "end": "15:00", "title": "Draft the proposal outline", "area": "Project 1"}
  ]
}
JSON
uv run --locked time-tracker plan-preview "$day" "$tutorial_dir/draft.json" > "$tutorial_dir/preview.json"
uv run --locked python -c 'import json, sys; print(json.load(sys.stdin)["markdown"])' < "$tutorial_dir/preview.json"
```

The preview marks the three new areas. Review the plan, then approve it and run the Reminder save. Save the recap before refreshing it with the schedule.

```bash
uv run --locked time-tracker plan-approve "$tutorial_dir/preview.json" > "$tutorial_dir/approved.json"
/usr/bin/osascript -l JavaScript scripts/reminders.js --list-id "$list_id" add-plan "$tutorial_dir/approved.json" > "$tutorial_dir/added.json"
cat "$tutorial_dir/added.json"
uv run --locked time-tracker recap "$day" --save "I want to finish the proposal outline today."
```

Check for `"status": "saved"` and three Reminder IDs. If the script returns a conflict, inspect the tutorial list and choose a free slot. If the write result is uncertain, list the day before retrying.

```bash
/usr/bin/osascript -l JavaScript scripts/reminders.js --list-id "$list_id" list "$day" > "$tutorial_dir/reminders.json"
uv run --locked time-tracker refresh --change "$tutorial_dir/added.json" --reminders "$tutorial_dir/reminders.json"
```

The report shows 135 planned minutes and zero recorded minutes. The refresh archives the three original slots. The recap includes your sentence and the three entries under **Planned activities**.

## Record an interruption and move the proposal

An urgent call takes the original 14:00 to 15:00 slot. Read the proposal Reminder ID and original range from the third entry in the save result.

```bash
read -r project_id original_start original_end <<< "$(uv run --locked python -c '
import json, sys
reminder = json.load(sys.stdin)["saved"][2]["reminder"]
print(reminder["id"], reminder["start"], reminder["end"])
' < "$tutorial_dir/added.json")"

/usr/bin/osascript -l JavaScript scripts/reminders.js --list-id "$list_id" move \
  "$project_id" "$original_start" "$original_end" "$day" 15:30 16:30 \
  --reason "Other task" --details "An urgent call took the original slot." > "$tutorial_dir/moved.json"
cat "$tutorial_dir/moved.json"
/usr/bin/osascript -l JavaScript scripts/reminders.js --list-id "$list_id" list "$day" > "$tutorial_dir/reminders.json"
uv run --locked time-tracker refresh --change "$tutorial_dir/moved.json" --reminders "$tutorial_dir/reminders.json"
```

The move receipt shows the same Reminder ID at the new time. The refresh records the reason under the original slot.

## Mark the proposal complete and log work

```bash
/usr/bin/osascript -l JavaScript scripts/reminders.js --list-id "$list_id" complete "$project_id" > "$tutorial_dir/completed.json"
/usr/bin/osascript -l JavaScript scripts/reminders.js --list-id "$list_id" list "$day" > "$tutorial_dir/reminders.json"
uv run --locked time-tracker log "$day" 40 ML
uv run --locked time-tracker log "$day" 25 MATH
uv run --locked time-tracker log "$day" 50 "Project 1"
uv run --locked time-tracker refresh --change "$tutorial_dir/completed.json" --reminders "$tutorial_dir/reminders.json"
```

The report marks the proposal complete. The three work sessions total 115 minutes. Each `log` call adds a session, so run each call once for this example. If you skip all three, recorded time stays at zero.

## Save and check the daily report

```bash
uv run --locked time-tracker report "$day" --reminders "$tutorial_dir/reminders.json" --save
cat "$PRODUCTIVITY_REPORTS_DIR/$day.md"
```

Check that the report shows 135 planned minutes and, if you logged all three sessions, 115 recorded minutes. The proposal appears in its new slot, from 15:30 to 16:30. Under **Schedule disruptions**, the urgent call appears against the original slot. Under **Daily recap**, your sentence is still there alongside the updated **Planned activities**.

## Record an achievement and check the period reports

```bash
uv run --locked time-tracker achievement "$day" "Finished the baseline model" --topic RL
/usr/bin/osascript -l JavaScript scripts/reminders.js --list-id "$list_id" list > "$tutorial_dir/all-reminders.json"
uv run --locked time-tracker weekly "$day" --as-of "${day}T18:00" --reminders "$tutorial_dir/all-reminders.json" --save
uv run --locked time-tracker monthly "${day%-*}" --as-of "${day}T18:00" --reminders "$tutorial_dir/all-reminders.json" --save
```

The approved plan associated RL with ML, so the achievement appears under ML and RL. Both reports compare the original 135 minutes with the logged 115 minutes and show the proposal disruption at 14:00. The monthly report assigns those figures to the week containing the practice day.

When you finish, you can delete the tutorial list in Reminders. Close the practice terminal to clear the two environment overrides. For the same workflows in Codex, see the [README use cases](README.md#use-cases).
