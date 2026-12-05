import json

from application.order import read_ordered_strokes
from application.receipts import find_receipt
from application.store import teaching_transaction
from application.wet import read_wet_coat
from design.release import read_release
from review.book import read_session_book, seal_book
from review.coverage import calculate_coverage
from session.closing import close_session
from session.roster import require_session
from workshop_data import Problem, identifier, label


PRESS_SCHEMA = '''
CREATE TABLE IF NOT EXISTS press_checks (
    session TEXT NOT NULL,
    operation TEXT NOT NULL,
    cell INTEGER NOT NULL CHECK (cell > 0),
    coat TEXT NOT NULL,
    issue INTEGER NOT NULL,
    release INTEGER NOT NULL,
    duration_lo INTEGER,
    duration_hi INTEGER,
    exact INTEGER NOT NULL CHECK (exact IN (0, 1)),
    basis TEXT NOT NULL,
    PRIMARY KEY (session, operation)
);
'''


def read_press_checks(db, session):
    rows = db.execute('''SELECT session, operation, cell, coat, issue, release,
                                duration_lo, duration_hi, exact, basis
                         FROM press_checks WHERE session = ? ORDER BY operation''', (session,))
    checks = []
    for row in rows:
        record = dict(row)
        record['duration'] = {'lo': record.pop('duration_lo'), 'hi': record.pop('duration_hi'),
                              'exact': bool(record.pop('exact'))}
        record['basis'] = json.loads(record['basis']) if record['basis'] else None
        checks.append(record)
    return checks


def record_press_check(db, press):
    db.execute('''INSERT INTO press_checks (session, operation, cell, coat, issue, release,
                    duration_lo, duration_hi, exact, basis)
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                  ON CONFLICT(session, operation) DO NOTHING''',
               (press['session'], press['operation'], press['cell'], press['coat'], press['issue'],
                press['release'], press['duration']['lo'], press['duration']['hi'],
                int(press['duration']['exact']),
                json.dumps(press['basis'], ensure_ascii=False, sort_keys=True) if press['basis'] else '{}'))


def store_press_check(path, press):
    """Record a matched press receipt pushed or pulled from the bench."""
    try:
        session = identifier(press.get('session'), 'session')
        operation = identifier(press.get('operation'), 'operation')
        coat = identifier(press.get('coat'), 'coat')
        cell = press.get('cell')
        duration = press.get('duration') or {}
        if type(cell) is not int or cell <= 0:
            raise Problem(422, 'invalid_wet_cell', '实压原执缺少有效格号')
        if type(duration.get('lo')) is not int and type(duration.get('hi')) is not int:
            raise Problem(422, 'invalid_duration', '实压原执缺少相容历时')
    except Problem:
        raise
    with teaching_transaction(path) as db:
        coat_receipt = find_receipt(db, session, coat)
        if coat_receipt is None or coat_receipt['cell'] != cell:
            return {'recorded': False, 'reason': 'coat_missing'}
        normalized = {'session': session, 'operation': operation, 'cell': cell, 'coat': coat,
                      'issue': press.get('issue'), 'release': press.get('release'),
                      'duration': {'lo': duration.get('lo'), 'hi': duration.get('hi'),
                                   'exact': bool(duration.get('exact'))},
                      'basis': press.get('basis')}
        record_press_check(db, normalized)
        return {'recorded': True, **normalized}


def verified_presses(db, station, sheet):
    session = station['session']
    wet_cell = station.get('wet_cell')
    accepted = []
    for press in read_press_checks(db, session):
        if wet_cell is None or press['cell'] != wet_cell:
            continue
        coat = find_receipt(db, session, press['coat'])
        if coat is None or read_wet_coat(db, session, press['coat']) is None:
            continue
        if (coat['cell'] != press['cell'] or coat['brush'] != station['brush']
                or press['issue'] != station['issue'] or press['release'] != station['release']):
            continue
        if type(press['cell']) is not int or press['cell'] not in sheet['targets']:
            continue
        accepted.append(press)
    return accepted


def assess(db, station):
    sheet = read_release(db, station['release'])
    session = station['session']
    wet_cell = station.get('wet_cell')
    verified = verified_presses(db, station, sheet) if wet_cell is not None else []
    coverage = calculate_coverage(sheet['targets'], read_ordered_strokes(db, session),
                                  session=session, brush=station['brush'], wet_cell=wet_cell,
                                  verified_cells={press['cell'] for press in verified})
    wet = None
    if wet_cell is not None:
        wet = {'wet_cell': wet_cell, 'verified': [press['operation'] for press in verified],
               'presses': verified}
    return sheet, coverage, wet


def sync_presses(path, session, bench_url):
    """Best-effort pull of this session's press receipts from the bench."""
    if not bench_url:
        return
    from workshop_http import peer_read
    try:
        value = peer_read(bench_url, '/wet-press-list', session=session)
    except Problem:
        return
    for press in (value.get('presses') if isinstance(value, dict) else None) or []:
        try:
            store_press_check(path, press)
        except Problem:
            continue


def review_status(path, session, bench_url=None):
    session = identifier(session, 'session')
    sync_presses(path, session, bench_url)
    with teaching_transaction(path, write=False) as db:
        station = require_session(db, session)
        if station['state'] == 'pending':
            raise Problem(409, 'session_not_started', '场次开场后才能核对讲评')
        if station['state'] == 'closed':
            return {'state': 'closed', **read_session_book(db, session)}
        sheet, coverage, wet = assess(db, station)
        result = {'session': session, 'state': 'open', 'release': sheet, **coverage}
        if wet is not None:
            result['wet'] = wet
        return result


def finish_session(path, session, notes, bench_url=None):
    session = identifier(session, 'session')
    notes = label(notes, 'notes', 1000, allow_empty=True)
    sync_presses(path, session, bench_url)
    with teaching_transaction(path) as db:
        station = require_session(db, session)
        if station['state'] != 'open':
            raise Problem(409, 'session_not_open', '只有开放场次可以签册')
        sheet, coverage, wet = assess(db, station)
        if coverage['missing']:
            raise Problem(409, 'coverage_incomplete', '目标格尚未涂齐，本场保持开放',
                          coverage=coverage['coverage'], covered=coverage['covered'], missing=coverage['missing'])
        close_session(db, session)
        return seal_book(db, station, sheet, coverage, notes, wet)
