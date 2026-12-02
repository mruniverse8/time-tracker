import argparse
import json
import os
import sqlite3
import sys
import tempfile
from dataclasses import asdict
from datetime import date
from pathlib import Path

from productivity.achievements import list_achievements, record_achievement
from productivity.areas import area_catalog
from productivity.daily_report import render_daily_report
from productivity.disruptions import (
    correct_original_block, list_disruptions, list_period_disruptions, mark_annotated,
    record_disruption, record_schedule_change,
)
from productivity.migration import backup
from productivity.period_reports import Period, render_period, report_time
from productivity.planned_blocks import planned_blocks, timestamp
from productivity.planning import approve_day_plan, preview_day_plan
from productivity.recap import update_planned_section
from productivity.storage import OriginalBlock, configured_store


def parse_date(value: str) -> date:
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Use a valid YYYY-MM-DD date")
    return parsed


def parse_month(value: str) -> date:
    return parse_date(f"{value}-01")


def read_json(path: str) -> dict:
    data = json.load(sys.stdin) if path == "-" else json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def atomic_report(path: Path, markdown: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        temporary = Path(staging) / path.name
        temporary.write_text(markdown, encoding="utf-8")
        os.replace(temporary, path)


def verified_original_blocks(change: dict) -> list[OriginalBlock]:
    reminders = [result["reminder"] for result in change.get("saved", [])]
    if change["status"] == "saved" and "reminder" in change:
        reminders.append(change["reminder"])
    blocks = []
    for reminder in reminders:
        if not isinstance(reminder, dict):
            raise ValueError("Expected a verified Reminder in the save receipt")
        plan = reminder.get("original_plan")
        if plan is None:
            continue
        reminder_id, area, title = reminder["id"], plan["area"], plan["title"]
        if not all(isinstance(value, str) and value.strip() for value in (reminder_id, area, title)):
            raise ValueError("Expected a Reminder ID, area, and title in the original plan")
        start, end = timestamp(plan["start"]), timestamp(plan["end"])
        if end <= start:
            raise ValueError("Expected an increasing original time range")
        blocks.append(OriginalBlock(reminder_id, area, title, start.isoformat(), end.isoformat()))
    return blocks


def process_report(store, day: date, snapshot: dict | None, *, update: bool = False, save: bool = False,
                   refresh: bool = False) -> dict:
    blocks = planned_blocks(day, snapshot) if snapshot is not None else None
    issues = [] if snapshot is None else [
        f"{item['name']}: {item['issue']}"
        for item in snapshot["reminders"] if item.get("issue") and item["date"] == day.isoformat()
    ]
    warnings = []
    if update and (blocks is None or issues):
        warnings.append("Planned activities recap needs a fresh snapshot with unambiguous Reminder ranges")
    if update and not warnings:
        try:
            recap = store.update_recap(day, lambda current: update_planned_section(current, blocks))
        except ValueError as error:
            warnings.append(str(error))
            recap = store.get_daily_recap(day)
    else:
        recap = store.get_daily_recap(day)
    markdown = render_daily_report(
        day, store.list_work_sessions(day), blocks, list_disruptions(store, day), recap, issues
    )
    path = Path(os.environ.get("PRODUCTIVITY_REPORTS_DIR", "reports")) / f"{day.isoformat()}.md"
    output = {"date": day.isoformat(), "markdown": markdown}
    if warnings:
        output["warnings"] = warnings
    if save or (refresh and path.is_file()):
        atomic_report(path, markdown)
        output["saved_to"] = str(path)
    return output


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="time-tracker")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Create an explicitly requested empty database")
    migrate = commands.add_parser("backup", help="Verify and copy an existing tracker database")
    migrate.add_argument("source", type=Path)
    migrate.add_argument("--pause-writes", action="store_true", help="Reserve the source write lock while copying")
    log = commands.add_parser("log")
    log.add_argument("date", type=parse_date)
    log.add_argument("minutes", type=int)
    log.add_argument("area")
    preview = commands.add_parser("plan-preview", help="Preview a day plan and suggest areas without saving it")
    preview.add_argument("date", type=parse_date)
    preview.add_argument("draft", help="Day plan JSON file, or - for stdin")
    approve = commands.add_parser("plan-approve", help="Accept a reviewed day plan and its named areas")
    approve.add_argument("preview", help="Reviewed preview JSON file, or - for stdin")
    achievement = commands.add_parser("achievement", help="Record a dated accomplishment")
    achievement.add_argument("date", type=parse_date)
    achievement.add_argument("description")
    achievement.add_argument("--area", action="append", default=[])
    achievement.add_argument("--topic")
    achievement.add_argument("--topic-only", action="store_true", help="Use the topic by itself")
    commands.add_parser("sessions").add_argument("date", type=parse_date)
    recap = commands.add_parser("recap")
    recap.add_argument("date", type=parse_date)
    recap.add_argument("--save")
    report = commands.add_parser("report")
    report.add_argument("date", type=parse_date)
    report.add_argument("--reminders", help="JSON snapshot file from reminders.js list, or - for stdin")
    report.add_argument("--save", action="store_true")
    for command, unit, parse_period in (("weekly", "week", parse_date), ("monthly", "month", parse_month)):
        period = commands.add_parser(command, help=f"Compare original planned and recorded time for a La Paz {unit}")
        period.add_argument("date", type=parse_period, metavar="YYYY-MM" if unit == "month" else "YYYY-MM-DD")
        period.add_argument("--as-of", help="ISO report date-time, interpreted in La Paz if no offset is given")
        period.add_argument("--reminders", help="JSON snapshot file from reminders.js list, or - for stdin")
        period.add_argument("--save", action="store_true")
    refresh = commands.add_parser("refresh")
    refresh.add_argument("dates", nargs="*", type=parse_date)
    refresh.add_argument("--change", help="JSON receipt from a verified Reminder write")
    refresh.add_argument("--reminders", help="JSON snapshot file from reminders.js list, or - for stdin")
    disrupt = commands.add_parser("interrupt")
    disrupt.add_argument("label")
    disrupt.add_argument("original_start")
    disrupt.add_argument("original_end")
    disrupt.add_argument("reason")
    disrupt.add_argument("--details", default="")
    disrupt.add_argument("--reminder-id")
    correct = commands.add_parser("correct-original", help="Correct the original time range of a verified block")
    correct.add_argument("reminder_id")
    correct.add_argument("start", metavar="ORIGINAL_START")
    correct.add_argument("end", metavar="ORIGINAL_END")
    commands.add_parser("interruptions").add_argument("date", type=parse_date)
    commands.add_parser("pending").add_argument("reminder_id", nargs="?")
    commands.add_parser("annotation-verified").add_argument("proof", help="JSON from calendar.js annotate")
    return root


def execute(args) -> dict:
    store = configured_store()
    command = args.command
    if command == "init":
        store.initialize()
        return {"database": str(store.path.resolve())}
    if command == "backup":
        return backup(args.source.expanduser(), store.path, pause_writes=args.pause_writes)
    if command == "log":
        area = args.area.strip()
        if not area or args.minutes <= 0:
            raise ValueError("Enter an area and a positive whole number of minutes")
        area = area_catalog(store).named(area) or area
        return asdict(store.log_work_session(area, args.date, args.minutes))
    if command == "plan-preview":
        return preview_day_plan(store, args.date, read_json(args.draft))
    if command == "plan-approve":
        return approve_day_plan(store, read_json(args.preview))
    if command == "achievement":
        return record_achievement(store, args.date, args.description, areas=args.area,
                                  topic=args.topic, topic_only=args.topic_only)
    if command == "sessions":
        return {"sessions": [asdict(session) for session in store.list_work_sessions(args.date)]}
    if command == "recap":
        if args.save is not None and not args.save.strip():
            raise ValueError("Enter nonempty recap text")
        text = (store.get_daily_recap(args.date) if args.save is None
                else store.save_daily_recap(args.date, args.save))
        return {"date": args.date, "text": text}
    if command == "interrupt":
        return record_disruption(store, args.label, args.original_start, args.original_end,
                                 args.reason, args.details, args.reminder_id)
    if command == "correct-original":
        return asdict(correct_original_block(store, args.reminder_id, args.start, args.end))
    if command == "interruptions":
        return {"date": args.date, "interruptions": list_disruptions(store, day=args.date)}
    if command == "pending":
        return {"interruptions": list_disruptions(store, reminder_id=args.reminder_id)}
    if command == "annotation-verified":
        return mark_annotated(store, read_json(args.proof))
    if command == "report":
        snapshot = read_json(args.reminders) if args.reminders is not None else None
        return process_report(store, args.date, snapshot, save=args.save)
    if command in {"weekly", "monthly"}:
        monthly = command == "monthly"
        period = Period.month(args.date) if monthly else Period.week(args.date)
        snapshot = read_json(args.reminders) if args.reminders is not None else None
        markdown = render_period(
            period, report_time(args.as_of), store.list_original_blocks(),
            store.list_work_sessions(period.first, period.last), snapshot, monthly=monthly,
            achievements=list_achievements(store, period.first, period.last),
            disruptions=list_period_disruptions(store, period.first, period.last),
            catalog=area_catalog(store),
        )
        result = {"from": period.first, "to": period.last, "markdown": markdown}
        if args.save:
            directory = Path(os.environ.get("PRODUCTIVITY_REPORTS_DIR", "reports"))
            filename = f"month-{period.first:%Y-%m}.md" if monthly else f"week-{period.first.isoformat()}.md"
            path = directory / filename
            atomic_report(path, markdown)
            result["saved_to"] = str(path)
        return result
    change = read_json(args.change) if args.change is not None else None
    dates = set(args.dates)
    changed_dates = set()
    verified_blocks = []
    if change is not None:
        if change.get("status") not in {"saved", "uncertain"} or not isinstance(change.get("affected_dates"), list):
            raise ValueError("Expected a receipt from a verified Reminder write")
        changed_dates.update(parse_date(day) for day in change["affected_dates"])
        verified_blocks = verified_original_blocks(change)
        if verified_blocks and not changed_dates:
            raise ValueError("A verified Reminder save must include affected dates")
    if not dates and not changed_dates:
        raise ValueError("Supply an affected date or a Reminder write receipt")
    original_blocks = store.record_original_blocks(verified_blocks)
    schedule_change = record_schedule_change(store, change) if change is not None else None
    snapshot = read_json(args.reminders) if args.reminders is not None else None
    errors = {}
    reports = []
    for day in sorted(dates | changed_dates):
        try:
            reports.append(process_report(store, day, snapshot, update=day in changed_dates, refresh=True))
        except (OSError, ValueError, sqlite3.Error) as error:
            errors[day.isoformat()] = str(error)
    output = {"reports": reports}
    if original_blocks:
        output["original_blocks"] = [asdict(block) for block in original_blocks]
    if schedule_change is not None:
        output["schedule_change"] = schedule_change
    if errors:
        output["errors"] = errors
    return output


def main() -> None:
    args = parser().parse_args()
    try:
        result = execute(args)
    except (OSError, ValueError, sqlite3.Error, KeyError, TypeError) as error:
        raise SystemExit(str(error)) from error
    print(json.dumps(result, default=str, ensure_ascii=False))
    if result.get("errors"):
        raise SystemExit(1)
