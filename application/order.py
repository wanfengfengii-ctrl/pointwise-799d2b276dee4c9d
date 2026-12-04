def next_stroke_sequence(db, session):
    row = db.execute('SELECT COALESCE(MAX(sequence), 0) + 1 FROM receipts WHERE session = ?', (session,)).fetchone()
    return row[0]


def read_ordered_strokes(db, session):
    rows = db.execute('''SELECT session, operation, cell, brush, sequence FROM receipts
                         WHERE session = ? ORDER BY sequence''', (session,))
    return [dict(row) for row in rows]
