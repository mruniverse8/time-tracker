import asyncio
import hashlib
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import date as calendar_date, datetime, timezone
from typing import Any

from productivity.planned_blocks import call_calendar_tool, local_datetime, local_zone
from productivity.storage import configured_store


@contextmanager
def connection():
    path = configured_store().path
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute(
                'CREATE TABLE IF NOT EXISTS disruptions ('
                'id TEXT PRIMARY KEY, original_date TEXT NOT NULL, '
                'payload TEXT NOT NULL, status TEXT NOT NULL)'
            )
            yield db
    finally:
        db.close()


def original_time(value: str) -> datetime:
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?', value):
        raise ValueError('Original times must be explicit ISO date-times, with optional offset')
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        local_datetime(parsed.strftime('%Y-%m-%d %H:%M'), local_zone())
        parsed = parsed.replace(tzinfo=local_zone())
    return parsed


def checked_event(payload: dict[str, Any], event_id: str, occurrence: str, calendar: str) -> dict[str, Any]:
    event = payload.get('event')
    if not isinstance(event, dict) or event.get('id') != event_id:
        raise ValueError('Calendar returned a different or missing moved event')
    title = event.get('calendar')
    source = event.get('calendar_source')
    if title != calendar and f'{title} ({source})' != calendar:
        raise ValueError('Moved event is outside the configured calendar')
    if event.get('writable') is not True or event.get('all_day') is not False:
        raise ValueError('Moved block must be writable and timed')
    if type(event.get('recurring')) is not bool:
        raise ValueError('Calendar returned invalid recurrence information')
    if event['recurring'] and not occurrence:
        raise ValueError('occurrence_start is required for a recurring moved block')
    if occurrence:
        if event.get('start') != occurrence:
            raise ValueError('Calendar returned a different moved occurrence')
        if event.get('occurrence_start') != occurrence and not (
            event.get('detached') is True and event['recurring'] is False
        ):
            raise ValueError('Calendar returned a different moved occurrence')
    for field in ('title', 'start', 'end'):
        if not isinstance(event.get(field), str):
            raise ValueError(f'Calendar returned invalid {field}')
    if event.get('notes') is not None and not isinstance(event['notes'], str):
        raise ValueError('Calendar returned invalid notes')
    start = local_datetime(event['start'], local_zone())
    end = local_datetime(event['end'], local_zone())
    if end <= start:
        raise ValueError('Calendar returned invalid moved block times')
    return event


def list_disruptions(date: str) -> dict[str, Any]:
    if date != calendar_date.fromisoformat(date).isoformat():
        raise ValueError('date must use YYYY-MM-DD')
    with connection() as db:
        rows = db.execute('SELECT * FROM disruptions WHERE original_date = ? ORDER BY id', (date,)).fetchall()
    return {'date': date, 'disruptions': [
        {'id': row['id'], **json.loads(row['payload']), 'status': row['status']} for row in rows
    ]}


async def _record_disruption(
    moved_event_id: str,
    original_label: str,
    original_start: str,
    original_end: str,
    reason: str,
    details: str = '',
    occurrence_start: str = '',
) -> dict[str, Any]:
    identifier = None
    persisted = False
    persisted_status = 'pending'
    try:
        if not moved_event_id.strip() or not original_label.strip() or not reason.strip():
            raise ValueError('moved_event_id, original_label and reason are required')
        start, end = original_time(original_start), original_time(original_end)
        if end.astimezone(timezone.utc) <= start.astimezone(timezone.utc):
            raise ValueError('original_end must be after original_start')
        calendar = os.environ.get('PRODUCTIVITY_CALENDAR', '').strip()
        if not calendar:
            raise ValueError('Configure PRODUCTIVITY_CALENDAR')
        if occurrence_start:
            local_datetime(occurrence_start, local_zone())
        data = {
            'calendar': calendar, 'moved_event_id': moved_event_id,
            'occurrence_start': occurrence_start, 'original_label': original_label,
            'original_start': start.isoformat(), 'original_end': end.isoformat(),
            'reason': reason, 'details': details,
        }
        key = [calendar, moved_event_id, occurrence_start, start.isoformat()]
        identifier = hashlib.sha256(json.dumps(key).encode()).hexdigest()
        serialized = json.dumps(data, sort_keys=True)
        selector = {'id': moved_event_id}
        if occurrence_start:
            selector['occurrence_start'] = occurrence_start
        with connection() as db:
            existing = db.execute('SELECT payload, status FROM disruptions WHERE id = ?', (identifier,)).fetchone()
        if existing and existing['payload'] != serialized:
            raise ValueError('This disruption already exists with different details; reuse its original request')
        if existing:
            persisted = True
            persisted_status = existing['status']
        try:
            payload = await call_calendar_tool('get_event', selector)
        except Exception:
            if not persisted:
                with connection() as db:
                    db.execute(
                        'INSERT OR IGNORE INTO disruptions VALUES (?, ?, ?, ?)',
                        (identifier, start.date().isoformat(), serialized, 'pending'),
                    )
                persisted = True
            raise
        event = checked_event(payload, moved_event_id, occurrence_start, calendar)
        with connection() as db:
            db.execute(
                'INSERT OR IGNORE INTO disruptions VALUES (?, ?, ?, ?)',
                (identifier, start.date().isoformat(), serialized, 'pending'),
            )
            db.execute('UPDATE disruptions SET status = ? WHERE id = ?', ('pending', identifier))
        persisted = True
        persisted_status = 'pending'
        marker = f'[productivity-disruption:{identifier}]'
        annotation = (
            f'{marker}\nDisruption: {original_label}\n'
            f'Original time: {start.isoformat()} — {end.isoformat()}\nReason: {reason}'
            + (f'\nDetails: {details}' if details else '')
        )
        notes = event.get('notes') or ''
        if marker in notes:
            if notes.count(marker) != 1 or annotation not in notes:
                raise ValueError('Existing disruption annotation differs; review Calendar notes')
        else:
            notes += ('\n\n' if notes else '') + annotation
        title = event['title']
        while title.startswith('⚠️ '):
            title = title[len('⚠️ '):]
        title = '⚠️ ' + title
        if notes != (event.get('notes') or '') or title != event['title']:
            await call_calendar_tool('update_event', {**selector, 'span': 'this', 'summary': title, 'notes': notes})
        verified = checked_event(await call_calendar_tool('get_event', selector), moved_event_id, occurrence_start, calendar)
        if any(verified[field] != event[field] for field in ('start', 'end')):
            raise ValueError('Moved block times changed during annotation; review Calendar')
        if verified.get('notes') != notes or verified.get('title') != title:
            raise ValueError('Calendar annotation could not be verified')
        with connection() as db:
            db.execute('UPDATE disruptions SET status = ? WHERE id = ?', ('annotated', identifier))
        return {'id': identifier, **data, 'status': 'annotated'}
    except Exception as error:
        while isinstance(error, BaseExceptionGroup):
            error = error.exceptions[0]
        result = {'status': persisted_status if persisted else 'unavailable', 'reason': str(error) or type(error).__name__}
        if persisted:
            result['id'] = identifier
        return result


_annotation_lock = asyncio.Lock()


async def record_disruption(
    moved_event_id: str,
    original_label: str,
    original_start: str,
    original_end: str,
    reason: str,
    details: str = '',
    occurrence_start: str = '',
) -> dict[str, Any]:
    async with _annotation_lock:
        return await _record_disruption(
            moved_event_id, original_label, original_start, original_end,
            reason, details, occurrence_start,
        )
