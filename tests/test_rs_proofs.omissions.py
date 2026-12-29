"""FEAT-024 R2, R7. What the reviewer saw and which losses the review covers."""
import json
from pathlib import Path
import runpy
import sys
import unittest

import test_rs_proofs as p
from test_rs_proofs import PROOF, SAID, Compare, Stories, document, file, git, keep, project

BASE = Path(__file__).with_suffix('')
history = runpy.run_path(str(BASE.with_suffix('.review.py')))['history']


def setUpModule():
    p.build()


def read(w):
    return json.loads((w / 'project' / PROOF).read_bytes())


def setup(w, s, work, tip, *, seen=None, remote=None):
    ids = s.load()
    git(w, 'branch', '-D', 'scratch')
    git(w, 'branch', 'feat/one', ids[work])
    git(w, 'reset', '--hard', ids[tip])
    if remote:
        git(w, 'update-ref', 'refs/remotes/origin/main', ids[remote])
    record = dict(format_version=1, feature_id='F-1', since=s.root)
    if seen:
        record['review'] = dict(SAID, revision=ids[seen], branch='deleted',
                                code=p.proof_code.code(w / 'project', ids[seen]))
    document(w / 'project' / PROOF, record)
    keep(w)
    return ids


class Omissions(Compare):
    def accept(self, w, paths, **options):
        result = self.answer(w, 'review', **dict(SAID, named='main', **options))
        self.assertEqual(result.get('left_out'), paths)
        self.assertEqual(read(w)['review'].get('left_out'), paths)

    def lacks(self, w, paths, **options):
        missing, closed = self.answer(w, 'judge', full=True, **options)
        self.assertIsNone(closed)
        self.assertIn('Files left out (' + ', '.join(paths) + ')', missing[0])
        self.assertIn('--revision main`', missing[0])

    def test_r2_push(self):
        with project('normal') as w:
            s = Stories(w)
            a, b = file('p', b'p'), file('q', b'q')
            item = file('item', b'kept')
            work = s.add(s.root, a + b + item)
            remote = s.add(s.root, b + item, work)
            local = s.add(s.root, a + item, work)
            tip = s.add(local, b'D p\n', remote)
            ids = setup(w, s, work, tip, remote=remote)
            self.accept(w, ['p'])
            self.assertFalse(self.answer(w, 'judge', full=True)[0])
            git(w, 'update-ref', 'refs/remotes/origin/main', ids[tip])
            self.lacks(w, ['p', 'q'])
            self.accept(w, ['p', 'q'])
            self.assertFalse(self.answer(w, 'judge', full=True)[0])

    def test_r2_names(self):
        with project('normal') as w:
            history(w)
            self.accept(w, ['p', 'q'])
            record = read(w)
            for paths in (['zzz'], [], None):
                with self.subTest(paths=paths):
                    record['review']['left_out'] = paths
                    document(w / 'project' / PROOF, record)
                    self.lacks(w, ['p', 'q'])
            self.accept(w, ['p', 'q'])
            self.assertFalse(self.answer(w, 'judge', full=True)[0])

    def test_r2_deleted(self):
        with project('normal') as w:
            history(w)
            self.accept(w, ['p', 'q'])
            git(w, 'branch', '-D', 'feat/one')
            self.accept(w, ['p', 'q'])
            for path, left in [('p', ['q']), ('q', None)]:
                p.put(w / 'project' / path, path.encode())
                git(w, 'add', path)
                git(w, 'commit', '-qm', 'restore ' + path)
                self.accept(w, left)

    def test_r2_topic(self):
        with project('normal') as w:
            s = Stories(w)
            mine = file('new', b'work') + file('a.txt', b'feature')
            work = s.add(s.root, mine)
            theirs = file('a.txt', b'theirs')
            main = s.add(s.root, theirs)
            topic = s.add(work, theirs + b'D new\n', main)
            setup(w, s, topic, main)
            result = self.twin(w, 'review', **SAID, named='main')
            self.assertEqual(result.get('left_out'), ['a.txt', 'new'])
            self.assertEqual(self.answer(w, 'judge', full=True)[0], [])
            git(w, 'merge', '--ff-only', 'feat/one')
            # The hand resolution itself now needs a receipt for its reviewed code.
            self.accept(w, ['a.txt', 'new'])
            self.assertEqual(self.answer(w, 'judge', full=True)[0], [])

    def test_r2_notice(self):
        # A topic notice cannot authorize a subsequent main-line loss of the same path.
        with project('normal') as w:
            s = Stories(w)
            q = file('q', b'q')
            work = s.add(s.root, q)
            theirs = file('theirs', b'theirs')
            main = s.add(s.root, theirs)
            topic = s.add(work, theirs + b'D q\n', main)
            kept = file('p', b'kept')
            other = s.add(main, q + kept)
            tip = s.add(main, kept, other)
            ids = setup(w, s, topic, main)
            self.accept(w, ['q'])
            git(w, 'branch', 'other/one', ids[other])
            git(w, 'reset', '--hard', ids[tip])
            self.lacks(w, ['q'])
            self.accept(w, ['q'])
            keep(w)
            self.assertEqual(self.answer(w, 'judge', full=True)[0], [])

    def test_r2_waived(self):
        with project('normal') as w:
            history(w, gate=False)
            self.accept(w, ['p', 'q'], decision='waived', reason='owner')
            self.assertEqual(self.answer(w, 'judge', full=True)[0], [])

    def test_r2_gone(self):
        with project('normal') as w:
            history(w, gate=False)
            self.accept(w, ['p', 'q'])
            # This clone has the loss and the record, but lacks the accepted revision.
            record = read(w)
            record['review']['revision'] = 'a' * 40
            document(w / 'project' / PROOF, record)
            self.lacks(w, ['p', 'q'])
            self.lacks(w, ['p', 'q'], named='main')
            self.accept(w, ['p', 'q'])
            self.assertEqual(self.answer(w, 'judge', full=True)[0], [])

    def test_r2_deleted_gate_off(self):
        with project('normal') as w:
            tip = history(w, gate=False)
            self.accept(w, ['p', 'q'])
            git(w, 'branch', '-D', 'feat/one')
            missing, closed = self.twin(w, 'judge', full=True)
            self.assertIsNone(closed)
            self.assertIn('no branch has the name of one', missing[0])
            self.assertEqual(self.twin(w, 'judge', full=True, named='main')[1]['merged']['commit'], tip)

    def test_r2_branch(self):
        for gate in (False, True):
            with self.subTest(gate=gate), project('normal') as w:
                history(w, gate=gate)
                self.accept(w, ['p', 'q'])
                bad = read(w)
                bad['review']['branch'] = 'feat/one'
                document(w / 'project' / PROOF, bad)
                self.lacks(w, ['p', 'q'])

    def test_r2_ancestor(self):
        # Both tips contain the same loss. An approval of the later one
        # cannot certify the earlier code explicitly selected for closure.
        with project('normal') as w:
            accepted = history(w, gate=False)
            git(w, 'update-ref', 'refs/remotes/origin/main', accepted)
            p.put(w / 'project/new', b'after')
            git(w, 'add', 'new')
            git(w, 'commit', '-qm', 'after')
            self.accept(w, ['p', 'q'])
            self.lacks(w, ['p', 'q'], named='origin/main')

    def test_r2_incomparable(self):
        with project('normal') as w:
            s = Stories(w)
            q = file('q', b'q')
            a = s.add(s.root, file('p', b'base'))
            b = s.add(s.root, q)
            review = s.add(a, q, b)
            # A second join has the same two independent parts. Merging
            # that join into a line with only a drops a later edit of p.
            both = s.add(a, q, b)
            side = s.add(both, file('p', b'later'))
            onto = s.add(a, file('p', b'other'))
            tip = s.add(onto, q, side)
            ids = s.load()
            p.advance(w, ids[tip])
            self.assertEqual(self.answer(w, 'loss', id=ids[review], since=s.root), ['p'])

    def test_r2_delivered(self):
        with project('normal') as w:
            s = Stories(w)
            patch = file('old', b'work')
            seen = s.add(s.root, patch)
            squash = s.add(s.root, patch)
            later = s.add(squash, b'D old\n')
            work = s.add(s.root, file('q', b'lost') + file('p', b'p'))
            tip = s.add(later, file('p', b'p'), work)
            setup(w, s, work, tip, seen=seen)
            self.accept(w, ['q'])

    def test_r2_total(self):
        with project('normal') as w:
            s = Stories(w)
            work = s.add(s.root, file('q', b'lost'))
            tip = s.add(s.root, b'', work)
            setup(w, s, work, tip)
            self.accept(w, ['q'])
            self.assertFalse(self.answer(w, 'judge', full=True)[0])
            git(w, 'branch', '-D', 'feat/one')
            self.accept(w, ['q'])


if __name__ == '__main__':
    if sys.argv[1:] == ['--mutations']:
        runpy.run_path(str(BASE.with_suffix('.mutations.py')))['mutations'](omissions=Omissions)
    else:
        unittest.main()
