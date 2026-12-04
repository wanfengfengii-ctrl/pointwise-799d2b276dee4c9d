from application.order import read_ordered_strokes
from application.store import teaching_transaction
from design.release import read_release
from review.book import read_session_book, seal_book
from review.coverage import calculate_coverage
from session.closing import close_session
from session.roster import require_session
from workshop_data import Problem, identifier, label


def assess(db, station):
    sheet = read_release(db, station['release'])
    session = station['session']
    coverage = calculate_coverage(sheet['targets'], read_ordered_strokes(db, session),
                                  session=session, brush=station['brush'])
    return sheet, coverage


def review_status(path, session):
    session = identifier(session, 'session')
    with teaching_transaction(path, write=False) as db:
        station = require_session(db, session)
        if station['state'] == 'pending':
            raise Problem(409, 'session_not_started', '场次开场后才能核对讲评')
        if station['state'] == 'closed':
            return {'state': 'closed', **read_session_book(db, session)}
        sheet, coverage = assess(db, station)
        return {'session': session, 'state': 'open', 'release': sheet, **coverage}


def finish_session(path, session, notes):
    session = identifier(session, 'session')
    notes = label(notes, 'notes', 1000, allow_empty=True)
    with teaching_transaction(path) as db:
        station = require_session(db, session)
        if station['state'] != 'open':
            raise Problem(409, 'session_not_open', '只有开放场次可以签册')
        sheet, coverage = assess(db, station)
        if coverage['missing']:
            raise Problem(409, 'coverage_incomplete', '目标格尚未涂齐，本场保持开放',
                          coverage=coverage['coverage'], covered=coverage['covered'], missing=coverage['missing'])
        close_session(db, session)
        return seal_book(db, station, sheet, coverage, notes)
