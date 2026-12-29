"""FEAT-024 T31/T32. Private Rust caller and the Python implementation, with the same project and lock."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import rs_probe
import twins
from twins import observe, projects, protections
from twins.seed import document, git, put
from test_rs_proofs_code import Stories, advance, file, oid
from test_rs_proofs_places import ROOT, start, store, wrapper
import unseen

import optional
import proof_code
import proof_runs
import proofs
import safe_fs

FEATURE = dict(id='F-1', name='one', status='in_progress', proofs=1)
SAID = dict(decision='approved', reviewer='  Éva\n B ', evidence_ref=' more\t here ')
PROOF = 'progress/proofs/one.json'
MANIFEST = '.agents/agentic.json'
WRITERS = ('start', 'review', 'close')


def build():
    global DRIVER
    work, env = rs_probe._workspace()
    rs = work / 'rs'
    if not rs.exists():
        shutil.copytree(ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
        folder = rs / 'proofs/examples'
        folder.mkdir(exist_ok=True)
        shutil.copyfile(Path(__file__).with_suffix('.rs'), folder / 'feature.rs')
    if sys.platform == 'darwin':
        env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    env.update(CARGO_PROFILE_DEV_DEBUG='0', CARGO_INCREMENTAL='0')
    done = rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'proofs', '--example', 'feature',
                           env=env, check=False, timeout=100)
    if done.returncode:
        raise AssertionError(done.stderr.decode())
    DRIVER = str(rs / 'target/debug/examples/feature')


def setUpModule():
    build()


def setup(root):
    start(root)
    document(root / '.agents/schemas/modules.json', dict(format_version=1, modules=dict(
        factory=dict(purpose='merge', settings=[], commands=[], paths=['.agents/factory']))))
    if (root / '.git').is_dir():
        put(root / '.git/info/exclude', b'/.agents/program/\n/rs/\n/.agents/schemas/\n/.agents/factory\n')


@contextmanager
def project(kind):
    with projects.temporary(kind) as w:
        setup(w / 'project')
        with patch.dict(os.environ, observe.environment(w), clear=True), patch.object(optional, 'ROOT', w / 'project'):
            yield w


def argv(op, feature=FEATURE, **options):
    return [op, json.dumps(dict(feature=feature, **options))]


def oracle(root, op, feature, **options):
    if op in WRITERS:
        with safe_fs.workflow_lock(root):
            return getattr(proofs, op)(root, feature, **options)
    return getattr(proofs, op)(root, feature, **options)


def raw(w, op, feature=FEATURE, env=None, **options):
    return sp.run([DRIVER, *argv(op, feature, **options)], cwd=w / 'project',
                  capture_output=True, timeout=12, env=dict(observe.environment(w), **(env or {})))


def keep(w, ref='main', full=True, **extra):
    root = w / 'project'
    commit = oid(w, ref) if ref else None
    proof_runs._keep(root, proof_code.code(root, commit), dict(commit=commit, full=full, at='now', **extra))


class Compare(unittest.TestCase):
    def answer(self, w, *args, **kw):
        done = raw(w, *args, **kw)
        self.assertEqual((done.returncode, done.stderr), (0, b''), (args, kw))
        return json.loads(done.stdout)

    def error(self, w, contains, *args, **kw):
        done = raw(w, *args, **kw)
        self.assertEqual((done.returncode, done.stdout), (2, b''), args)
        self.assertIn(contains, done.stderr.decode())

    def twin(self, w, op, feature=FEATURE, **options):
        root = w / 'project'
        path = root / PROOF
        def content():
            return path.read_bytes() if path.exists() else None
        before = content()
        try:
            expected = oracle(root, op, feature, **options)
        except ValueError as exc:
            self.error(w, str(exc), op, feature, **options)
            self.assertEqual(content(), before)
            return str(exc)
        written = content()
        if written != before:
            path.unlink() if before is None else path.write_bytes(before)
        actual = self.answer(w, op, feature, **options)
        self.assertEqual(actual, rs_probe.plain(expected), (op, options))
        data = content()
        if op == 'review':
            at = json.loads(data)['review']['at']
            self.assertRegex(at, r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
            written = written.replace(json.loads(written)['review']['at'].encode(), at.encode())
        self.assertEqual(data, written)
        return actual


def cli():
    root = Path('.')
    setup(root)
    optional.ROOT = root
    if sys.argv[2] != 'python':
        os.execv(sys.argv[2], sys.argv[2:])
    try:
        print(json.dumps(oracle(root, sys.argv[3], **json.loads(sys.argv[4]))))
    except ValueError as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)


class Cases(Compare):
    def test_r2_r3_twins(self):
        cases = []
        for kind in ('merged', 'fast-forward', 'squashed', 'rebased', 'resolved', 'review-stale', 'runs', 'crlf',
                     'no-git', 'two-mains', 'branch-worktree', 'lost'):
            args = argv('judge', full=True) if kind in ('merged', 'fast-forward', 'squashed', 'rebased', 'resolved',
                                                         'review-stale') else argv('check_start', approval={'reviewer': 'A'})
            if kind in ('runs', 'crlf', 'no-git', 'branch-worktree'):
                args = argv('start', dict(FEATURE, status='spec_ready', proofs=None))
            if kind == 'lost':
                args = argv('decision')
            case = dict(name=kind, kind='normal', project=kind, args=args)
            if kind == 'two-mains':
                case.update(kind='broken', expected_exit=dict(code=2, reason='Two possible main lines'))
            elif kind in ('resolved', 'review-stale'):
                case.update(kind='hostile')
            cases.append(case)
        prefix = [sys.executable, '-B', str(Path(__file__).resolve()), '--cli']
        twins.check(dict(command='proofs', git=True, cases=cases), python=prefix + ['python'], rust=prefix + [DRIVER])

    def test_r2_received(self):
        with project(protections.TRIALS['received'].project) as w:
            missing, closed = self.twin(w, 'judge', full=True)
            self.assertIsNone(closed)
            self.assertEqual(len(missing), 1)
            self.assertIn('has not received', missing[0])

    def test_r2_lost(self):
        with project(protections.TRIALS['lost'].project) as w:
            missing, closed = self.answer(w, 'judge', full=True)
            self.assertIsNone(closed)
            self.assertEqual(len(missing), 1)
            self.assertIn('left out all the code', missing[0])
            self.assertIn('Files left out (one).', missing[0])
            self.main_review(w, missing, ['one'])

    def main_review(self, w, missing, paths):
        command = ('`./.agents/bootstrap.sh workflow-review --feature-id F-1 --decision approved '
                   '--reviewer "<who>" --evidence-ref "<where they said it>" --revision main`')
        self.assertIn(command, missing[-1])
        result = self.answer(w, 'review', **SAID, named='main')
        self.assertEqual(result['left_out'], paths)
        proof = w / 'project' / PROOF
        self.assertEqual(json.loads(proof.read_bytes())['review']['left_out'], paths)
        reasons, closed = self.answer(w, 'judge', full=True)
        self.assertEqual(reasons, [])
        self.twin(w, 'close', closed=closed)
        self.assertEqual(json.loads(proof.read_bytes())['closed'], closed)

    def test_r2_r4_parents(self):
        with project('normal') as w:
            s = Stories(w)
            patch = file('topic', b'one')
            review = s.add(s.root, patch)
            tip = s.add(s.root, patch, review)
            for i in range(600):
                other = file('x', str(i).encode())
                side = s.add(s.root, other)
                edit = s.add(tip, file('topic', str(i).encode()))
                tip = s.add(edit, other, side)
            ids = s.load()
            advance(w, ids[tip])
            options = dict(id=ids[review], since=s.root)
            began = time.monotonic()
            self.assertEqual(self.answer(w, 'loss', **options), [])
            print(f'600 old branches in {time.monotonic()-began:.3f}s', flush=True)
            env = wrapper(w, '''
case "$*" in *diff-tree*)
    echo x >> "$HOME/n"
    if [ "$(wc -l < "$HOME/n")" -gt 20 ]; then exit 87; fi ;;
esac''')
            self.assertEqual(self.answer(w, 'loss', env=env, **options), [])
            env = wrapper(w, 'case "$*" in *diff-tree*--stdin*) printf "cut"; exit 0 ;; esac')
            self.error(w, 'diff-tree', 'loss', env=env, **options)


    def test_r2_r4_r7_records(self):
        f = dict(FEATURE, proofs=None)
        with project('no-git') as w:
            proof = w / 'project' / PROOF
            self.twin(w, 'check_start', approval=None)
            self.twin(w, 'check_start', approval={'reviewer': '  '})
            self.twin(w, 'check_start', dict(f, sdd=False), approval=None)
            self.twin(w, 'check_start', approval={'reviewer': 'Ana'})
            self.twin(w, 'noted', f)
            self.twin(w, 'judge', f, full=True)
            self.twin(w, 'start', f)
            good = json.loads(proof.read_bytes())
            self.assertIsNone(good['since'])
            self.assertIsNone(self.twin(w, 'decision'))
            for v in [b'[]', b'{', b'null', b'{}', b'{"feature_id":"F-2"}', b'{"format_version":2}',
                      json.dumps(dict(good, review=[])).encode()]:
                put(proof, v)
                for op in ('noted', 'start', 'decision', 'judge', 'close'):
                    self.twin(w, op, **({'full': False} if op == 'judge' else {'closed': {}} if op == 'close' else {}))
            proof.unlink()
            self.assertFalse(self.twin(w, 'noted'))
            self.twin(w, 'close', closed={'x': 'missing'})
            self.twin(w, 'start')
            self.twin(w, 'review', **SAID)
            self.twin(w, 'start', dict(FEATURE, status='blocked'))
            self.assertEqual(self.twin(w, 'decision'), 'approved')
            self.twin(w, 'start', dict(FEATURE, status='done'))
            self.assertIsNone(self.twin(w, 'decision'))


    def test_r2_missing(self):
        with project('branch-worktree') as w:
            self.twin(w, 'start', dict(FEATURE, status='spec_ready'))
            reasons, closed = self.twin(w, 'judge', full=True)
            self.assertIsNone(closed)
            self.assertEqual(len(reasons), 3)
            self.assertIn('nobody has reviewed', reasons[0])
            self.assertIn('has not received', reasons[1])
            self.assertIn('--full --quiet', reasons[2])
            put(w / 'project/.agents/factory', b'')
            keep(w, 'feat/one')
            self.twin(w, 'review', **SAID)
            why, _ = self.twin(w, 'judge', full=True)
            self.assertEqual(len(why), 1)
            self.assertIn('bootstrap.sh integrate feat/one', why[0])
            self.twin(w, 'review', **dict(SAID, decision='changes_requested'))
            store(w).unlink()
            put(w / 'topic/a.txt', b'new')
            self.assertEqual(len(self.twin(w, 'judge', full=False)[0]), 4)
            self.assertIn('not committed', self.twin(w, 'review', **SAID))
            self.assertEqual(self.twin(w, 'decision'), 'changes_requested')

    def test_r2_single(self):
        with project('fast-forward') as w:
            path = w / 'project' / PROOF
            good = json.loads(path.read_bytes())
            for key, why in [('revision', 'nobody'), ('decision', 'asked for changes'), ('gone', 'fetch origin')]:
                change = dict(revision=None) if key == 'revision' else (
                    dict(decision='changes_requested') if key == 'decision' else dict(revision='1' * 40))
                document(path, dict(good, review=dict(good['review'], **change)))
                missing, closed = self.twin(w, 'judge', full=True)
                self.assertIsNone(closed)
                self.assertEqual(len(missing), 1)
                self.assertIn(why, missing[0])
            document(path, good)
            git(w, 'switch', '-q', 'feat/one')
            put(w / 'project/a.txt', b'dirty')
            self.assertEqual(len(self.twin(w, 'judge', full=True)[0]), 1)
            git(w, 'commit', '-qam', 'later')
            self.assertIn('nobody reviewed', self.twin(w, 'judge', full=True)[0][0])
            put(w / 'project/a.txt', b'more')
            self.assertEqual(len(self.twin(w, 'judge', full=True)[0]), 2)

    def test_r2_r5_r6_pass(self):
        with project('merged') as w:
            self.error(w, 'needs the program', 'judge', env=dict(SOURCE='b' * 64))
            store(w).unlink()
            keep(w, 'feat/one')
            missing, _ = self.twin(w, 'judge', full=True)
            self.assertEqual(len(missing), 1)
            self.assertIn('no whole run', missing[0])
            keep(w, full=False)
            self.assertEqual(self.twin(w, 'judge', full=True)[0], missing)
            self.assertFalse(self.twin(w, 'judge', full=False)[1]['checks']['full'])
            for kind in ('future', 'installation'):
                store(w).unlink()
                keep(w, judge=kind)
                self.assertEqual(self.answer(w, 'judge', full=True)[0], missing)
            store(w).unlink()  # Python would count the pass of the wrong kind.
            put(w / 'project/a.txt', b'later')
            git(w, 'commit', '-qam', 'later')
            keep(w)
            closed = self.twin(w, 'judge', full=True)[1]
            self.assertEqual(closed['checks']['commit'], oid(w, 'main'))
            self.assertEqual(closed['merged']['commits_after_it'], 1)

    def test_r2_r7_review(self):
        with project('runs') as w:
            self.twin(w, 'start', dict(FEATURE, status='spec_ready'))
            git(w, 'switch', '-qc', 'feat/one')
            proof = w / 'project' / PROOF
            git(w, 'add', PROOF)
            git(w, 'commit', '-qm', 'records')
            self.assertIn('no other code', self.twin(w, 'review', **SAID))
            self.twin(w, 'review', **SAID, only_records=True)
            for change in (dict(decision='ok'), dict(reviewer='', evidence_ref=' '), dict(decision='waived', reason=' '),
                           dict(named='missing')):
                self.twin(w, 'review', **dict(SAID, **change))
            git(w, 'branch', 'fix/one')
            self.assertIn('more than one', self.twin(w, 'review', **SAID))
            git(w, 'branch', '-D', 'fix/one')
            put(w / 'project/code', b'more')
            git(w, 'add', 'code')
            git(w, 'commit', '-qm', 'work')
            self.assertIn('changes code', self.twin(w, 'review', **SAID, only_records=True))
            self.twin(w, 'review', **SAID)
            original = proof.read_bytes()
            # Change the selected branch during the code digest. Check flock in that same Git call.
            env = wrapper(w, f'''
case "$*" in *ls-tree*)
    "{sys.executable}" -c 'import fcntl
with open("progress/work/.workflow.lock", "r+") as lock:
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: pass
    else: raise SystemExit(4)' || exit 4
    "{shutil.which("git")}" update-ref refs/heads/feat/one {oid(w, "main")} || exit 3 ;;
esac''')
            self.error(w, 'branch moved', 'review', env=env, **SAID)
            self.assertEqual(proof.read_bytes(), original)

    def test_r2_files(self):
        with project('no-git') as w:
            self.twin(w, 'start')
            self.twin(w, 'review', named='other', **SAID)
            self.twin(w, 'review', only_records=True, **SAID)
            self.twin(w, 'review', **SAID)
            put(w / 'project/a.txt', b'new code')
            self.assertEqual(len(self.twin(w, 'judge', full=False)[0]), 2)
            keep(w, None)
            missing, closed = self.twin(w, 'judge', full=True)
            self.assertIsNone(closed)
            self.assertEqual(len(missing), 1)
            self.assertIn('not those that were reviewed', missing[0])
            self.twin(w, 'review', **SAID)
            self.assertEqual(self.twin(w, 'judge', full=True)[0], [])

    def test_r4_unseen(self):
        with tempfile.TemporaryDirectory() as d:
            cases = []
            for name in ('bad', 'good'):
                root = Path(d) / name
                start(root)
                document(root / MANIFEST, {})
                put(root / 'code', b'source')
                digest = proof_code.code(root)
                document(root / PROOF, dict(format_version=1, feature_id='F-1', since=None,
                         review=dict(SAID, code=digest if name == 'good' else 'old')))
                document(root / '.harness/checks.json', {digest: dict(commit=None, full=True)})
                cases.append(dict(project=root))
            cases[0].update(decides=PROOF, expected_exit=dict(code=2))
            self.assertEqual(unseen.check([DRIVER, *argv('require', full=True)], cases), 48)

    def test_r4_errors(self):
        with project('merged') as w:
            proof = w / 'project' / PROOF
            before = proof.read_bytes()
            for query in ('worktree list', 'ls-tree', 'merge-tree', 'rev-list'):
                env = wrapper(w, f'case "$*" in *"{query}"*) kill -9 $$ ;; esac')
                self.error(w, 'killed', 'judge', env=env)
            store(w).unlink()
            os.mkfifo(store(w))
            self.error(w, 'checks.json', 'judge')
            self.assertEqual(proof.read_bytes(), before)
            proof.chmod(0)
            try:
                for op in ('judge', 'decision', 'start', 'review', 'close'):
                    self.error(w, PROOF, op, **SAID, closed={})
            finally:
                proof.chmod(0o644)
            self.assertEqual(proof.read_bytes(), before)


    def test_r2_owner(self):
        for later in (False, True):
            with self.subTest(later=later), project('normal') as w:
                story = Stories(w)
                keep_one, drop = file('p', b'p'), file('q', b'q') + file('r', b'r')
                first = story.add(story.root, keep_one + drop)
                review = story.add(first, file('last', b'end'))
                join = story.add(story.root, keep_one + (drop if later else b''), first)
                tip = story.add(join, file('last', b'end'), review)
                if later:
                    tip = story.add(tip, b'D q\nD r\n')
                marks = story.load()
                git(w, 'branch', '-D', 'scratch')
                git(w, 'branch', 'feat/one', marks[review])
                self.twin(w, 'start', dict(FEATURE, status='spec_ready'))
                self.twin(w, 'review', **SAID)
                git(w, 'reset', '--hard', marks[tip])
                keep(w)
                if later:
                    self.assertFalse(self.twin(w, 'judge', full=True)[0])
                    continue
                missing, closed = self.answer(w, 'judge', full=True)
                self.assertIsNone(closed)
                self.assertEqual(len(missing), 1)
                self.assertIn("Files left out (q, r).", missing[0])
                self.main_review(w, missing, ['q', 'r'])


if __name__ == '__main__':
    if sys.argv[1:2] == ['--cli']:
        cli()
    elif sys.argv[1:] == ['--mutations']:
        import runpy
        runpy.run_path(str(Path(__file__).with_suffix(".mutations.py")), run_name="__main__")
    else:
        unittest.main()
