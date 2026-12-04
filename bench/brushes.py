from workshop_data import one


BRUSH_SCHEMA = '''
CREATE TABLE IF NOT EXISTS brushes (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('clean', 'issued')),
    current_issue INTEGER REFERENCES issues(id),
    CHECK ((state = 'clean' AND current_issue IS NULL) OR
           (state = 'issued' AND current_issue IS NOT NULL))
);
'''


def read_brush(db, brush):
    return one(db, 'SELECT id AS brush, label, state, current_issue FROM brushes WHERE id = ?', (brush,))


def mark_issued(db, brush, issue):
    db.execute("UPDATE brushes SET state = 'issued', current_issue = ? WHERE id = ?", (issue, brush))


def mark_clean(db, brush):
    db.execute("UPDATE brushes SET state = 'clean', current_issue = NULL WHERE id = ?", (brush,))


def seed_sample_brush(db, sample):
    db.execute("INSERT INTO brushes (id, label, state) VALUES (?, ?, 'clean') ON CONFLICT(id) DO NOTHING",
               (sample['brush'], sample['label']))
