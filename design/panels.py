from workshop_data import Problem, identifier, label, one


PANEL_SCHEMA = '''
CREATE TABLE IF NOT EXISTS revisions (
    id TEXT PRIMARY KEY,
    panel TEXT NOT NULL,
    title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS revision_cells (
    revision TEXT NOT NULL REFERENCES revisions(id),
    cell INTEGER NOT NULL CHECK (cell > 0),
    eligible INTEGER NOT NULL CHECK (eligible IN (0, 1)),
    PRIMARY KEY (revision, cell)
);
'''


def register_revision(db, panel, revision, title, cells, eligible):
    panel = identifier(panel, 'panel')
    revision = identifier(revision, 'revision')
    title = label(title, 'title')
    if (not isinstance(cells, list) or not 1 <= len(cells) <= 500
            or any(type(cell) is not int or cell != index for index, cell in enumerate(cells, 1))):
        raise Problem(422, 'invalid_cells', '稿格须为从 1 起连续递增的整数，最多 500 格')
    if (not isinstance(eligible, list) or any(type(cell) is not int for cell in eligible)
            or len(eligible) != len(set(eligible)) or not set(eligible).issubset(cells)):
        raise Problem(422, 'invalid_eligible', '可试格须属于本版稿格且互不重复')
    if read_revision(db, revision) is not None:
        raise Problem(409, 'revision_exists', '该修订号已有底稿')
    db.execute('INSERT INTO revisions (id, panel, title) VALUES (?, ?, ?)', (revision, panel, title))
    selected = set(eligible)
    db.executemany('INSERT INTO revision_cells (revision, cell, eligible) VALUES (?, ?, ?)',
                   ((revision, cell, int(cell in selected)) for cell in cells))
    return read_revision(db, revision)


def read_revision(db, revision):
    draft = one(db, 'SELECT id AS revision, panel, title FROM revisions WHERE id = ?', (revision,))
    if draft is None:
        return None
    cells = db.execute('SELECT cell, eligible FROM revision_cells WHERE revision = ? ORDER BY cell', (revision,)).fetchall()
    draft['cells'] = [row['cell'] for row in cells]
    draft['eligible'] = [row['cell'] for row in cells if row['eligible']]
    return draft


def seed_sample_revision(db, sample):
    if read_revision(db, sample['revision']) is None:
        register_revision(db, **sample)
