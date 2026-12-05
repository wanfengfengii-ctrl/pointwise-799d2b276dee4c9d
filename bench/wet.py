import json

from bench.store import bench_transaction
from workshop_data import Problem, identifier, one
from wetprint import SlipError, evaluate, parse_slip, slip_identity
import wetprint_clock


WET_PRESS_SCHEMA = '''
CREATE TABLE IF NOT EXISTS wet_presses (
    id INTEGER PRIMARY KEY,
    session TEXT NOT NULL,
    operation TEXT NOT NULL,
    cell INTEGER NOT NULL CHECK (cell > 0),
    brush TEXT NOT NULL,
    issue INTEGER NOT NULL,
    coat TEXT NOT NULL,
    release INTEGER NOT NULL,
    duration_lo INTEGER,
    duration_hi INTEGER,
    exact INTEGER NOT NULL CHECK (exact IN (0, 1)),
    basis TEXT NOT NULL,
    slip TEXT NOT NULL,
    UNIQUE (session, operation)
);
'''


def _record(row):
    if row is None:
        return None
    duration = {'lo': row['duration_lo'], 'hi': row['duration_hi'], 'exact': bool(row['exact'])}
    basis = json.loads(row['basis']) if row['basis'] else None
    return {'session': row['session'], 'operation': row['operation'], 'cell': row['cell'],
            'brush': row['brush'], 'issue': row['issue'], 'coat': row['coat'], 'release': row['release'],
            'duration': duration, 'basis': basis}


def find_press(db, session, operation):
    return _record(one(db, '''SELECT session, operation, cell, brush, issue, coat, release,
                                     duration_lo, duration_hi, exact, basis
                              FROM wet_presses WHERE session = ? AND operation = ?''', (session, operation)))


def list_presses(db, session):
    rows = db.execute('''SELECT session, operation, cell, brush, issue, coat, release,
                                duration_lo, duration_hi, exact, basis
                         FROM wet_presses WHERE session = ? ORDER BY id''', (session,))
    return [_record(row) for row in rows]


def assess_slip(text, devices):
    try:
        body = parse_slip(text)
    except SlipError as error:
        raise Problem(422, 'invalid_slip', str(error)) from error
    return body, evaluate(body, devices)


def inspect(path, slip):
    with bench_transaction(path, write=False) as db:
        body, result = assess_slip(slip, wetprint_clock.read_devices('bench'))
        existing = [press for press in list_presses(db, body['session'])
                    if press['coat'] == body['operation'] and press['cell'] == body['cell']]
        payload = {'state': result['state'], 'duration': result['duration'], 'basis': result['basis'], 'slip': slip}
        if result.get('reason'):
            payload['reason'] = result['reason']
        if existing:
            payload['state'] = 'pressed'
            payload['press'] = existing[0]
        payload['identity'] = slip_identity(body)
        return payload


def press(path, slip, operation, teaching_url=None):
    operation = identifier(operation, 'operation')
    with bench_transaction(path) as db:
        body, result = assess_slip(slip, wetprint_clock.read_devices('bench'))
        original = find_press(db, body['session'], operation)
        if original is not None:
            if not _same_press(original, body):
                raise Problem(409, 'operation_conflict', '该实压操作号已经用于另一份随片依据')
        else:
            if result['state'] != 'eligible':
                raise Problem(409, 'wet_not_eligible', '现场证据不足以办理首次实压',
                              state=result['state'], reason=result.get('reason'),
                              duration=result['duration'], basis=result['basis'])
            duration = result['duration']
            db.execute('''INSERT INTO wet_presses
                        (session, operation, cell, brush, issue, coat, release,
                         duration_lo, duration_hi, exact, basis, slip)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                       (body['session'], operation, body['cell'], body['brush'], body['issue'],
                        body['operation'], body['release'], duration['lo'], duration['hi'],
                        int(bool(duration.get('exact'))),
                        json.dumps(result['basis'], ensure_ascii=False, sort_keys=True),
                        slip))
            original = find_press(db, body['session'], operation)
    _notify(teaching_url, original)
    return original


def _notify(teaching_url, press):
    if not teaching_url:
        return
    from workshop_http import local_origin, open_local
    from urllib.request import Request
    payload = dict(press, brush=press['brush'])
    try:
        endpoint = local_origin(teaching_url) + '/api/press-check'
        open_local(Request(endpoint, data=json.dumps(payload).encode('utf-8'),
                           headers={'Content-Type': 'application/json'}), timeout=5)
    except Exception:
        pass


def fetch_presses(teaching_url, session):
    from workshop_http import peer_read
    try:
        value = peer_read(teaching_url, '/wet-press-list', session=session)
    except Problem:
        return []
    return value.get('presses', []) if isinstance(value, dict) else []


def _same_press(press, body):
    wanted = {'session': body['session'], 'cell': body['cell'], 'brush': body['brush'],
              'issue': body['issue'], 'coat': body['operation'], 'release': body['release']}
    return all(press[field] == value for field, value in wanted.items())


def read_press(path, session, operation):
    session = identifier(session, 'session')
    operation = identifier(operation, 'operation')
    with bench_transaction(path, write=False) as db:
        press = find_press(db, session, operation)
    if press is None:
        raise Problem(404, 'press_missing', '该场次没有此实压操作号的原执')
    return press


def read_presses(path, session):
    session = identifier(session, 'session')
    with bench_transaction(path, write=False) as db:
        return {'session': session, 'presses': list_presses(db, session)}
