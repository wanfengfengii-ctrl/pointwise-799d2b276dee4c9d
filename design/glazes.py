from workshop_data import identifier, label, one


GLAZE_SCHEMA = '''
CREATE TABLE IF NOT EXISTS glazes (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL
);
'''


def register_glaze(db, glaze, name):
    glaze = identifier(glaze, 'glaze')
    name = label(name, 'label')
    db.execute('''INSERT INTO glazes (id, label) VALUES (?, ?)
                  ON CONFLICT(id) DO UPDATE SET label = excluded.label''', (glaze, name))
    return read_glaze(db, glaze)


def read_glaze(db, glaze):
    return one(db, 'SELECT id AS glaze, label FROM glazes WHERE id = ?', (glaze,))


def list_glazes(db):
    rows = db.execute('SELECT id AS glaze, label FROM glazes ORDER BY id')
    return [dict(row) for row in rows]


def seed_sample_glazes(db, sample):
    db.executemany('INSERT INTO glazes (id, label) VALUES (?, ?) ON CONFLICT(id) DO NOTHING', sample.items())
