from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from tempfile import TemporaryDirectory
from threading import Event, Lock
from unittest import TestCase

from application.server import TeachingRequestHandler
from application.store import teaching_transaction
from bench.server import BenchRequestHandler
from bench.store import bench_transaction
from demo import request, running_workshop
from workshop_data import Problem, read_sample


@dataclass
class Gate:
    method: str
    route: str
    fields: dict
    entered: Event = field(default_factory=Event)
    proceed: Event = field(default_factory=Event)

    def matches(self, method, route, fields):
        return self.method == method and self.route == route and all(fields.get(k) == v for k, v in self.fields.items())


class WireControl:
    def __init__(self):
        self.lock = Lock()
        self.holds = []
        self.drops = []

    @contextmanager
    def armed(self, queue, gate):
        with self.lock:
            queue.append(gate)
        try:
            yield gate
        finally:
            gate.proceed.set()
            with self.lock:
                if gate in queue:
                    queue.remove(gate)

    def hold(self, method, route, **fields):
        return self.armed(self.holds, Gate(method, route, fields))

    def lose_response(self, method, route, **fields):
        return self.armed(self.drops, Gate(method, route, fields))

    def claim(self, queue, method, route, fields):
        with self.lock:
            for index, gate in enumerate(queue):
                if gate.matches(method, route, fields):
                    return queue.pop(index)
        return None

    def handler(self, parent):
        control = self

        class Controlled(parent):
            def dispatch(self, method, route, fields):
                self.wire_action = (method, route, fields)
                gate = control.claim(control.holds, *self.wire_action)
                if gate is not None:
                    gate.entered.set()
                    if not gate.proceed.wait(8):
                        raise Problem(503, 'test_hold_timeout', '测试夹具未释放请求')
                return super().dispatch(method, route, fields)

            def reply(self, status, result, body):
                if 200 <= status < 300 and hasattr(self, 'wire_action'):
                    gate = control.claim(control.drops, *self.wire_action)
                    if gate is not None:
                        self.close_connection = True
                        gate.entered.set()
                        return
                super().reply(status, result, body)

        return Controlled


class WorkshopTest(TestCase):
    def setUp(self):
        self.sample = read_sample()
        self.resources = ExitStack()
        self.addCleanup(self.resources.close)
        self.root = self.resources.enter_context(TemporaryDirectory(prefix='pottery-regression-'))
        self.teaching_wire = WireControl()
        self.bench_wire = WireControl()
        self.boot()

    def boot(self):
        self.runtime = self.resources.enter_context(ExitStack())
        self.teaching, self.bench = self.runtime.enter_context(running_workshop(
            self.root, teaching_handler=self.teaching_wire.handler(TeachingRequestHandler),
            bench_handler=self.bench_wire.handler(BenchRequestHandler)))

    def restart(self):
        self.runtime.close()
        self.boot()

    def call(self, station, route, status=200, **parameters):
        actual, payload = request(getattr(self, station), route, **parameters)
        self.assertEqual(status, actual, payload)
        return payload

    def release(self, targets=None, glaze=None, revision=None):
        job = self.sample['class']
        return self.call('teaching', '/release', 201, form_body=True, fields={
            'revision': revision or self.sample['panel']['revision'], 'glaze': glaze or job['glaze'],
            'targets': ','.join(map(str, job['targets'] if targets is None else targets))})

    def register(self, session='S1'):
        return self.call('teaching', '/session', 201, fields={'session': session, 'desk': self.sample['class']['desk']})

    def load(self, session='S1', glaze='red'):
        return self.call('bench', '/load', 201, form_body=True, fields={'session': session, 'brush': 'P', 'glaze': glaze})

    def open_fields(self, release, issue, session='S1'):
        return {'session': session, 'release': release['release'], 'issue': issue['issue']}

    def prepare(self, session='S1', *, targets=None, glaze='red'):
        release = self.release(targets=targets, glaze=glaze)
        self.register(session)
        issue = self.load(session, glaze)
        self.call('teaching', '/open', form_body=True, fields=self.open_fields(release, issue, session))
        return release, issue

    def stroke_fields(self, operation, cell, *, session='S1', brush='P'):
        return {'session': session, 'operation': operation, 'cell': cell, 'brush': brush}

    def apply(self, operation, cell, status=200, *, session='S1', brush='P', page=False):
        return self.call('teaching', '/apply', status, fields=self.stroke_fields(operation, cell, session=session, brush=brush),
                         page=page, form_body=True)

    def finish(self, session='S1', status=201):
        return self.call('teaching', '/finish', status, form_body=True,
                         fields={'session': session, 'notes': self.sample['class']['notes']})

    def clean(self, session='S1', status=201, *, page=False):
        return self.call('bench', '/clean', status, fields={'session': session, 'brush': 'P'}, page=page, form_body=True)

    def count(self, table):
        # Only these fixed statements run against the isolated test databases.
        teaching = {'releases': 'SELECT count(*) FROM releases', 'books': 'SELECT count(*) FROM books',
                    'receipts': 'SELECT count(*) FROM receipts'}
        bench = {'fills': 'SELECT count(*) FROM fills', 'issues': 'SELECT count(*) FROM issues',
                 'cleanings': 'SELECT count(*) FROM cleanings'}
        if table in teaching:
            from pathlib import Path
            with teaching_transaction(Path(self.root) / 'teaching.sqlite3', write=False) as db:
                return db.execute(teaching[table]).fetchone()[0]
        from pathlib import Path
        with bench_transaction(Path(self.root) / 'bench.sqlite3', write=False) as db:
            return db.execute(bench[table]).fetchone()[0]
