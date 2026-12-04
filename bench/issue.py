from workshop_data import one


ISSUE_SCHEMA = '''
CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY,
    brush TEXT NOT NULL REFERENCES brushes(id),
    session TEXT NOT NULL,
    fill INTEGER NOT NULL UNIQUE REFERENCES fills(id),
    returned INTEGER NOT NULL DEFAULT 0 CHECK (returned IN (0, 1))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_issue_per_brush ON issues(brush) WHERE returned = 0;
'''


def create_issue(db, brush, session, fill):
    result = db.execute('INSERT INTO issues (brush, session, fill) VALUES (?, ?, ?)', (brush, session, fill))
    return result.lastrowid


def read_current_issue(db, issue):
    return one(db, '''
        SELECT i.id AS issue, i.brush, i.session, i.fill, f.glaze
        FROM issues AS i
        JOIN brushes AS b ON b.id = i.brush AND b.current_issue = i.id
        JOIN fills AS f ON f.id = i.fill AND f.brush = i.brush
        WHERE i.id = ? AND i.returned = 0 AND b.state = 'issued'
    ''', (issue,))


def record_return(db, issue):
    db.execute('UPDATE issues SET returned = 1 WHERE id = ?', (issue,))
