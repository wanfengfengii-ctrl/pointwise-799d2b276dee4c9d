from tests.support import WorkshopTest

WINDOW_LO, WINDOW_HI = 60, 90


class WetPrintTests(WorkshopTest):
    def setUp(self):
        super().setUp()
        self.teaching_clocks = self.resources.enter_context(self.clock_file('teaching'))
        self.bench_clocks = self.resources.enter_context(self.clock_file('bench'))
        self.set_clocks({'T': {'run': 'T1', 'second': 100}}, {'T': {'run': 'T1', 'second': 100}})

    def clock_file(self, station):
        from contextlib import contextmanager
        from pathlib import Path
        import os

        @contextmanager
        def managed():
            from tempfile import NamedTemporaryFile
            handle = NamedTemporaryFile('w', suffix='.json', delete=False, dir=self.root)
            handle.write('{}')
            handle.close()
            name = 'WETPRINT_TEACHING_CLOCKS' if station == 'teaching' else 'WETPRINT_BENCH_CLOCKS'
            previous = os.environ.get(name)
            os.environ[name] = handle.name
            try:
                yield handle.name
            finally:
                os.environ.pop(name, None)
                if previous is not None:
                    os.environ[name] = previous

        return managed()

    def set_clocks(self, teaching, bench):
        import json
        with open(self.teaching_clocks, 'w') as handle:
            json.dump(teaching, handle)
        with open(self.bench_clocks, 'w') as handle:
            json.dump(bench, handle)

    def wet_prepare(self, wet_cell=1, targets=None, session='S1'):
        release = self.release(targets=targets)
        self.register(session)
        issue = self.load(session)
        self.call('teaching', '/open', 200, form_body=True,
                  fields={**self.open_fields(release, issue, session), 'wet_cell': str(wet_cell)})
        return release, issue

    def coat(self, operation, cell=1, session='S1'):
        return self.call('teaching', '/apply', 200, form_body=True,
                         fields=self.stroke_fields(operation, cell, session=session))

    def test_wet_cell_validation(self):
        release = self.release()
        self.register()
        issue = self.load()
        error = self.call('teaching', '/open', 422, form_body=True,
                          fields={**self.open_fields(release, issue), 'wet_cell': '3'})
        self.assertEqual('invalid_wet_cell', error['error'])
        self.assertEqual('pending', self.call('teaching', '/session', query={'session': 'S1'})['state'])

    def test_same_device_window(self):
        self.wet_prepare()
        coat = self.coat('C1')
        self.assertIn('slip', coat)
        for second, expected in ((159, 'out_of_window'), (160, 'eligible'), (190, 'eligible'), (191, 'out_of_window')):
            self.set_clocks({'T': {'run': 'T1', 'second': 100}}, {'T': {'run': 'T1', 'second': second}})
            with self.subTest(second=second):
                self.assertEqual(expected, self.call('bench', '/wet-press', query={'slip': coat['slip']})['state'])
        self.set_clocks({'T': {'run': 'T1', 'second': 100}}, {'T': {'run': 'T1', 'second': 160}})
        press = self.call('bench', '/wet-press', 201, form_body=True, fields={'slip': coat['slip'], 'operation': 'W1'})
        self.assertEqual('pressed', self.call('bench', '/wet-press', query={'slip': coat['slip']})['state'])
        self.assertEqual({'lo': WINDOW_LO, 'hi': WINDOW_LO, 'exact': True}, press['duration'])
        self.set_clocks({'T': {'run': 'T1', 'second': 100}}, {'T': {'run': 'T1', 'second': 190}})
        other = self.call('bench', '/wet-press', 201, form_body=True, fields={'slip': coat['slip'], 'operation': 'W2'})
        self.assertEqual({'lo': WINDOW_HI, 'hi': WINDOW_HI, 'exact': True}, other['duration'])

    def test_other_run_not_compatible(self):
        self.wet_prepare()
        coat = self.coat('C1')
        self.set_clocks({'T': {'run': 'T1', 'second': 100}}, {'T2': {'run': 'T2', 'second': 160}})
        view = self.call('bench', '/wet-press', query={'slip': coat['slip']})
        self.assertEqual('pending', view['state'])
        self.call('bench', '/wet-press', 409, form_body=True,
                  fields={'slip': coat['slip'], 'operation': 'W1'})

    def test_delayed_submission_rejects(self):
        self.wet_prepare()
        coat = self.coat('C1')
        self.set_clocks({'T': {'run': 'T1', 'second': 100}}, {'T': {'run': 'T1', 'second': 160}})
        self.assertEqual('eligible', self.call('bench', '/wet-press', query={'slip': coat['slip']})['state'])
        self.set_clocks({'T': {'run': 'T1', 'second': 100}}, {'T': {'run': 'T1', 'second': 191}})
        self.call('bench', '/wet-press', 409, form_body=True, fields={'slip': coat['slip'], 'operation': 'W1'})

    def test_calibration_interval(self):
        from wetprint import evaluate, parse_slip, make_slip
        calibration = [
            {'device': 'T', 'run': 'T1', 'second': 40, 'side': 'teaching', 'step': 1},
            {'device': 'B', 'run': 'B1', 'second': 64, 'side': 'bench', 'step': 2},
            {'device': 'T', 'run': 'T1', 'second': 44, 'side': 'teaching', 'step': 3},
        ]
        identity = {'session': 'S1', 'operation': 'A1', 'cell': 1, 'brush': 'P', 'release': 1, 'issue': 1}
        body = parse_slip(make_slip(identity, [{'device': 'T', 'run': 'T1', 'second': 100}], calibration))
        early = evaluate(body, {'B': {'device': 'B', 'run': 'B1', 'second': 181}})
        self.assertEqual(('pending', {'lo': 57, 'hi': 61, 'exact': False}),
                         (early['state'], early['duration']))
        late = evaluate(body, {'B': {'device': 'B', 'run': 'B1', 'second': 197}})
        self.assertEqual(('eligible', {'lo': 73, 'hi': 77, 'exact': False}),
                         (late['state'], late['duration']))

    def test_unpressed_wet_cell_blocks_book(self):
        self.wet_prepare()
        self.coat('C1')
        self.apply('A2', 2)
        review = self.call('teaching', '/review', query={'session': 'S1'})
        self.assertEqual(1, review['coverage'])
        self.assertEqual([2], review['covered'])
        self.assertEqual([1], review['missing'])
        self.assertEqual(['A2'], [stroke['operation'] for stroke in review['strokes']])
        self.assertEqual([], review['wet']['verified'])
        error = self.finish(status=409)
        self.assertEqual(('coverage_incomplete', [1]), (error['error'], error['missing']))

    def test_press_enables_book_and_lookup(self):
        self.wet_prepare()
        coat = self.coat('C1')
        self.apply('A2', 2)
        self.set_clocks({'T': {'run': 'T1', 'second': 100}}, {'T': {'run': 'T1', 'second': 160}})
        press = self.call('bench', '/wet-press', 201, form_body=True,
                          fields={'slip': coat['slip'], 'operation': 'W1'})
        self.assertEqual((1, 'C1'), (press['cell'], press['coat']))
        book = self.finish()
        self.assertEqual([1, 2], book['covered'])
        self.assertEqual(['W1'], book['wet']['verified'])
        self.assertEqual({'lo': 60, 'hi': 60, 'exact': True}, book['wet']['presses'][0]['duration'])
        self.restart()
        recovered = self.call('teaching', '/book', query={'book': book['book']})
        self.assertEqual(book, recovered)
        self.assertEqual(press, self.call('bench', '/wet-press-receipt', query={'session': 'S1', 'operation': 'W1'}))

    def test_press_repeat_and_conflict(self):
        self.wet_prepare()
        coat = self.coat('C1')
        self.set_clocks({'T': {'run': 'T1', 'second': 100}}, {'T': {'run': 'T1', 'second': 160}})
        press = self.call('bench', '/wet-press', 201, form_body=True,
                          fields={'slip': coat['slip'], 'operation': 'W1'})
        self.assertEqual(press, self.call('bench', '/wet-press', 201, form_body=True,
                                          fields={'slip': coat['slip'], 'operation': 'W1'}))
        changed = self.call('bench', '/wet-press', 409, form_body=True,
                            fields={'slip': self.tamper(coat['slip'], cell=2), 'operation': 'W1'})
        self.assertEqual('operation_conflict', changed['error'])
        self.assertEqual(1, self.count('wet_presses'))

    def test_press_survives_window_drift(self):
        self.wet_prepare()
        coat = self.coat('C1')
        self.set_clocks({'T': {'run': 'T1', 'second': 100}}, {'T': {'run': 'T1', 'second': 160}})
        original = self.call('bench', '/wet-press', 201, form_body=True,
                             fields={'slip': coat['slip'], 'operation': 'W1'})
        self.set_clocks({'T': {'run': 'T1', 'second': 100}}, {'T': {'run': 'T1', 'second': 300}})
        self.assertEqual(original, self.call('bench', '/wet-press-receipt', query={'session': 'S1', 'operation': 'W1'}))
        self.assertEqual(original, self.call('bench', '/wet-press', 201, form_body=True,
                                             fields={'slip': coat['slip'], 'operation': 'W1'}))

    def test_press_not_counted_without_matching_receipt(self):
        self.wet_prepare()
        self.coat('C1')
        self.apply('A2', 2)
        from pathlib import Path
        from application.store import teaching_transaction
        from review.eligibility import store_press_check
        path = Path(self.root) / 'teaching.sqlite3'
        store_press_check(path, {'session': 'S1', 'operation': 'FAKE', 'cell': 1, 'coat': 'C1',
                                 'issue': 99, 'release': 1, 'duration': {'lo': 60, 'hi': 60, 'exact': True},
                                 'basis': {}})
        review = self.call('teaching', '/review', query={'session': 'S1'})
        self.assertEqual([], review['wet']['verified'])
        self.assertEqual('coverage_incomplete', self.finish(status=409)['error'])

    def tamper(self, slip, **changes):
        import json
        body = json.loads(slip)
        body.update(changes)
        return json.dumps(body)

    def count(self, table):
        if table == 'wet_presses':
            from pathlib import Path
            from bench.store import bench_transaction
            with bench_transaction(Path(self.root) / 'bench.sqlite3', write=False) as db:
                return db.execute('SELECT count(*) FROM wet_presses').fetchone()[0]
        return super().count(table)
