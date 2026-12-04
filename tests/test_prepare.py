from tests.support import WorkshopTest


class PrepareTests(WorkshopTest):
    def test_open_red_sheet(self):
        release, issue = self.prepare()
        self.assertEqual([1, 2], release['targets'])
        view = self.call('teaching', '/workbench', query={'session': 'S1'})
        self.assertEqual(release, view['release'])
        self.assertEqual(('open', 'P', issue['issue'], issue['fill']),
                         tuple(view['session'][name] for name in ('state', 'brush', 'issue', 'fill')))
        self.assertEqual(issue, self.call('bench', '/issue', query={'issue': issue['issue']}))
        page = self.call('teaching', '/workbench', query={'session': 'S1'}, page=True)
        for label in ('目标格 1, 2', '红釉', '刷具 P', 'action="/apply"', '按原号查执'):
            self.assertIn(label, page)

    def test_frozen_revision(self):
        release = self.release()
        new = {'panel': 'Tile-A', 'revision': 'D2', 'title': '去掉第二格', 'cells': '1,2,3', 'eligible': '1,3'}
        self.call('teaching', '/revision', 201, fields=new, page=True)
        self.call('teaching', '/revision', 409, fields={**new, 'eligible': '2'}, page=True)
        self.assertEqual([1, 3], self.call('teaching', '/revision', query={'revision': 'D2'})['eligible'])
        self.assertEqual([1, 2, 3], self.call('teaching', '/revision', query={'revision': 'D1'})['eligible'])
        self.register()
        issue = self.load()
        self.call('teaching', '/open', form_body=True, fields=self.open_fields(release, issue))
        view = self.call('teaching', '/workbench', query={'session': 'S1'})
        self.assertEqual(release, view['release'])
        self.assertEqual(['D1', [1, 2]], [view['release']['revision'], view['release']['targets']])

    def test_reload_issued(self):
        self.register()
        self.register('S2')
        issue = self.load()
        original = self.call('bench', '/brush', query={'brush': 'P'})
        error = self.call('bench', '/load', 409, fields={'brush': 'P', 'session': 'S2', 'glaze': 'blue'})
        self.assertEqual('brush_unavailable', error['error'])
        self.assertEqual(original, self.call('bench', '/brush', query={'brush': 'P'}))
        self.assertEqual(issue, self.call('bench', '/issue', query={'issue': issue['issue']}))
        self.assertEqual((1, 1), (self.count('fills'), self.count('issues')))

    def test_unknown_target(self):
        response = self.call('teaching', '/release', 422, form_body=True,
                             fields={'revision': 'D1', 'glaze': 'red', 'targets': '4'})
        self.assertEqual('invalid_targets', response['error'])
        self.assertEqual(0, self.count('releases'))

    def test_target_membership(self):
        self.call('teaching', '/revision', 201, fields={'panel': 'Tile-A', 'revision': 'D2', 'title': '局部试片',
                                                      'cells': [1, 2, 3], 'eligible': [3, 1]})
        error = self.call('teaching', '/release', 422, fields={'revision': 'D2', 'glaze': 'red', 'targets': [2]})
        self.assertEqual('invalid_targets', error['error'])
        self.assertEqual(0, self.count('releases'))
        self.assertEqual([1, 3], self.release([3, 1], revision='D2')['targets'])

    def test_empty_duplicate_and_noninteger_targets(self):
        for targets in ([], [1, 1], [True], ['1'], [1.0], [0]):
            with self.subTest(targets=targets):
                self.call('teaching', '/release', 422, fields={'revision': 'D1', 'glaze': 'red', 'targets': targets})
        self.call('teaching', '/release', 422, fields={'revision': 'D1', 'glaze': 'red', 'targets': '1,,2'}, page=True)
        self.assertEqual(0, self.count('releases'))

    def test_wrong_glaze(self):
        release = self.release()
        self.register()
        issue = self.load(glaze='blue')
        fields = self.open_fields(release, issue)
        self.assertEqual('glaze_mismatch', self.call('teaching', '/open', 409, fields=fields)['error'])
        page = self.call('teaching', '/open', 409, fields=fields, page=True)
        self.assertIn('实际装填釉种与冻结作业不符', page)
        station = self.call('teaching', '/session', query={'session': 'S1'})
        self.assertEqual(('pending', None, None), (station['state'], station['release'], station['issue']))
        self.assertNotIn('action="/apply"', self.call('teaching', '/workbench', query={'session': 'S1'}, page=True))

    def test_foreign_issue(self):
        release = self.release()
        self.register()
        self.register('S2')
        issue = self.load('S2')
        error = self.call('teaching', '/open', 409, fields=self.open_fields(release, issue))
        self.assertEqual('issue_mismatch', error['error'])
        station = self.call('teaching', '/session', query={'session': 'S1'})
        self.assertEqual(('pending', None), (station['state'], station['brush']))
