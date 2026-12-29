"""Report metadata and detail from one panel instance, without HTTP."""
import fcntl
import json
import os
import unittest

from queries import query
from reads import Fixture, panel_files, probe
import panel_documents


class ReportTests(Fixture):
    def setUp(self):
        super().setUp()
        self.log = self.root / '.git/smff'
        self.folder = self.log / 'reports'
        self.folder.mkdir(parents=True)
        self.report = self.folder / '0000000001000-small.md'
        self.report.write_text('---\norder: o-1\norder: ignored\nask: Continue?\n---\nBody\tA\r\n')
        self.answer = self.folder / '0000000001000-small.answer.md'

    def listing(self):
        found = probe('answers', root=str(self.root), home=None, paths=['/data'])
        return json.loads(found['/data'])['projects']

    def expected(self):
        rows = panel_documents.reports(str(self.log), panel_files.Notes())
        for row in rows:
            del row['path']
        return rows

    def test_locked_beyond_fifty(self):
        for i in range(2, 54):
            (self.folder / f'{i * 1000:013}-later.md').write_text('plain')
        with self.report.open('rb') as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            [one] = self.listing()
            self.assertEqual(len(one['reports']), 51)
            self.assertEqual(one['reports'], self.expected())
            self.assertTrue(one['reports'][-1]['waits'])
        [one] = self.listing()
        self.assertEqual(len(one['reports']), 50)

    def test_owner_and_answer(self):
        nested = self.root / 'inner'
        nested.mkdir()
        config = self.home / 'config/smff/panel.json'
        config.parent.mkdir(parents=True)
        config.write_text(json.dumps({'version': 1, 'projects': list(map(str, (self.root, nested)))}))
        (self.folder / '0000000002000-other.md').write_text('no question')
        self.answer.write_bytes(b'---\ntitle: This stays\n---\nYes\x1b\r\n')
        first, second = self.listing()
        self.assertEqual(first['reports'], self.expected())
        self.assertEqual(second['reports'], [])
        row = first['reports'][-1]
        detail, mine, other = query(self.root, 'report', row['id'], nested)
        self.assertEqual((mine, other), ([row['id']], []))
        self.assertEqual(detail, dict(row, text='Body    A\n', answer=panel_documents.answer(str(self.report))))
        self.assertIsNone(query(self.root, 'report', self.report, nested)[0])

    def test_absent_large_escaping_and_pipe(self):
        for kind in ('absent', 'oversize', 'link', 'pipe'):
            self.answer.unlink(missing_ok=True)
            if kind == 'oversize':
                self.answer.write_bytes(b'x' * (panel_documents.REPORT + 1))
            if kind == 'link':
                outside = self.home / 'answer'
                outside.write_text('private')
                self.answer.symlink_to(outside)
            if kind == 'pipe':
                os.mkfifo(self.answer)
            [row] = self.expected()
            detail = query(self.root, 'report', row['id'], self.home)[0]
            self.assertEqual(detail, dict(row, text=panel_documents.report(str(self.report)), answer=None))


if __name__ == '__main__':
    unittest.main()
