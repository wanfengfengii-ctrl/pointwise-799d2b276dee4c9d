from bench.brushes import mark_issued, read_brush
from bench.issue import create_issue, read_current_issue
from bench.store import bench_transaction
from workshop_data import Problem, identifier, one


LOADING_SCHEMA = '''
CREATE TABLE IF NOT EXISTS fills (
    id INTEGER PRIMARY KEY,
    brush TEXT NOT NULL REFERENCES brushes(id),
    glaze TEXT NOT NULL
);
'''


def load_and_issue(path, brush, session, glaze):
    brush = identifier(brush, 'brush')
    session = identifier(session, 'session')
    glaze = identifier(glaze, 'glaze')
    with bench_transaction(path) as db:
        item = read_brush(db, brush)
        if item is None:
            raise Problem(404, 'brush_missing', '未登记此刷具')
        if item['state'] != 'clean' or item['current_issue'] is not None:
            raise Problem(409, 'brush_unavailable', '刷具未归还清洗，不能再次装填')
        fill = db.execute('INSERT INTO fills (brush, glaze) VALUES (?, ?)', (brush, glaze)).lastrowid
        issue = create_issue(db, brush, session, fill)
        mark_issued(db, brush, issue)
        return read_current_issue(db, issue)


def read_fill(db, fill):
    return one(db, 'SELECT id AS fill, brush, glaze FROM fills WHERE id = ?', (fill,))
