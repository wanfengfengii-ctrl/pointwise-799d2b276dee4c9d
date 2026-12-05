from application.store import teaching_transaction
from design.release import read_release
from session.readiness import check_readiness, fetch_current_issue
from session.roster import ensure_session_columns, require_session
from workshop_data import Problem, identifier, positive_integer
from wetprint import clean_reading
from workshop_http import peer_read
import wetprint_clock


def validate_wet_cell(wet_cell, sheet):
    if wet_cell is None or (isinstance(wet_cell, str) and not wet_cell.strip()):
        return None
    if type(wet_cell) is not int or wet_cell not in sheet['targets']:
        raise Problem(422, 'invalid_wet_cell', '湿印格须属于本场冻结的目标格')
    return wet_cell


def capture_calibration(bench_url):
    """One connected calibration: teaching reading, peer bench reading, teaching reading."""
    observations = []
    step = 0

    def add(readings, side):
        nonlocal step
        for reading in sorted(readings, key=lambda item: item['device']):
            step += 1
            observations.append({'device': reading['device'], 'run': reading['run'],
                                 'second': reading['second'], 'side': side, 'step': step})

    add(list(wetprint_clock.read_devices('teaching').values()), 'teaching')
    try:
        peer = peer_read(bench_url, '/clock')
        devices = peer.get('devices') if isinstance(peer, dict) else None
        add([reading for reading in (clean_reading(value) for value in devices or []) if reading], 'bench')
    except Problem:
        pass
    add(list(wetprint_clock.read_devices('teaching').values()), 'teaching')
    return observations


def open_session(path, bench_url, session, release, issue, wet_cell=None):
    session = identifier(session, 'session')
    release = positive_integer(release, 'release')
    issue = positive_integer(issue, 'issue')
    with teaching_transaction(path, write=False) as db:
        ensure_session_columns(db)
        if require_session(db, session)['state'] != 'pending':
            raise Problem(409, 'already_started', '只有待备料场次可开放')
        sheet = read_release(db, release)
        if sheet is None:
            raise Problem(404, 'release_missing', '没有此冻结作业')
        selected = validate_wet_cell(wet_cell, sheet)
        binding = check_readiness(session, sheet, issue, fetch_current_issue(bench_url, issue))
        calibration = capture_calibration(bench_url) if selected is not None else []
    with teaching_transaction(path) as db:
        ensure_session_columns(db)
        if require_session(db, session)['state'] != 'pending':
            raise Problem(409, 'already_started', '只有待备料场次可开放')
        db.execute('''UPDATE sessions SET state = 'open', release_id = ?, issue_id = ?, fill_id = ?, brush = ?,
                      wet_cell = ? WHERE id = ?''',
                   (release, binding['issue'], binding['fill'], binding['brush'], selected, session))
        db.execute('DELETE FROM wet_stations WHERE session = ?', (session,))
        if selected is not None:
            db.execute('INSERT INTO wet_stations (session, cell, calibration) VALUES (?, ?, ?)',
                       (session, selected, calibrate_text(calibration)))
        return require_session(db, session)


def calibrate_text(observations):
    import json
    return json.dumps([{key: reading[key] for key in ('device', 'run', 'second', 'side', 'step')}
                       for reading in observations], ensure_ascii=False, sort_keys=True, separators=(',', ':'))
