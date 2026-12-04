import json

from design.glazes import read_glaze
from design.panels import read_revision
from design.targets import TargetValidationError, normalize_targets
from workshop_data import Problem, identifier, one


RELEASE_SCHEMA = '''
CREATE TABLE IF NOT EXISTS releases (
    id INTEGER PRIMARY KEY,
    revision TEXT NOT NULL REFERENCES revisions(id),
    glaze TEXT NOT NULL REFERENCES glazes(id),
    glaze_label TEXT NOT NULL,
    targets TEXT NOT NULL
);
'''


def release_sheet(db, revision, glaze, targets):
    revision = identifier(revision, 'revision')
    glaze = identifier(glaze, 'glaze')
    draft = read_revision(db, revision)
    catalog_entry = read_glaze(db, glaze)
    if draft is None or catalog_entry is None:
        raise Problem(422, 'unknown_release_source', '请选择已登记的修订和釉种')
    try:
        ordered = normalize_targets(draft['eligible'], targets)
    except TargetValidationError as error:
        raise Problem(422, 'invalid_targets', str(error)) from error
    cursor = db.execute('INSERT INTO releases (revision, glaze, glaze_label, targets) VALUES (?, ?, ?, ?)',
                        (revision, glaze, catalog_entry['label'], json.dumps(ordered)))
    return read_release(db, cursor.lastrowid)


def read_release(db, release):
    record = one(db, 'SELECT id AS release, revision, glaze, glaze_label, targets FROM releases WHERE id = ?',
                 (release,))
    if record is not None:
        record['targets'] = json.loads(record['targets'])
    return record
