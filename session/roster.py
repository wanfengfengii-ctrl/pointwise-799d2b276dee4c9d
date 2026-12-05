from workshop_data import Problem, identifier, label, one


SESSION_SCHEMA = '''
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    desk TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending', 'open', 'closed')),
    release_id INTEGER REFERENCES releases(id),
    issue_id INTEGER,
    fill_id INTEGER,
    brush TEXT,
    wet_cell INTEGER,
    CHECK ((state = 'pending' AND release_id IS NULL AND issue_id IS NULL AND fill_id IS NULL AND brush IS NULL) OR
           (state IN ('open', 'closed') AND release_id IS NOT NULL AND issue_id IS NOT NULL AND
            fill_id IS NOT NULL AND brush IS NOT NULL))
);
'''


def ensure_session_columns(db):
    columns = {row['name'] for row in db.execute('PRAGMA table_info(sessions)')}
    if 'wet_cell' not in columns:
        db.execute('ALTER TABLE sessions ADD COLUMN wet_cell INTEGER')


def register_session(db, session, desk):
    session = identifier(session, 'session')
    desk = label(desk, 'desk')
    if read_session(db, session) is not None:
        raise Problem(409, 'session_exists', '同号场次已经登记')
    db.execute("INSERT INTO sessions (id, desk, state) VALUES (?, ?, 'pending')", (session, desk))
    return read_session(db, session)


def read_session(db, session):
    return one(db, '''SELECT id AS session, desk, state, release_id AS release,
                             issue_id AS issue, fill_id AS fill, brush, wet_cell
                      FROM sessions WHERE id = ?''', (session,))


def read_session_state(db, session):
    return one(db, 'SELECT id AS session, state FROM sessions WHERE id = ?', (session,))


def require_session(db, session):
    row = read_session(db, session)
    if row is None:
        raise Problem(404, 'session_missing', '没有此场次')
    return row
