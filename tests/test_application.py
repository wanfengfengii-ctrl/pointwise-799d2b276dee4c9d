from concurrent.futures import ThreadPoolExecutor
from http.client import RemoteDisconnected

from demo import request
from tests.support import WorkshopTest


class ApplicationTests(WorkshopTest):
    def test_receipt_repeat(self):
        self.prepare()
        fields = self.stroke_fields('A2', 2)
        with self.teaching_wire.lose_response('POST', '/apply', operation='A2') as lost:
            with self.assertRaises(RemoteDisconnected):
                request(self.teaching, '/apply', fields=fields, page=True)
            self.assertTrue(lost.entered.is_set())
        original = self.call('teaching', '/receipt', query={'session': 'S1', 'operation': 'A2'})
        self.assertEqual({'session': 'S1', 'operation': 'A2', 'cell': 2, 'brush': 'P', 'sequence': 1}, original)
        self.assertEqual(original, self.apply('A2', 2))
        self.assertIn('实涂原执', self.apply('A2', 2, page=True))
        review = self.call('teaching', '/review', query={'session': 'S1'})
        self.assertEqual([original], review['strokes'])
        self.assertEqual(1, self.count('receipts'))

    def test_changed_operation(self):
        self.prepare()
        original = self.apply('A1', 1)
        changed = self.apply('A1', 2, 409)
        self.assertEqual('operation_conflict', changed['error'])
        cross_brush = self.apply('A1', 1, 409, brush='Q')
        self.assertEqual('operation_conflict', cross_brush['error'])
        page = self.apply('A1', 2, 409, page=True)
        self.assertIn('该操作号已经用于另一组格位或刷具', page)
        self.assertEqual(original, self.call('teaching', '/receipt', query={'session': 'S1', 'operation': 'A1'}))
        self.assertEqual(1, self.count('receipts'))

    def test_illegal_target(self):
        self.prepare()
        self.assertEqual('cell_not_target', self.apply('X', 3, 422)['error'])
        self.call('teaching', '/apply', 422, fields=self.stroke_fields('X', True))
        self.assertEqual(0, self.count('receipts'))
        self.assertEqual(1, self.apply('X', 1)['sequence'])

    def test_foreign_brush(self):
        self.prepare()
        self.assertEqual('brush_mismatch', self.apply('X', 1, 409, brush='Q')['error'])
        self.assertEqual(0, self.count('receipts'))
        self.assertEqual('P', self.apply('X', 1)['brush'])

    def test_missing_receipt(self):
        self.prepare()
        existing = self.apply('A1', 1)
        missing = self.call('teaching', '/receipt', 404, query={'session': 'S1', 'operation': 'X'})
        self.assertEqual('receipt_missing', missing['error'])
        self.register('S2')
        self.call('teaching', '/receipt', 404, query={'session': 'S2', 'operation': 'A1'})
        self.assertEqual(existing, self.call('teaching', '/receipt', query={'session': 'S1', 'operation': 'A1'}))
        self.assertEqual(1, self.count('receipts'))

    def test_delayed_submission_and_paused_receipt_read(self):
        self.prepare()
        with ThreadPoolExecutor(max_workers=1) as workers:
            with self.teaching_wire.hold('POST', '/apply', operation='late') as hold:
                late = workers.submit(request, self.teaching, '/apply', fields=self.stroke_fields('late', 1), page=True)
                self.assertTrue(hold.entered.wait(5))
                self.assertEqual(1, self.apply('early', 2)['sequence'])
            self.assertEqual(200, late.result(timeout=5)[0])
            with self.teaching_wire.hold('GET', '/receipt', session='S1', operation='early') as hold:
                paused = workers.submit(request, self.teaching, '/receipt', query={'session': 'S1', 'operation': 'early'})
                self.assertTrue(hold.entered.wait(5))
                self.assertFalse(paused.done())
                review = self.call('teaching', '/review', query={'session': 'S1'})
                self.assertEqual(['early', 'late'], [stroke['operation'] for stroke in review['strokes']])
                self.assertEqual(2, review['coverage'])
            status, receipt = paused.result(timeout=5)
            self.assertEqual((200, 1, 2), (status, receipt['sequence'], receipt['cell']))
