from pathlib import Path

from application.store import initialize_teaching_store, teaching_transaction
from bench.store import bench_transaction, initialize_bench_store
from tests.support import WorkshopTest


class ReviewTests(WorkshopTest):
    def test_repeat_not_coverage(self):
        self.prepare()
        first = self.apply('A1', 1)
        second = self.apply('B1', 1)
        review = self.call('teaching', '/review', query={'session': 'S1'})
        self.assertEqual((1, [1], [2], [first, second]),
                         (review['coverage'], review['covered'], review['missing'], review['strokes']))
        error = self.finish(status=409)
        self.assertEqual(('coverage_incomplete', 1, [2]), (error['error'], error['coverage'], error['missing']))
        self.assertEqual(0, self.count('books'))
        self.assertEqual('open', self.call('teaching', '/session-state', query={'session': 'S1'})['state'])

    def test_empty_and_ordered_missing(self):
        self.prepare(targets=[3, 2, 1])
        review = self.call('teaching', '/review', query={'session': 'S1'})
        self.assertEqual((0, [], [1, 2, 3], []),
                         (review['coverage'], review['covered'], review['missing'], review['strokes']))
        self.apply('M', 2)
        self.assertEqual([1, 3], self.finish(status=409)['missing'])
        self.assertEqual(0, self.count('books'))

    def test_clean_while_open(self):
        _, issue = self.prepare()
        html = self.clean(status=409, page=True)
        self.assertIn('只有已关闭的场次可办理归还清洗', html)
        self.assertEqual(issue, self.call('bench', '/issue', query={'issue': issue['issue']}))
        self.assertEqual(issue['issue'], self.call('bench', '/brush', query={'brush': 'P'})['current_issue'])
        self.assertEqual(0, self.count('cleanings'))
        self.assertEqual(1, self.apply('A1', 1)['sequence'])

    def test_clean_with_closed_foreign_session(self):
        self.prepare()
        self.apply('A2', 2)
        self.apply('A1', 1)
        self.finish()
        self.clean()
        _, newer = self.prepare('S2', glaze='blue')
        self.assertEqual('return_mismatch', self.clean(status=409)['error'])
        self.assertEqual(newer, self.call('bench', '/issue', query={'issue': newer['issue']}))
        self.assertEqual(1, self.count('cleanings'))

    def test_close_clean_and_reopen(self):
        release, issue = self.prepare()
        first = self.apply('A2', 2)
        second = self.apply('A1', 1)
        book = self.finish()
        self.assertEqual((1, 2), (first['sequence'], second['sequence']))
        self.assertEqual(release, book['release'])
        self.assertEqual(([1, 2], 2, []), (book['covered'], book['coverage'], book['missing']))
        self.assertEqual([first, second], book['strokes'])
        self.assertEqual([2, 1], [stroke['cell'] for stroke in book['strokes']])
        self.assertEqual('session_not_open', self.apply('NO', 1, 409)['error'])
        self.assertEqual(first, self.apply('A2', 2))
        self.assertEqual(2, self.count('receipts'))
        self.finish(status=409)
        self.assertEqual(1, self.count('books'))
        clean = self.clean()
        self.assertEqual((issue['issue'], 'P', 'S1'), (clean['issue'], clean['brush'], clean['session']))
        self.assertEqual(clean, self.call('bench', '/cleaning', query={'cleaning': clean['cleaning']}))
        self.call('bench', '/issue', 404, query={'issue': issue['issue']})
        self.restart()
        self.assertEqual(book, self.call('teaching', '/book', query={'book': book['book']}))
        self.assertEqual({'state': 'closed', **book}, self.call('teaching', '/review', query={'session': 'S1'}))
        page = self.call('teaching', '/book', query={'book': book['book']}, page=True)
        self.assertIn('目标格 1, 2 · 覆盖 2 格', page)
        self.assertLess(page.index('第 1 笔 · 格 2'), page.index('第 2 笔 · 格 1'))
        self.assertEqual('clean', self.call('bench', '/brush', query={'brush': 'P'})['state'])
        _, fresh = self.prepare('S2', glaze='blue')
        self.assertNotEqual(issue['issue'], fresh['issue'])
        self.assertEqual('blue', self.call('bench', '/fill', query={'fill': fresh['fill']})['glaze'])
        self.assertEqual(first, self.apply('A2', 2))
        self.assertEqual(1, self.apply('A2', 1, session='S2')['sequence'])
        self.assertEqual(book, self.call('teaching', '/book', query={'book': book['book']}))

    def test_unknown_book(self):
        missing = self.call('teaching', '/book', 404, query={'book': 812})
        self.assertEqual('book_missing', missing['error'])
        self.assertEqual(0, self.count('books'))

    def test_seal_atomic(self):
        self.prepare()
        self.apply('A2', 2)
        self.apply('A1', 1)
        path = Path(self.root) / 'teaching.sqlite3'
        with teaching_transaction(path) as db:
            db.execute("""CREATE TRIGGER test_reject_book BEFORE INSERT ON books
                          BEGIN SELECT RAISE(ABORT, 'test book write refusal'); END""")
        self.assertEqual('storage_failure', self.finish(status=500)['error'])
        self.assertEqual('open', self.call('teaching', '/session-state', query={'session': 'S1'})['state'])
        self.assertEqual(0, self.count('books'))
        third = self.apply('A3', 2)
        self.assertEqual(3, third['sequence'])
        with teaching_transaction(path) as db:
            db.execute('DROP TRIGGER test_reject_book')
        book = self.finish()
        self.assertEqual(['A2', 'A1', 'A3'], [stroke['operation'] for stroke in book['strokes']])
        self.assertEqual((1, 2), (self.count('books'), book['coverage']))

    def test_repeat_initialization_preserves_user_data(self):
        release, issue = self.prepare()
        first = self.apply('A2', 2)
        self.apply('A1', 1)
        book = self.finish()
        self.call('teaching', '/revision', 201, fields={'panel': 'Tile-A', 'revision': 'D2', 'title': '教师改稿',
                                                      'cells': [1, 2, 3], 'eligible': [1, 3]})
        self.call('teaching', '/glazes', 201, fields={'glaze': 'red', 'label': '教室自配胭脂红'})
        root = Path(self.root)
        with teaching_transaction(root / 'teaching.sqlite3') as db:
            db.execute('UPDATE revisions SET title = ? WHERE id = ?', ('保留的原稿批注', 'D1'))
        with bench_transaction(root / 'bench.sqlite3') as db:
            db.execute('UPDATE brushes SET label = ? WHERE id = ?', ('教师标记刷', 'P'))
        initialize_teaching_store(root / 'teaching.sqlite3')
        initialize_bench_store(root / 'bench.sqlite3')
        self.restart()
        self.assertEqual('保留的原稿批注', self.call('teaching', '/revision', query={'revision': 'D1'})['title'])
        revision = self.call('teaching', '/revision', query={'revision': 'D2'})
        self.assertEqual(('教师改稿', [1, 3]), (revision['title'], revision['eligible']))
        glazes = self.call('teaching', '/glazes')['glazes']
        self.assertIn({'glaze': 'red', 'label': '教室自配胭脂红'}, glazes)
        brush = self.call('bench', '/brush', query={'brush': 'P'})
        self.assertEqual(('教师标记刷', 'issued', issue['issue']), (brush['label'], brush['state'], brush['current_issue']))
        self.assertEqual(book, self.call('teaching', '/book', query={'book': book['book']}))
        self.assertEqual(release, self.call('teaching', '/release', query={'release': release['release']}))
        self.assertEqual(first, self.call('teaching', '/receipt', query={'session': 'S1', 'operation': 'A2'}))
        self.assertEqual((1, 1, 2, 1, 0), tuple(self.count(table) for table in
                                              ('releases', 'books', 'receipts', 'fills', 'cleanings')))
