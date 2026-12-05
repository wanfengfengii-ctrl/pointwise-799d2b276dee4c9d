import json

from application.order import next_stroke_sequence
from application.receipts import find_receipt, record_receipt, same_receipt_input
from application.store import teaching_transaction
from design.release import read_release
from session.roster import require_session
from workshop_data import Problem, identifier, one
from wetprint import make_slip
import wetprint_clock


WET_STATION_SCHEMA = '''
CREATE TABLE IF NOT EXISTS wet_stations (
    session TEXT PRIMARY KEY,
    cell INTEGER NOT NULL CHECK (cell > 0),
    calibration TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS wet_coats (
    session TEXT NOT NULL,
    operation TEXT NOT NULL,
    clock TEXT,
    PRIMARY KEY (session, operation),
    FOREIGN KEY (session, operation) REFERENCES receipts(session, operation)
);
'''


def read_wet_station(db, session):
    row = one(db, 'SELECT session, cell, calibration FROM wet_stations WHERE session = ?', (session,))
    if row is not None:
        row['calibration'] = json.loads(row['calibration'])
    return row


def read_wet_coat(db, session, operation):
    row = one(db, 'SELECT clock FROM wet_coats WHERE session = ? AND operation = ?', (session, operation))
    if row is not None and row['clock']:
        row['clock'] = json.loads(row['clock'])
    return row


def apply_wet_coat(path, session, cell, brush, operation):
    session = identifier(session, 'session')
    operation = identifier(operation, 'operation')
    with teaching_transaction(path) as db:
        original = find_receipt(db, session, operation)
        if original is not None:
            if not same_receipt_input(original, cell, brush):
                raise Problem(409, 'operation_conflict', '该操作号已经用于另一组格位或刷具')
            return _coat_payload(db, original)
        station = require_session(db, session)
        if station['state'] != 'open':
            raise Problem(409, 'session_not_open', '现场未开放首次试涂')
        wet = read_wet_station(db, session)
        if wet is None:
            raise Problem(409, 'not_wet_session', '本场没有选定湿印格')
        sheet = read_release(db, station['release'])
        if type(cell) is not int or cell != wet['cell']:
            raise Problem(422, 'not_wet_cell', '底涂须落在本场选定的湿印格')
        if brush != station['brush']:
            raise Problem(409, 'brush_mismatch', '须使用本场领用的刷具')
        sequence = next_stroke_sequence(db, session)
        receipt = record_receipt(db, session, operation, cell, brush, sequence)
        visible = [reading for reading in wetprint_clock.read_devices('teaching').values()
                   if (reading['device'], reading['run']) in {(c['device'], c['run']) for c in wet['calibration']}]
        clock = dict(sorted(visible[0].items())) if visible else None
        db.execute('INSERT INTO wet_coats (session, operation, clock) VALUES (?, ?, ?)',
                   (session, operation, json.dumps(clock, ensure_ascii=False, sort_keys=True) if clock else None))
        return _coat_payload(db, receipt)


def _coat_payload(db, receipt):
    station = require_session(db, receipt['session'])
    wet = read_wet_station(db, receipt['session'])
    if wet is None or receipt['cell'] != wet['cell']:
        raise Problem(409, 'not_wet_cell', '此原执不是本场湿印格的底涂')
    coat = read_wet_coat(db, receipt['session'], receipt['operation'])
    clock = coat['clock'] if coat is not None else None
    slip = make_slip({'session': receipt['session'], 'operation': receipt['operation'],
                      'cell': receipt['cell'], 'brush': receipt['brush'],
                      'release': station['release'], 'issue': station['issue']},
                     [clock] if clock else [], wet['calibration'])
    return {**receipt, 'slip': slip, 'wet_cell': wet['cell'], 'coat_clock': clock}


def wet_status(db, session):
    wet = read_wet_station(db, session)
    if wet is None:
        return None
    rows = db.execute('''SELECT operation, clock FROM wet_coats WHERE session = ? ORDER BY operation''', (session,))
    coats = [{'operation': row['operation'], 'clock': json.loads(row['clock']) if row['clock'] else None}
             for row in rows]
    return {'wet_cell': wet['cell'], 'calibration': wet['calibration'], 'coats': coats}


def read_receipt_with_slip(db, session, operation):
    """Return a plain receipt, or a wet coat receipt carrying the same slip."""
    receipt = find_receipt(db, session, operation)
    if receipt is None:
        return None
    coat = read_wet_coat(db, session, operation)
    if coat is None:
        return receipt
    return _coat_payload(db, receipt)
