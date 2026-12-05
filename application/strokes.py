from application.order import next_stroke_sequence
from application.receipts import find_receipt, record_receipt, same_receipt_input
from application.store import teaching_transaction
from application.wet import read_wet_station
from design.release import read_release
from session.roster import require_session
from workshop_data import Problem, identifier


def apply_stroke(path, session, cell, brush, operation):
    session = identifier(session, 'session')
    operation = identifier(operation, 'operation')
    with teaching_transaction(path) as db:
        original = find_receipt(db, session, operation)
        if original is not None:
            if not same_receipt_input(original, cell, brush):
                raise Problem(409, 'operation_conflict', '该操作号已经用于另一组格位或刷具')
            return original
        station = require_session(db, session)
        if station['state'] != 'open':
            raise Problem(409, 'session_not_open', '现场未开放首次试涂')
        sheet = read_release(db, station['release'])
        if type(cell) is not int or cell not in sheet['targets']:
            raise Problem(422, 'cell_not_target', '试涂格须属于本场冻结的目标格')
        if brush != station['brush']:
            raise Problem(409, 'brush_mismatch', '须使用本场领用的刷具')
        sequence = next_stroke_sequence(db, session)
        return record_receipt(db, session, operation, cell, brush, sequence)


def apply_any(path, session, cell, brush, operation):
    """Route a wet cell's first coat to the wet entry; all other cells stay plain."""
    identifier(session, 'session')
    identifier(operation, 'operation')
    with teaching_transaction(path, write=False) as db:
        station = require_session(db, session)
        wet = read_wet_station(db, session)
        is_wet = (wet is not None and type(cell) is int and cell == wet['cell']
                  and brush == station['brush'])
        existing = find_receipt(db, session, operation)
        if existing is not None and wet is not None and existing['cell'] == wet['cell']:
            is_wet = True
    if is_wet:
        from application.wet import apply_wet_coat
        return apply_wet_coat(path, session, cell, brush, operation)
    return apply_stroke(path, session, cell, brush, operation)
