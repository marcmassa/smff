"""FEAT-024 T27/T28. Compare both the values and the Git objects left by a receipt."""
import json
import os
from pathlib import Path
import random
import shutil
from statistics import median
import time
import subprocess as sp
import sys
import unittest
from unittest.mock import patch

import rs_probe
from twins import observe, projects
from twins.seed import git, put

import proof_code as py

ROOT = rs_probe.ROOT
SEED = 24142728


def build():
    work, env = rs_probe._workspace()
    if sys.platform == 'darwin':
        env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    env.update(CARGO_PROFILE_DEV_DEBUG='0', CARGO_INCREMENTAL='0')
    rs = work / 'rs'
    shutil.copytree(ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
    folder = rs / 'proofs/examples'
    folder.mkdir(exist_ok=True)
    shutil.copyfile(Path(__file__).with_suffix('.rs'), folder / 'code.rs')
    done = rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'proofs', '--example', 'code',
                           env=env, check=False, timeout=100)
    if done.returncode:
        raise AssertionError(done.stderr.decode())
    return str(rs / 'target/debug/examples/code')


def setUpModule():
    global DRIVER
    DRIVER = build()


def oid(world, ref='feat/one'):
    return git(world, 'rev-parse', ref).decode().strip()


def rust(world, *args, folder='.', **env):
    return sp.run([DRIVER, *args], env=dict(observe.environment(world), **env),
                  cwd=world / 'project' / folder, capture_output=True, timeout=8)


class Stories:
    """One fast-import. Only main moves between questions. The private commits
    have independent bases, parent order, author identities, modes and contents."""
    def __init__(self, world):
        self.world = world
        self.root = oid(world, 'HEAD')
        self.data = bytearray()
        self.last = 0

    def add(self, parent, changes=b'', other=None, key=None):
        self.last += 1
        n = self.last
        author = key or n
        title = f'patch {author}\1!'
        self.data.extend(f'commit refs/heads/scratch\nmark :{n}\nauthor A <a@b> {1700000000+author} +0000\n'
                         f'committer Z <z@b> {1700000000+n} +0000\ndata {len(title)}\n{title}\nfrom {parent}\n'.encode())
        if other:
            self.data.extend(f'merge {other}\n'.encode())
        self.data.extend(changes + b'\n')
        return f':{n}'

    def load(self):
        marks = self.world / 'marks'
        git(self.world, 'fast-import', '--quiet', '--export-marks=../marks', data=self.data + b'done\n')
        return dict(line.split() for line in marks.read_text().splitlines())


def file(name, body, mode='100644'):
    return f'M {mode} inline {name}\ndata {len(body)}\n'.encode() + body + b'\n'


def sample(s, rng, i):
    mode, body = rng.choice([('100644', b'\x00binary'), ('120000', b'target'), ('100755', b'plain\n'),
                             ('100644', b'windows\r\n'), ('160000', b''), ('100644', b'go\n')])
    name = rng.choice(['path', 'nested/a', 'specs/templates/tasks.md', '"line\\nname"', '"raw\\377"'])
    base = s.add(s.root, file(name, b'plain\n') + file('base', str(i).encode()))
    work = file(name, body, mode) if mode != '160000' else f'M 160000 {s.root} {name}\n'.encode()
    first = s.add(base, work)
    extra = file(rng.choice(['x', 'progress/a', 'feature_list.json', 'a.txt']), rng.randbytes(10))
    seen = s.add(first, extra)
    conflict = rng.randrange(5) == 0
    side = s.add(base, file(name if conflict else 'other', b'a colleague\n'))
    how = rng.choice(['merge', 'merge', 'reverse', 'squash', 'picks', 'partial', 'ff', 'extra', 'ours'])
    if how == 'ff':
        tip = seen
    elif how == 'reverse':
        tip = s.add(seen, b'' if conflict else file('other', b'a colleague\n'), side)
    elif how in ('picks', 'partial'):
        start = s.add(side, work, key=int(first[1:]))
        if rng.randrange(2):
            start = s.add(start, file(rng.choice(['progress/later', 'interrupted']), b'another'))
        tip = s.add(start, extra, key=int(seen[1:])) if how == 'picks' else start
    else:
        changes = b'' if how == 'ours' else work + extra
        if how == 'extra':
            changes += file('unreviewed', b'new')
        tip = s.add(side, changes, None if how == 'squash' else seen)
    last = tip
    for _ in range(rng.randrange(4)):
        last = s.add(last, file(rng.choice(['life', 'a.txt', name, 'progress/later']), rng.randbytes(3)))
    return seen, side, tip, last, (how, mode, conflict)


class Compare(unittest.TestCase):
    def answer(self, w, *args, **kw):
        done = rust(w, *args, **kw)
        self.assertEqual((done.returncode, done.stderr), (0, b''), args)
        return json.loads(done.stdout)

    def error(self, w, why, *args, **kw):
        done = rust(w, *args, **kw)
        self.assertEqual((done.returncode, done.stdout), (2, b''), args)
        self.assertIn(why, done.stderr.decode(), args)

    def same(self, w, op, *args, folder='.', **env):
        root = w / 'project' / folder
        with patch.dict(os.environ, dict(observe.environment(w), **env), clear=True):
            if op == 'line':
                expected = py.line_from(root, py.received(root, *args))
            elif op == 'listed':
                expected = py.listed(args)
            else:
                fn = getattr(py, '_' + op if op == 'tips' else op)
                try:
                    expected = fn(root, *args)
                except (ValueError, OSError) as exc:
                    done = rust(w, op, *args, folder=folder, **env)
                    self.assertEqual((done.returncode, done.stderr.decode()), (2, str(exc) + '\n'))
                    return
        actual = self.answer(w, op, *args, folder=folder, **env)
        self.assertEqual(actual, rs_probe.plain(expected), (op, args))
        return actual

    def histories(self, start, end):
        rng = random.Random(SEED)
        with projects.temporary('normal') as w:
            s = Stories(w)
            trials = [sample(s, rng, i) for i in range(240)]
            marks = s.load()
            accepted = set()
            for i, (seen, side, tip, last, kind) in enumerate(trials[start:end], start):
                with self.subTest(seed=SEED, index=i, kind=kind):
                    if i % 2:
                        git(w, 'update-ref', 'refs/heads/main', marks[last])
                        got = self.same(w, 'received', marks[seen], HARNESS_MAIN_BRANCH='main')
                        accepted.add(bool(got))
                    else:
                        self.same(w, 'joined', marks[tip], marks[side], marks[seen])
            self.assertEqual(accepted, {False, True})


def commit(w, title, tree, *parents):
    args = [arg for parent in parents for arg in ('-p', parent)]
    return git(w, 'commit-tree', tree, *args, '-m', title).decode().strip()


def advance(w, tip):
    git(w, 'update-ref', 'refs/heads/main', tip)


class Review(Compare):
    def test_r2_r4_filter_failure(self):
        with projects.temporary('runs') as w:
            git(w, 'config', 'filter.test.clean', 'echo "fatal: clean" >&2; exit 1')
            put(w / 'project/a.txt', b'A\n')
            self.assertEqual(self.same(w, 'waiting'), [])
            put(w / 'project/a.txt', b'new\n')
            self.assertEqual(self.same(w, 'waiting'), ['a.txt'])
            git(w, 'config', 'filter.test.required', 'true')
            self.error(w, 'clean', 'waiting')

    def test_r4_attributes(self):
        with projects.temporary('normal') as w:
            attrs = w / 'project/.git/info/attributes'
            put(attrs, b'a.txt text\n')
            attrs.chmod(0)
            try:
                for locale in ('de_DE.UTF-8', 'C'):
                    with self.subTest(locale=locale):
                        self.error(w, 'attributes', 'waiting', LC_ALL=locale)
            finally:
                attrs.chmod(0o600)

    def test_r4_broken_ref(self):
        with projects.temporary('normal') as w:
            put(w / 'project/.git/refs/heads/broken', b'invalid\n')
            for locale in ('de_DE.UTF-8', 'C'):
                with self.subTest(locale=locale):
                    self.error(w, 'refs/heads/broken', 'main_line', LC_ALL=locale)

    def test_r4_diagnostic_locale(self):
        with projects.temporary('runs') as w:
            # The list must still come from the filter in the original environment.
            git(w, 'config', 'filter.test.clean', 'echo note >&2; if [ "$LC_ALL" = C ]; then cat; else tr a-z A-Z; fi')
            self.assertEqual(self.same(w, 'waiting', LC_ALL='de_DE.UTF-8'), [])
            put(w / 'git', f'''#!/bin/sh
case "$*" in *for-each-ref*)
    if [ "$LC_ALL" = C ]; then kill -KILL $$; fi
    echo Warnung >&2 ;;
esac
exec "{shutil.which("git")}" "$@"
'''.encode(), True)
            self.error(w, 'killed by signal 9', 'main_line', PATH=str(w) + os.pathsep + os.environ['PATH'], LC_ALL='de_DE.UTF-8')

    def test_r3_reflog_gap(self):
        with projects.temporary('merged') as w:
            seen, brought, side = oid(w), oid(w, 'main'), oid(w, 'main^')
            tip = commit(w, 'later', 'main^{tree}', brought, side)
            advance(w, side)
            advance(w, tip)
            self.assertEqual(self.same(w, 'received', seen)['commit'], tip)

    def test_r3_reflog_signature(self):
        with projects.temporary('merged') as w:
            seen, brought = oid(w), oid(w, 'main')
            tip = commit(w, 'later', 'main^{tree}', brought, 'main^')
            raw = git(w, 'cat-file', 'commit', tip)
            signature = b'\ngpgsig -----BEGIN PGP SIGNATURE-----\n abc\n -----END PGP SIGNATURE-----\n\n'
            signed = git(w, 'hash-object', '-t', 'commit', '-w', '--stdin', data=raw.replace(b'\n\n', signature, 1))
            advance(w, signed.decode().strip())
            git(w, 'config', 'log.showSignature', 'true')
            git(w, 'config', 'gpg.program', str(w / 'missing'))
            self.assertEqual(self.answer(w, 'received', seen)['commit'], brought)

    def test_r3_revision_paths(self):
        with projects.temporary('merged') as w:
            seen, brought = oid(w), oid(w, 'main')
            advance(w, commit(w, 'later', 'main^{tree}', brought, 'main^'))
            got = self.same(w, 'received', seen)
            changes = self.same(w, 'changed', 'main', 'feat/one')
            for name in ('refs/heads/main', 'main'):
                put(w / 'project' / name, b'name')
                git(w, 'add', '--', name)
            with self.subTest(command='reflog'):
                self.assertEqual(self.answer(w, 'received', seen), got)
            with self.subTest(command='diff-tree'):
                self.assertEqual(self.answer(w, 'changed', 'main', 'feat/one'), changes)

    def test_r3_root_before_squash(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            work = s.add(s.root, file('x', b'work'))
            seen = s.load()[work]
            entry = f'100644 blob {oid(w, seen + ":x")}\tx\n'
            tree = git(w, 'mktree', data=entry.encode()).decode().strip()
            orphan = commit(w, 'orphan', tree)
            bridge = commit(w, 'bridge', 'HEAD^{tree}', orphan, s.root)
            squash = commit(w, 'squash', seen + '^{tree}', bridge)
            advance(w, squash)
            self.assertEqual(self.answer(w, 'received', seen)['commit'], squash)

    def test_r3_empty_merge_after_squash(self):
        with projects.temporary('squashed') as w:
            seen, squash = oid(w), oid(w, 'main')
            advance(w, commit(w, 'empty', 'main^{tree}', squash, seen))
            self.assertEqual(self.same(w, 'received', seen)['commit'], squash)

    def test_r3_conflict_outside_project(self):
        with projects.temporary('resolved') as w:
            (w / 'project/app').mkdir()
            args = ('joined', 'main', 'main^', 'feat/one')
            self.assertFalse(self.same(w, *args))
            self.assertTrue(self.same(w, *args, folder='app'))
            # A conflicting file above the project could remove the whole directory.
            (w / 'project/a.txt').unlink()
            (w / 'project/a.txt/sub').mkdir(parents=True)
            self.assertFalse(self.same(w, *args, folder='a.txt/sub'))

    def test_r4_unnamed_conflict(self):
        with projects.temporary('merged') as w:
            tree = oid(w, 'main^{tree}')
            put(w / 'git', f'''#!/bin/sh
case "$*" in *merge-tree*) printf '%s\\000\\000' "{tree}"; exit 1 ;; esac
exec "{shutil.which("git")}" "$@"
'''.encode(), True)
            env = dict(PATH=str(w) + os.pathsep + os.environ['PATH'])
            self.assertFalse(self.same(w, 'joined', 'main', 'main^', 'feat/one', **env))

    def test_r3_relative_log(self):
        with projects.temporary('normal') as w:
            (w / 'project/app').mkdir()
            s = Stories(w)
            work = s.add(s.root, file('app/work', b'new'))
            squash = s.add(s.root, file('app/work', b'new'))
            marks = s.load()
            advance(w, marks[squash])
            self.assertEqual(self.same(w, 'received', marks[work], folder='app')['commit'], marks[squash])

    def test_r3_ignored_submodule(self):
        with projects.temporary('submodule') as w:
            base = oid(w, 'HEAD')
            git(w, 'update-index', '--cacheinfo', f'160000,{base},child')
            tree = git(w, 'write-tree').decode().strip()
            seen = commit(w, 'work', tree, base)
            squash = commit(w, 'squash', tree, base)
            advance(w, squash)
            git(w, 'config', 'submodule.child.ignore', 'all')
            self.assertEqual(self.same(w, 'changed', base, seen), ['child'])
            self.assertEqual(self.same(w, 'received', seen)['commit'], squash)

    def test_r3_octopus_after_fast_forward(self):
        with projects.temporary('fast-forward') as w:
            seen = oid(w)
            first = commit(w, 'first', 'main~2^{tree}', 'main~2')
            second = commit(w, 'second', 'main~2^{tree}', 'main~2')
            tip = commit(w, 'octopus', 'main^{tree}', seen, first, second)
            advance(w, tip)
            self.assertTrue(self.same(w, 'joined', tip, seen, first))
            self.assertIsNone(self.same(w, 'received', seen))

    def test_r3_order_of_bases(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            x, y = file('x', b'x'), file('y', b'y')
            first, second = s.add(s.root, x), s.add(s.root, y)
            main, work = s.add(first, y, second), s.add(second, x, first)
            marks = s.load()
            advance(w, marks[main])
            self.assertEqual(self.same(w, 'left_at', marks[work]), marks[first])


class Histories(Compare):
    def test_r2_r3_random_histories(self):
        self.histories(60, 240)

    def test_r2_thousands_of_commits(self):
        with projects.temporary('normal') as w:
            s = Stories(w)
            seen = s.add(s.root, file('reviewed', b'yes'))
            side = s.add(s.root, file('other', b'new'))
            brought = tip = s.add(side, file('reviewed', b'yes'), seen)
            for _ in range(4000):
                tip = s.add(tip)
            marks = s.load()
            git(w, 'update-ref', 'refs/heads/main', marks[tip])
            expected = dict(commit=marks[brought], into='main', commits_after_it=4000)
            times = {'python': [], 'rust': []}
            with patch.dict(os.environ, observe.environment(w), clear=True):
                for i in range(4):
                    for key in list(times)[::1 if i % 2 else -1]:
                        start = time.monotonic()
                        if key == 'rust':
                            got = self.answer(w, 'received', marks[seen])
                        else:
                            got = py.received(w / 'project', marks[seen])
                        times[key].append(time.monotonic() - start)
                        self.assertEqual(got, expected)
                self.assertEqual(len(self.same(w, 'line', marks[seen])), 201)
            print('4000 commits, median seconds', {k: round(median(v), 3) for k, v in times.items()})


if __name__ == '__main__':
    unittest.main()
