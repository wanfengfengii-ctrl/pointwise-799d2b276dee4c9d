import json

from workshop_data import one


BOOK_SCHEMA = '''
CREATE TABLE IF NOT EXISTS books (
    id INTEGER PRIMARY KEY,
    session TEXT NOT NULL UNIQUE REFERENCES sessions(id),
    snapshot TEXT NOT NULL
);
'''


def seal_book(db, station, sheet, coverage, notes, wet=None):
    snapshot = {'session': station['session'], 'desk': station['desk'], 'brush': station['brush'],
                'issue': station['issue'], 'fill': station['fill'], 'release': sheet, 'notes': notes, **coverage}
    if wet is not None:
        snapshot['wet'] = wet
    cursor = db.execute('INSERT INTO books (session, snapshot) VALUES (?, ?)',
                        (station['session'], json.dumps(snapshot, ensure_ascii=False)))
    return {'book': cursor.lastrowid, **snapshot}


def decode_book(row):
    if row is None:
        return None
    return {'book': row['id'], **json.loads(row['snapshot'])}


def read_book(db, number):
    return decode_book(one(db, 'SELECT id, snapshot FROM books WHERE id = ?', (number,)))


def read_session_book(db, session):
    return decode_book(one(db, 'SELECT id, snapshot FROM books WHERE session = ?', (session,)))
