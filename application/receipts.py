from workshop_data import one


RECEIPT_SCHEMA = '''
CREATE TABLE IF NOT EXISTS receipts (
    session TEXT NOT NULL REFERENCES sessions(id),
    operation TEXT NOT NULL,
    cell INTEGER NOT NULL CHECK (cell > 0),
    brush TEXT NOT NULL,
    sequence INTEGER NOT NULL CHECK (sequence > 0),
    PRIMARY KEY (session, operation),
    UNIQUE (session, sequence)
);
'''


def find_receipt(db, session, operation):
    return one(db, '''SELECT session, operation, cell, brush, sequence FROM receipts
                      WHERE session = ? AND operation = ?''', (session, operation))


def record_receipt(db, session, operation, cell, brush, sequence):
    db.execute('INSERT INTO receipts (session, operation, cell, brush, sequence) VALUES (?, ?, ?, ?, ?)',
               (session, operation, cell, brush, sequence))
    return find_receipt(db, session, operation)


def same_receipt_input(receipt, cell, brush):
    return type(cell) is int and receipt['cell'] == cell and receipt['brush'] == brush
