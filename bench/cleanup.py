from bench.brushes import mark_clean, read_brush
from bench.issue import read_current_issue, record_return
from bench.store import bench_transaction
from workshop_data import Problem, identifier, one
from workshop_http import peer_read


CLEAN_SCHEMA = '''
CREATE TABLE IF NOT EXISTS cleanings (
    id INTEGER PRIMARY KEY,
    issue INTEGER NOT NULL UNIQUE REFERENCES issues(id),
    brush TEXT NOT NULL REFERENCES brushes(id),
    session TEXT NOT NULL
);
'''


def fetch_session_state(teaching_url, session):
    return peer_read(teaching_url, '/session-state', session=session)


def return_and_clean(path, teaching_url, brush, session):
    brush = identifier(brush, 'brush')
    session = identifier(session, 'session')
    state = fetch_session_state(teaching_url, session)
    if state is None or state.get('session') != session or state.get('state') != 'closed':
        raise Problem(409, 'session_not_closed', '只有已关闭的场次可办理归还清洗')
    with bench_transaction(path) as db:
        item = read_brush(db, brush)
        if item is None:
            raise Problem(404, 'brush_missing', '未登记此刷具')
        issue = read_current_issue(db, item['current_issue'])
        if issue is None or issue['brush'] != brush or issue['session'] != session:
            raise Problem(409, 'return_mismatch', '此刷具的当前领用不属于所填场次')
        record_return(db, issue['issue'])
        cleaning = db.execute('INSERT INTO cleanings (issue, brush, session) VALUES (?, ?, ?)',
                              (issue['issue'], brush, session)).lastrowid
        mark_clean(db, brush)
        return read_cleaning_record(db, cleaning)


def read_cleaning_record(db, cleaning):
    return one(db, 'SELECT id AS cleaning, issue, brush, session FROM cleanings WHERE id = ?', (cleaning,))
