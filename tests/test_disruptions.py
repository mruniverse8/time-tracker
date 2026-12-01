import asyncio
import json
import sys

from productivity.disruptions import list_disruptions, record_disruption


def provider(tmp_path, monkeypatch, **changes):
    state = tmp_path / 'event.json'
    calls = tmp_path / 'calls.jsonl'
    event = {
        'id': 'moved', 'title': 'Reading', 'calendar': 'Productivity',
        'calendar_source': 'iCloud', 'start': '2026-12-03 09:00',
        'end': '2026-12-03 10:00', 'all_day': False, 'recurring': True,
        'occurrence_start': '2026-12-03 09:00', 'writable': True, 'notes': 'Keep my notes',
    } | changes
    state.write_text(json.dumps(event))
    script = tmp_path / 'calendar-fixture'
    script.write_text(f'''#!{sys.executable}
import json, pathlib, sqlite3, sys
state = pathlib.Path({str(state)!r})
calls = pathlib.Path({str(calls)!r})
for line in sys.stdin:
    request = json.loads(line)
    if 'id' not in request:
        continue
    if request['method'] == 'initialize':
        result = {{'protocolVersion': '2025-06-18', 'capabilities': {{'tools': {{}}}}, 'serverInfo': {{'name': 'fixture', 'version': '1'}}}}
    elif request['method'] == 'tools/list':
        result = {{'tools': [{{'name': name, 'inputSchema': {{'type': 'object'}}}} for name in ('get_event', 'update_event')]}}
    elif request['method'] == 'tools/call':
        params = request['params']
        with calls.open('a') as log:
            log.write(json.dumps(params) + '\\n')
        if state.with_suffix('.unavailable').exists():
            print(json.dumps({{'jsonrpc': '2.0', 'id': request['id'], 'result': {{'isError': True, 'content': [{{'type': 'text', 'text': 'Calendar unavailable'}}]}}}}), flush=True)
            continue
        event = json.loads(state.read_text())
        if params['name'] == 'update_event':
            with sqlite3.connect({str(tmp_path / 'productivity.sqlite3')!r}) as db:
                assert db.execute("SELECT COUNT(*) FROM disruptions WHERE status = 'pending'").fetchone()[0] >= 1
            event['title'] = params['arguments'].get('summary', event['title'])
            event['notes'] = params['arguments'].get('notes', event['notes'])
            if state.with_suffix('.detach').exists():
                event['recurring'] = False
                event['detached'] = True
                event.pop('occurrence_start', None)
            state.write_text(json.dumps(event))
            if state.with_suffix('.fail').exists():
                print(json.dumps({{'jsonrpc': '2.0', 'id': request['id'], 'result': {{'isError': True, 'content': [{{'type': 'text', 'text': 'lost response'}}]}}}}), flush=True)
                continue
        result = {{'structuredContent': {{'event': event}}, 'content': [{{'type': 'text', 'text': 'fixture'}}]}}
    else:
        result = {{}}
    print(json.dumps({{'jsonrpc': '2.0', 'id': request['id'], 'result': result}}), flush=True)
''')
    script.chmod(0o700)
    monkeypatch.setenv('PRODUCTIVITY_APPLE_CALENDAR_MCP', str(script))
    monkeypatch.setenv('PRODUCTIVITY_CALENDAR', 'Productivity (iCloud)')
    monkeypatch.setenv('PRODUCTIVITY_DB_PATH', str(tmp_path / 'productivity.sqlite3'))
    monkeypatch.setenv('TZ', 'America/La_Paz')
    return state, calls


def record(**changes):
    return asyncio.run(record_disruption(**({
        'moved_event_id': 'moved', 'original_label': 'Read chapter 1',
        'original_start': '2026-12-01T09:00:00-04:00',
        'original_end': '2026-12-01T10:00:00-04:00',
        'reason': 'Emergency', 'details': 'Urgent family call',
        'occurrence_start': '2026-12-03 09:00',
    } | changes)))


def test_disruption_annotates_only_the_moved_occurrence_and_persists_original_date(tmp_path, monkeypatch):
    state, calls = provider(tmp_path, monkeypatch)
    result = record()
    assert result['status'] == 'annotated', result
    event = json.loads(state.read_text())
    assert event['title'] == '⚠️ Reading'
    assert event['notes'].startswith('Keep my notes\n\n')
    assert 'Read chapter 1' in event['notes']
    assert '2026-12-01T09:00:00-04:00' in event['notes']
    assert 'Emergency' in event['notes'] and 'Urgent family call' in event['notes']
    assert event['start'] == '2026-12-03 09:00'
    updates = [json.loads(line)['arguments'] for line in calls.read_text().splitlines() if json.loads(line)['name'] == 'update_event']
    assert len(updates) == 1
    assert set(updates[0]) == {'id', 'occurrence_start', 'span', 'summary', 'notes'}
    assert updates[0]['span'] == 'this'
    persisted = list_disruptions('2026-12-01')['disruptions']
    assert len(persisted) == 1 and persisted[0]['id'] == result['id']
    assert persisted[0]['original_label'] == 'Read chapter 1'
    assert list_disruptions('2026-12-03')['disruptions'] == []


def test_retry_after_calendar_applied_update_but_response_was_lost(tmp_path, monkeypatch):
    state, calls = provider(tmp_path, monkeypatch)
    state.with_suffix('.fail').touch()
    first = record()
    assert first['status'] == 'pending'
    assert list_disruptions('2026-12-01')['disruptions'][0]['status'] == 'pending'
    state.with_suffix('.fail').unlink()
    second = record()
    assert second['status'] == 'annotated', second
    assert second['id'] == first['id']
    assert record()['id'] == first['id']
    event = json.loads(state.read_text())
    assert event['notes'].count('[productivity-disruption:') == 1
    assert event['title'] == '⚠️ Reading'
    assert sum(json.loads(line)['name'] == 'update_event' for line in calls.read_text().splitlines()) == 1
    assert len(list_disruptions('2026-12-01')['disruptions']) == 1


def test_wrong_occurrence_calendar_or_read_only_never_writes(tmp_path, monkeypatch):
    for changes in (
        {'id': 'wrong'}, {'calendar': 'Personal'}, {'calendar_source': 'Other account'},
        {'writable': False}, {'occurrence_start': '2026-12-04 09:00'},
        {'start': '2026-12-04 09:00'}, {'notes': 123},
    ):
        state, calls = provider(tmp_path, monkeypatch, **changes)
        before = state.read_text()
        result = record()
        assert result['status'] == 'unavailable', result
        assert state.read_text() == before
        assert all(json.loads(line)['name'] == 'get_event' for line in calls.read_text().splitlines())
    assert list_disruptions('2026-12-01')['disruptions'] == []


def test_missing_occurrence_and_invalid_origin_never_write(tmp_path, monkeypatch):
    state, calls = provider(tmp_path, monkeypatch)
    for changes in (
        {'occurrence_start': ''}, {'original_start': '09:00'},
        {'original_start': ''}, {'original_end': '2026-11-30T10:00:00-04:00'},
        {'reason': ' '}, {'original_label': ''},
    ):
        result = record(**changes)
        assert result['status'] == 'unavailable', result
    assert all(json.loads(line)['name'] == 'get_event' for line in calls.read_text().splitlines())
    assert list_disruptions('2026-12-01')['disruptions'] == []


def test_conflicting_retry_preserves_existing_disruption(tmp_path, monkeypatch):
    state, calls = provider(tmp_path, monkeypatch)
    assert record()['status'] == 'annotated'
    before = state.read_text()
    result = record(reason='Other task')
    assert result['status'] == 'unavailable'
    assert 'different details' in result['reason']
    assert state.read_text() == before
    assert list_disruptions('2026-12-01')['disruptions'][0]['reason'] == 'Emergency'


def test_tools_expose_persisted_review_over_new_server_process(tmp_path, monkeypatch):
    import os
    from mcp import Client, StdioServerParameters

    provider(tmp_path, monkeypatch, recurring=False, occurrence_start=None)

    async def exercise():
        async with Client(StdioServerParameters(command=sys.executable, args=['-m', 'productivity'], env=dict(os.environ))) as client:
            tools = await client.list_tools()
            assert {'record_disruption', 'list_disruptions'} <= {tool.name for tool in tools.tools}
            result = await client.call_tool('record_disruption', {
                'moved_event_id': 'moved', 'original_label': 'Reading',
                'original_start': '2026-12-01T09:00', 'original_end': '2026-12-01T10:00',
                'reason': 'Other',
            })
            assert not result.is_error
            assert result.structured_content['status'] == 'annotated', result.structured_content
        async with Client(StdioServerParameters(command=sys.executable, args=['-m', 'productivity'], env=dict(os.environ))) as client:
            result = await client.call_tool('list_disruptions', {'date': '2026-12-01'})
            assert not result.is_error
            saved = result.structured_content['disruptions']
            assert len(saved) == 1
            assert saved[0]['original_start'] == '2026-12-01T09:00:00-04:00'
            assert saved[0]['status'] == 'annotated'

            original = await client.call_tool('generate_daily_report', {'date': '2026-12-01'})
            moved = await client.call_tool('generate_daily_report', {'date': '2026-12-03'})
            assert not original.is_error and not moved.is_error
            original_markdown = original.structured_content['markdown']
            assert '## Schedule disruptions' in original_markdown
            assert 'Reading' in original_markdown and '09:00' in original_markdown
            assert 'Other' in original_markdown
            assert '## Schedule disruptions' not in moved.structured_content['markdown']

    asyncio.run(exercise())


def test_detached_occurrence_can_be_verified_and_retried(tmp_path, monkeypatch):
    state, calls = provider(tmp_path, monkeypatch)
    state.with_suffix('.detach').touch()
    result = record()
    assert result['status'] == 'annotated', result
    assert record()['id'] == result['id']
    assert record()['status'] == 'annotated'
    assert sum(json.loads(line)['name'] == 'update_event' for line in calls.read_text().splitlines()) == 1


def test_retry_when_provider_is_unavailable_reports_durable_pending_record(tmp_path, monkeypatch):
    state, calls = provider(tmp_path, monkeypatch)
    state.with_suffix('.fail').touch()
    first = record()
    monkeypatch.setenv('PRODUCTIVITY_APPLE_CALENDAR_MCP', str(tmp_path / 'missing'))
    retry = record()
    assert retry['status'] == 'pending'
    assert retry['id'] == first['id']
    assert len(list_disruptions('2026-12-01')['disruptions']) == 1


def test_concurrent_disruptions_preserve_both_reports(tmp_path, monkeypatch):
    state, calls = provider(tmp_path, monkeypatch)

    async def exercise():
        return await asyncio.gather(*[
            record_disruption(
                'moved', 'Reading', f'2026-12-0{day}T09:00-04:00',
                f'2026-12-0{day}T10:00-04:00', 'Other',
                occurrence_start='2026-12-03 09:00',
            ) for day in (1, 2)
        ])

    results = asyncio.run(exercise())
    assert all(result['status'] == 'annotated' for result in results), results
    event = json.loads(state.read_text())
    assert event['notes'].count('[productivity-disruption:') == 2
    assert event['title'] == '⚠️ Reading'


def test_first_lookup_outage_preserves_original_and_recovers_with_same_id(tmp_path, monkeypatch):
    state, calls = provider(tmp_path, monkeypatch)
    before = state.read_text()
    state.with_suffix('.unavailable').touch()
    first = record()
    assert first['status'] == 'pending', first
    saved = list_disruptions('2026-12-01')['disruptions']
    assert len(saved) == 1
    assert saved[0]['id'] == first['id']
    assert saved[0]['status'] == 'pending'
    assert saved[0]['original_label'] == 'Read chapter 1'
    assert saved[0]['original_start'] == '2026-12-01T09:00:00-04:00'
    assert saved[0]['original_end'] == '2026-12-01T10:00:00-04:00'
    assert saved[0]['reason'] == 'Emergency'
    assert saved[0]['details'] == 'Urgent family call'
    assert list_disruptions('2026-12-03')['disruptions'] == []
    assert state.read_text() == before
    assert all(json.loads(line)['name'] == 'get_event' for line in calls.read_text().splitlines())
    state.with_suffix('.unavailable').unlink()
    recovered = record()
    assert recovered['status'] == 'annotated', recovered
    assert recovered['id'] == first['id']
    assert len(list_disruptions('2026-12-01')['disruptions']) == 1
    assert list_disruptions('2026-12-01')['disruptions'][0]['status'] == 'annotated'
    assert sum(json.loads(line)['name'] == 'update_event' for line in calls.read_text().splitlines()) == 1
    state.with_suffix('.unavailable').touch()
    retry = record()
    assert retry['status'] == 'annotated', retry
    assert retry['id'] == first['id']
    assert list_disruptions('2026-12-01')['disruptions'][0]['status'] == 'annotated'
