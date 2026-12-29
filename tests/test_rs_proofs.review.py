"""FEAT-024 phase 16 review. Merges on different tips and exactly what a review can accept."""
import json
from pathlib import Path
import runpy
import subprocess as sp
import sys
import time
import unittest

import test_rs_proofs as p
from test_rs_proofs import FEATURE, MANIFEST, PROOF, SAID, Compare, Stories, document, file, git, keep, oid, project, wrapper


def setUpModule():
    p.build()


def history(w, *, total=True, remote=False, gate=True, extra=None):
    """The first merge loses files, the second takes the last patch intact."""
    root = w / 'project'
    if not gate:
        document(root / MANIFEST, dict(proofs=dict(review=False)))
        git(w, 'commit', '-qam', 'review off')
    s = Stories(w)
    other = s.add(s.root, file('other', b'other'))
    initial = file('p', b'p')
    work = s.add(s.root, initial + file('q', b'q'))
    end = file('last', b'end')
    review = s.add(work, end)
    merge = s.add(s.root, b'' if total else initial, work)
    main = s.add(merge, end, review)
    if extra in ('revision', 'branch'):
        main = s.add(main, b'', other)
    ids = s.load()
    git(w, 'branch', '-D', 'scratch')
    git(w, 'branch', 'feat/one', ids[review])
    if remote:
        git(w, 'update-ref', 'refs/remotes/origin/main', ids[main])
    else:
        git(w, 'reset', '--hard', ids[main])
    branch, seen = 'feat/one', ids[review]
    if extra == 'unmerged':
        git(w, 'branch', 'other/one', ids[other])
    if extra == 'revision':
        branch, seen = 'deleted', ids[other]
    if extra == 'branch':
        branch = 'topic'
        git(w, 'branch', branch, ids[other])
    document(root / PROOF, dict(format_version=1, feature_id='F-1', since=s.root, review=dict(
        SAID, branch=branch, revision=seen, code=p.proof_code.code(root, seen))))
    keep(w)
    return ids[main]


class Corrections(Compare):
    def refused(self, w, named, why):
        path = w / 'project' / PROOF
        before = path.read_bytes()
        self.error(w, why, 'review', **SAID, named=named)
        self.assertEqual(path.read_bytes(), before)

    def test_r2_fetched(self):
        for total in (False, True):
            with self.subTest(total=total), project('normal') as w:
                tip = history(w, total=total, remote=True)
                self.refused(w, 'main', 'git pull --ff-only')
                self.refused(w, oid(w, 'main'), 'origin/main')
                missing, closed = self.answer(w, 'judge', full=True)
                self.assertIsNone(closed)
                self.assertIn('--revision origin/main`', missing[0])
                self.assertNotIn('--revision main`', ''.join(missing))
                result = self.answer(w, 'review', **SAID, named='origin/main')
                self.assertEqual(result['revision'], tip)
                self.assertEqual(result['left_out'], ['p', 'q'] if total else ['q'])
                self.assertIsNone(self.answer(w, 'judge', full=True)[1])
                keep(w, 'origin/main')
                self.assertEqual(self.answer(w, 'judge', full=True)[0], [])

    def test_r2_stale_record(self):
        with project('normal') as w:
            history(w, remote=True)
            root = w / 'project'
            record = json.loads((root / PROOF).read_bytes())
            commit = oid(w, 'main')
            record['review'].update(branch='main', revision=commit, left_out=['p', 'q'],
                                    code=p.proof_code.code(root, commit))
            document(root / PROOF, record)
            missing, closed = self.answer(w, 'judge', full=True)
            self.assertIsNone(closed)
            self.assertIn('--revision origin/main`', missing[0])

    def test_r2_both_merges(self):
        # Local main already contains one loss. Only the server has seen both.
        with project('normal') as w:
            s = Stories(w)
            a = s.add(s.root, file('a', b'a'))
            b = s.add(a, file('b', b'b'))
            topic = s.add(b, file('last', b'end'))
            local = s.add(s.root, b'', a)
            remote = s.add(s.add(local, b'', b), file('last', b'end'), topic)
            ids = s.load()
            git(w, 'branch', 'feat/one', ids[topic])
            git(w, 'reset', '--hard', ids[local])
            git(w, 'update-ref', 'refs/remotes/origin/main', ids[remote])
            document(w / 'project' / PROOF, dict(format_version=1, feature_id='F-1', since=s.root))
            self.refused(w, 'main', 'git pull --ff-only')
            self.assertEqual(self.answer(w, 'review', **SAID, named='origin/main')['left_out'], ['a', 'b'])

    def test_r2_gate_off(self):
        for total in (False, True):
            with self.subTest(total=total), project('normal') as w:
                tip = history(w, total=total, gate=False)
                missing, closed = self.answer(w, 'judge', full=True)
                self.assertIsNone(closed)
                self.assertIn('--revision main`', missing[0])
                self.answer(w, 'review', **dict(SAID, decision='changes_requested'), named='main')
                self.assertIsNone(self.answer(w, 'judge', full=True)[1])
                self.answer(w, 'review', **SAID, named='main')
                for named in (None, 'main'):
                    why, closed = self.answer(w, 'judge', full=True, named=named)
                    self.assertEqual(why, [])
                    self.assertEqual(closed['merged']['commit'], tip)
                    self.assertIn('review', closed['off'])

    def test_r2_main_alias(self):
        for name in ('refs/heads/main', None):
            with self.subTest(name=name), project('normal') as w:
                tip = history(w)
                result = self.answer(w, 'review', **SAID, named=name or tip)
                self.assertEqual(result['revision'], tip)
                self.assertEqual(result['left_out'], ['p', 'q'])
                self.assertEqual(self.answer(w, 'judge', full=True)[0], [])

    def test_r2_gate_target(self):
        # A main review covers the omission only. It cannot replace different
        # work explicitly selected when review is optional.
        with project('normal') as w:
            history(w, gate=False)
            self.answer(w, 'review', **SAID, named='main')
            missing, closed = self.answer(w, 'judge', full=True, named='absent')
            self.assertIsNone(closed)
            self.assertIn('absent', missing[0])
            git(w, 'add', PROOF)
            git(w, 'commit', '-qm', 'record the review on main')
            why, closed = self.answer(w, 'judge', full=True, named='main')
            self.assertEqual(why, [])
            self.assertEqual(closed['merged']['commit'], oid(w, 'main'))
            git(w, 'switch', '-qc', 'other')
            p.put(w / 'project/new', b'other work')
            git(w, 'add', 'new')
            git(w, 'commit', '-qm', 'more work')
            keep(w, 'other')
            missing, closed = self.answer(w, 'judge', full=True, named='other')
            self.assertIsNone(closed)
            self.assertIn('has not received', missing[0])

    def test_r2_brief(self):
        with project('normal') as w:
            history(w, total=False)
            advice = self.answer(w, 'to_finish', full=True, ticked=True)
            self.assertIn('q', advice)

    def test_r2_unborn(self):
        with project('no-git') as w:
            git(w, 'init', '-q', '--template=', '-b', 'main')
            self.twin(w, 'start', dict(FEATURE, status='spec_ready', proofs=None))
            self.assertIsNone(json.loads((w / 'project' / PROOF).read_bytes())['since'])

    def test_r2_words(self):
        with project('normal') as w:
            self.answer(w, 'start', dict(FEATURE, status='spec_ready', proofs=None))
            self.assertIsNone(self.answer(w, 'judge', named='gone')[1])
            history(w)
            self.assertEqual(self.answer(w, 'review', **SAID, named='main')['left_out'], ['p', 'q'])

    def test_r4_words(self):
        with project('normal') as w:
            history(w, gate=False)
            env = wrapper(w, '''
case "$*" in *for-each-ref*)
    echo "broken is not a branch or a commit of this repository" >&2
    exit 97 ;;
esac''')
            self.error(w, 'for-each-ref', 'judge', env=env)

    def test_r2_all_files(self):
        with project('normal') as w:
            history(w)
            self.assertEqual(self.answer(w, 'review', **SAID, named='main')['left_out'], ['p', 'q'])

    def test_r2_unmerged(self):
        with project('normal') as w:
            history(w, extra='unmerged')
            self.refused(w, 'main', 'merge')

    def test_r2_revision(self):
        with project('normal') as w:
            history(w, extra='revision')
            self.assertEqual(self.answer(w, 'review', **SAID, named='main')['left_out'], ['other', 'p', 'q'])

    def test_r2_branch(self):
        with project('normal') as w:
            history(w, extra='branch')
            self.assertEqual(self.answer(w, 'review', **SAID, named='main')['left_out'], ['other', 'p', 'q'])

    def test_r2_r7_changed(self):
        with project('normal') as w:
            history(w)
            env = wrapper(w, f'case "$*" in *ls-tree*) echo another > {PROOF} ;; esac')
            self.error(w, 'changed since it was read', 'review', **SAID, named='main', env=env)
            self.assertEqual((w / 'project' / PROOF).read_bytes(), b'another\n')

    def test_r2_not_main(self):
        with project('normal') as w:
            tip = history(w)
            self.refused(w, 'feat/one', 'merge')
            # Even a commit that covers the loss may no longer be a main tip.
            git(w, 'commit', '--allow-empty', '-qm', 'main moved')
            self.refused(w, tip, 'merge')

    def test_r2_earlier_part(self):
        with project('normal') as w:
            s = Stories(w)
            patch = file('topic', b'one')
            part = s.add(s.root, patch)
            review = s.add(part, file('second', b'two'))
            tip = s.add(s.root, patch, part)
            for i in range(600):
                other = file('x', str(i).encode())
                side = s.add(s.root, other)
                edit = s.add(tip, file('topic', str(i).encode()))
                tip = s.add(edit, other, side)
            ids = s.load()
            p.advance(w, ids[tip])
            env = wrapper(w, 'echo x >> "$HOME/n"')
            before = time.monotonic()
            run = sp.run([p.DRIVER, *p.argv('loss', id=ids[review], since=s.root)], cwd=w / 'project',
                         env=dict(p.observe.environment(w), **env), capture_output=True, timeout=180, check=True)
            calls = len((w / 'home/n').read_bytes().splitlines())
            print(f'600 merges after earlier part, {calls} calls in {time.monotonic()-before:.3f}s', flush=True)
            self.assertEqual(json.loads(run.stdout), [])
            self.assertLess(calls, 60)


if __name__ == '__main__':
    if sys.argv[1:] == ['--mutations']:
        runner = Path(__file__).with_suffix('').with_suffix('.mutations.py')
        runpy.run_path(str(runner))['mutations'](Corrections)
    else:
        unittest.main()
