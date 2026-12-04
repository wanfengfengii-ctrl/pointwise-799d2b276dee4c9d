import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class Problem(Exception):
    def __init__(self, status, code, message, **details):
        super().__init__(message)
        self.status = status
        self.payload = {'error': code, 'message': message, **details}


def identifier(value, field):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', value):
        raise Problem(422, 'invalid_identifier', f'{field} 须为 1 至 64 位字母、数字、下划线或连字符标识')
    return value


def positive_integer(value, field):
    if type(value) is not int or not 0 < value <= 2**63 - 1:
        raise Problem(422, 'invalid_integer', f'{field} 须为正整数')
    return value


def label(value, field, limit=120, *, allow_empty=False):
    if not isinstance(value, str) or len(value) > limit or (not allow_empty and not value.strip()):
        raise Problem(422, 'invalid_text', f'{field} 须为长度合规的文本')
    return value.strip()


def read_sample():
    path = Path(__file__).resolve().parent / 'samples' / 'workshop.json'
    return json.loads(path.read_text(encoding='utf-8'))


def connect_store(path):
    connection = sqlite3.connect(path, isolation_level=None, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


def install_schema(connection, schemas):
    connection.executescript('BEGIN IMMEDIATE;\n' + '\n'.join(schemas) + '\nCOMMIT;')


@contextmanager
def transaction(connection, *, write):
    try:
        connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def one(connection, sql, parameters=()):
    row = connection.execute(sql, parameters).fetchone()
    return dict(row) if row is not None else None
