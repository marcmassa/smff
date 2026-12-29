"""FEAT-024 R2, R7. Delivery survives later edits. A notice cannot choose the work."""
import json
from pathlib import Path
import runpy
import subprocess as sp
import sys
import time
import unittest

import test_rs_proofs as p
from test_rs_proofs import MANIFEST, PROOF, SAID, Compare, Stories, document, file, git, keep, project, wrapper

BASE = Path(__file__).with_suffix('')
fixtures = runpy.run_path(str(BASE.with_suffix('.omissions.py')))
setup, read = fixtures['setup'], fixtures['read']


def setUpModule():
    p.build()


def optional(w):
    document(w / 'project' / MANIFEST, dict(proofs=dict(review=False)))
    git(w, 'commit', '-qam', 'review off')


def squash(w, change, synced=False, names=False, gate=True, bundled=False):
    if not gate:
        optional(w)
    s = Stories(w)
    theirs = file('other', b'theirs')
    main = s.add(s.root, theirs)
    patch = file('p', b'p') + file('kept', b'k')
    work = s.add(s.root, patch)
    if synced:
        work = s.add(work, theirs, main)
    tip = s.add(main, patch + (file('extra', b'x') if bundled else b''))
    if names:
        lost = s.add(s.root, file('q', b'q'))
        tip = s.add(tip, b'', lost)
    later = s.add(tip, change)
    new = s.add(work, file('new', b'new'))
    ids = setup(w, s, work, tip)
    if names:
        git(w, 'branch', 'other/one', ids[lost])
    return ids[later], ids[new]


class Delivery(Compare):
    def test_r2_rewritten_main(self):
        with project('squashed') as w:
            self.assertEqual(self.twin(w, 'review', **SAID, named='main')['branch'], 'main')
            # The old review still exists, but its squash is no longer on main.
            git(w, 'reset', '--hard', 'main^')
            self.assertIn('feat/one has work that main lacks', self.twin(w, 'review', **SAID, named='main'))

    def test_r2_merges_off(self):
        # With merge checks off, Python compares the topic to its merge base even after an exact squash.
        with project('squashed') as w:
            document(w / 'project' / MANIFEST, dict(proofs=dict(merged=False)))
            git(w, 'commit', '-qam', 'disable merge checks')
            self.assertIn('feat/one has work that main lacks', self.twin(w, 'review', **SAID, named='main'))

    def test_r2_squash(self):
        edit, revert, other = file('p', b'later'), b'D p\n', file('elsewhere', b'else')
        for change, synced, names, gate in [
                *((change, synced, False, True) for change in (edit, revert, other) for synced in (False, True)),
                (edit, False, True, True), (revert, True, True, True), (edit, True, False, False),
                (revert, False, True, False), (edit, True, True, False)]:
            with self.subTest(change=change, synced=synced, names=names, gate=gate), project('normal') as w:
                later, _ = squash(w, change, synced, names, gate)
                result = self.answer(w, 'review', **SAID, named='main')
                self.assertEqual(result.get('left_out'), ['q'] if names else None)
                git(w, 'reset', '--hard', later)
                if not gate and not names:
                    keep(w)
                why, closed = self.answer(w, 'judge', full=True, named=None if gate or names else 'main')
                self.assertEqual(why, [])
                self.assertIsNotNone(closed)

    def test_r2_review_again(self):
        with project('normal') as w:
            later, _ = squash(w, b'D p\n')
            self.answer(w, 'review', **SAID, named='main')
            self.assertEqual(self.answer(w, 'judge', full=True)[0], [])
            git(w, 'reset', '--hard', later)
            self.answer(w, 'review', **SAID, named='main')
            keep(w)
            self.assertEqual(self.answer(w, 'judge', full=True)[0], [])

    def test_r2_new_work(self):
        # Main received the feature with unrelated code in the same commit.
        with project('normal') as w:
            later, new = squash(w, file('p', b'later'), bundled=True)
            self.answer(w, 'review', **SAID, named='main')
            git(w, 'reset', '--hard', later)
            self.assertEqual(self.twin(w, 'judge', full=True)[0], [])
            git(w, 'branch', '-f', 'feat/one', new)
            self.assertIn('has work that main lacks', self.answer(w, 'judge', full=True)[0][0])
            self.error(w, 'has work that main lacks', 'review', **SAID, named='main')

    def test_r2_notice_off(self):
        with project('normal') as w:
            optional(w)
            s = Stories(w)
            mine = file('p', b'p') + file('a.txt', b'feature')
            work = s.add(s.root, mine)
            theirs = file('a.txt', b'theirs')
            main = s.add(s.root, theirs)
            topic = s.add(work, theirs + b'D p\n', main)
            ids = setup(w, s, topic, main)
            self.assertEqual(self.answer(w, 'review', **SAID, named='main')['left_out'], ['a.txt', 'p'])
            git(w, 'merge', '--ff-only', 'feat/one')
            for named in (None, 'main'):
                with self.subTest(named=named):
                    if named:
                        # Explicit selection must not depend on the notice's digest either.
                        proof = read(w)
                        proof['review']['code'] = '0' * 64
                        document(w / 'project' / PROOF, proof)
                    why, closed = self.twin(w, 'judge', full=True, named=named)
                    self.assertEqual(why, [])
                    self.assertEqual(closed['merged']['commit'], ids[topic])

    def test_r2_merged(self):
        for main_loss in (False, True):
            with self.subTest(main_loss=main_loss), project('normal') as w:
                s = Stories(w)
                work = s.add(s.root, b''.join(file(c, c.encode()) for c in 'pqr'))
                theirs = file('other', b'theirs')
                main = s.add(s.root, theirs)
                sync = s.add(work, theirs + b'D q\nD r\n' + (b'' if main_loss else b'D p\n'), main)
                topic = s.add(sync, file('z', b'z'))
                tip = s.add(main, file('z', b'z'), topic)
                squashed = s.add(main, file('z', b'z'))
                ids = setup(w, s, topic, main)
                self.answer(w, 'review', **SAID)
                git(w, 'reset', '--hard', ids[tip])
                result = self.twin(w, 'review', **SAID, named='main')
                self.assertEqual(result.get('left_out'), ['p', 'q', 'r'])
                if not main_loss:
                    # The sync predates a later start. With no available start,
                    # main itself bounds the first-parent walk.
                    for since in (ids[sync], None, 'a' * 40):
                        with self.subTest(since=since):
                            document(w / 'project' / PROOF, dict(read(w), since=since))
                            self.assertNotIn('left_out', self.answer(w, 'review', **SAID, named='main'))
                    # The same tree after a squash leaves the sync outside main's history.
                    git(w, 'reset', '--hard', ids[squashed])
                    for since in (None, 'a' * 40):
                        with self.subTest(squash=True, since=since):
                            document(w / 'project' / PROOF, dict(read(w), since=since))
                            self.assertEqual(self.answer(w, 'review', **SAID, named='main')['left_out'], ['p', 'q', 'r'])

    def test_r2_carried(self):
        with project('normal') as w:
            fixtures['history'](w)
            self.assertEqual(self.answer(w, 'review', **SAID, named='main')['left_out'], ['p', 'q'])
            git(w, 'branch', '-D', 'feat/one')
            git(w, 'reset', '--hard', read(w)['since'])
            p.put(w / 'project/new', b'other line')
            git(w, 'add', 'new')
            git(w, 'commit', '-qm', 'independent main')
            self.assertNotIn('left_out', self.answer(w, 'review', **SAID, named='main'))

    def test_r2_retained(self):
        # The previous review names a deleted topic. It kept r and dropped q.
        with project('normal') as w:
            s = Stories(w)
            side = s.add(s.root, file('q', b'q') + file('r', b'r'))
            theirs = file('other', b'theirs')
            main = s.add(s.root, theirs)
            topic = s.add(side, theirs + b'D q\n', main)
            setup(w, s, topic, main, seen=topic)
            git(w, 'branch', '-D', 'feat/one')
            result = self.twin(w, 'review', **SAID, named='main')
            self.assertEqual(result.get('left_out'), ['q'])

    def test_r2_parents(self):
        with project('normal') as w:
            s = Stories(w)
            q = file('q', b'q')
            side, first = s.add(s.root, q), s.add(s.root, q)
            theirs = file('other', b'theirs')
            main = s.add(s.root, theirs)
            topic = s.add(side, theirs + b'D q\n', f'{first}\nmerge {main}')
            setup(w, s, topic, main)
            result = self.twin(w, 'review', **SAID, named='main')
            self.assertEqual(result.get('left_out'), ['q'])

    def benchmark(self):
        with project('normal') as w:
            s = Stories(w)
            patch = file('p', b'work')
            topic, main = s.add(s.root, patch), s.root
            for i in range(300):
                next_change = file('other', str(i).encode())
                main = s.add(main, next_change)
                topic = s.add(topic, next_change, main)
            setup(w, s, topic, s.add(main, patch))
            env = wrapper(w, 'echo x >> "$HOME/n"')
            before = time.monotonic()
            run = sp.run([p.DRIVER, *p.argv('review', **SAID, named='main')], cwd=w / 'project',
                         env=dict(p.observe.environment(w), **env), capture_output=True, timeout=100, check=True)
            calls = len((w / 'home/n').read_bytes().splitlines())
            print(f'300 main merges, {calls} calls in {time.monotonic()-before:.3f}s', flush=True)
            self.assertNotIn('left_out', json.loads(run.stdout))


if __name__ == '__main__':
    if sys.argv[1:] == ['--mutations']:
        runpy.run_path(str(BASE.with_suffix('.mutations.py')))['mutations'](delivery=Delivery)
    elif sys.argv[1:] == ['--benchmark']:
        p.build()
        Delivery('benchmark').debug()
    else:
        unittest.main()
