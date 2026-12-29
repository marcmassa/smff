"""FEAT-024 R2–R7. The questions for phase 16 and the proof-run boundary."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

import rs_probe
import test_rs_proofs_code as code
import twins
from twins import observe, projects, protections
from twins.gates import SOURCE
from twins.seed import git, put
import unseen

import proof_code
import proof_places
import proof_runs

ROOT = rs_probe.ROOT
LIB = ROOT / '.agents/lib'


def build():
    work, env = rs_probe._workspace()
    if sys.platform == 'darwin':
        env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    env.update(CARGO_PROFILE_DEV_DEBUG='0', CARGO_INCREMENTAL='0')
    rs = work / 'rs'
    if not rs.exists():
        shutil.copytree(ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
        folder = rs / 'proofs/examples'
        folder.mkdir(exist_ok=True)
        shutil.copyfile(Path(__file__).with_suffix('.rs'), folder / 'places.rs')
    done = rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j1', '-p', 'proofs', '--example', 'places',
                           env=env, check=False, timeout=100)
    if done.returncode:
        raise AssertionError(done.stderr.decode())
    code.DRIVER = str(rs / 'target/debug/examples/places')


def setUpModule():
    build()


def start(root):
    put(root / '.agents/program/source', SOURCE.encode() + b'\n')
    put(root / 'rs/smff/Cargo.toml', b'')


class Compare(code.Compare):
    def twin(self, w, op, *args, folder='.'):
        root = w / 'project' / folder
        with patch.dict(os.environ, observe.environment(w), clear=True):
            try:
                if op == 'lost':
                    result = proof_places.lost(root, *args, 'feat/one', 'feat/one')
                elif op == 'behind':
                    result = proof_places.behind(root, *args[:2], dict(zip(('branch', 'revision'), args[2:])))
                else:
                    result = getattr(proof_places, op)(root, *args)
            except ValueError as exc:
                done = code.rust(w, op, *args, folder=folder)
                self.assertEqual((done.returncode, done.stderr.decode()), (2, str(exc) + '\n'))
                return
        actual = self.answer(w, op, *args, folder=folder)
        self.assertEqual(actual, rs_probe.plain(result), (op, args))
        return actual

    def cli(self, w, *args, **kw):
        done = code.rust(w, *args, **kw)
        self.assertEqual((done.returncode, done.stderr), (0, b''), args)
        return done.stdout.decode().removesuffix('\n')


def wrapper(w, script):
    put(w / 'git', f'#!/bin/sh\n{script}\nexec "{shutil.which("git")}" "$@"\n'.encode(), True)
    return dict(PATH=str(w) + os.pathsep + os.environ['PATH'])


def store(w):
    return w / 'project/.git/smff/checks.json'


@contextmanager
def installed(project):
    with projects.temporary(project) as w:
        versions = '.agents/schemas/versions.json'
        put(w / 'project' / versions, (ROOT / versions).read_bytes())
        put(w / 'project/.git/info/exclude', b'/.agents/schemas/\n')
        yield w


def install(w):
    # A small checkout, also on projects where the start is not part of the fixture.
    root = w / 'project'
    start(root)
    if (root / '.git').exists():
        put(root / '.git/info/exclude', b'/.agents/program/source\n/rs/\n')


def options(w, lib, *args):
    # Use the actual partial-run switches and result, routing only proof() to Rust.
    script = '''
set -eu
lib=$1
driver=$2
shift 2
ROOT_DIR=$PWD
quality_mode=all
python3() {
    case "$1" in */proof_runs.py) shift; "$driver" "$@" ;; esac
}
. "$lib/checks/options.sh"
. "$lib/checks/result.sh"
'''
    _, status, out, err = observe.run(w, ['bash', '-c', script, 'test', lib, code.DRIVER, *args])
    if status or err:
        raise AssertionError((status, out, err))
    return store(w).exists()


class Runs(Compare):
    def test_r2_r3_cli_twins(self):
        cases = []
        for project in ('tracked', 'ignored', 'part-ignored', 'kept-run', 'runs', 'lfs', 'crlf', 'shallow',
                        'dirty-submodule', 'skip-worktree', 'no-git'):
            kind = 'hostile' if project == 'skip-worktree' else 'broken' if project == 'dirty-submodule' else 'normal'
            cases.append(dict(name=project, kind=kind, project=project, args=['begin', '.']))
        # Both commands see exactly the same files, including the small checkout added to filter cases.
        prefix = [sys.executable, '-B', '-c', f'''
import sys, os
from pathlib import Path
if Path('.harness/installed.json').exists():
    Path('.agents/schemas').mkdir(exist_ok=True)
    Path('.agents/schemas/versions.json').write_bytes(Path({str(ROOT / '.agents/schemas/versions.json')!r}).read_bytes())
    Path('.git/info').mkdir(exist_ok=True)
    Path('.git/info/exclude').write_text('/.agents/schemas/\\n')
else:
    Path('.agents/program').mkdir(exist_ok=True)
    Path('.agents/program/source').write_text({SOURCE!r} + '\\n')
    Path('rs/smff').mkdir(parents=True)
    Path('rs/smff/Cargo.toml').touch()
    if Path('.git').exists():
        Path('.git/info').mkdir(exist_ok=True)
        Path('.git/info/exclude').write_text('/.agents/program/source\\n/rs/\\n')
os.execv(sys.argv[1], sys.argv[1:])
''']
        twins.check(dict(command='proof-run', git=True, cases=cases),
                    python=[*prefix, sys.executable, '-B', str(LIB / 'proof_runs.py')], rust=[*prefix, code.DRIVER])

    def test_r2_both_ends(self):
        for fault in ('new', 'staged', 'skip-worktree', 'assume-unchanged'):
            with self.subTest(fault=fault), installed('tracked') as w:
                began = self.cli(w, 'begin', '.')
                self.assertEqual(began, 'began ' + code.oid(w, 'HEAD'))
                if fault in ('new', 'staged'):
                    put(w / 'project/á x\ny', b'new')
                    if fault == 'staged':
                        git(w, 'add', '.')
                else:
                    git(w, 'update-index', '--' + fault, 'a.txt')
                    put(w / 'project/a.txt', b'changed')
                with self.subTest(endpoint='begin'):
                    denied = self.cli(w, 'begin', '.')
                    self.assertEqual(denied, proof_runs.begin(w / 'project'))
                    self.assertFalse(denied.startswith('began '))
                    self.assertEqual(self.cli(w, 'end', '.', denied, '0'), denied)
                    self.assertEqual(self.cli(w, 'end', '.', denied, '1'), '')
                expected = 'not committed when it ended: á x?y' if fault in ('new', 'staged') else 'there was another commit when it ended'
                self.assertEqual(self.cli(w, 'end', '.', began, '0'), expected)
                self.assertFalse(store(w).exists())

    def test_r2_commit_changed(self):
        with installed('tracked') as w:
            began = self.cli(w, 'begin', '.')
            git(w, 'commit', '-qm', 'records', '--allow-empty')
            self.assertEqual(self.cli(w, 'end', '.', began, '0'), 'there was another commit when it ended')
            self.assertFalse(store(w).exists())
        with projects.temporary('no-git') as w:
            install(w)
            git(w, 'init', '-q', '--template=', '-b', 'main')
            self.assertEqual(self.cli(w, 'begin', '.'), 'the repository has no commit yet')

    def test_r2_r7_failure(self):
        with projects.temporary('kept-run') as w:
            install(w)
            protections.ask(w, protections.TRIALS['run-failure'], [code.DRIVER])
        with installed('tracked') as w:
            began = self.cli(w, 'begin', '.')
            self.cli(w, 'end', '.', began, '0', '--full')
            self.cli(w, 'end', '.', began, '0')
            self.assertTrue(next(iter(self.answer(w, 'runs').values()))['full'])
            put(w / 'project/a.txt', b'other')
            git(w, 'commit', '-qam', 'work')
            put(w / 'project/dirty', b'new')
            self.cli(w, 'end', '.', began, '1')
            self.assertEqual(store(w).read_bytes(), b'{}\n')

    def test_r2_partial(self):
        for flags in [(), ('--group', 'suite'), ('--py-only',), ('--spec-only',), ('--ts-only',), ('--go-only',)]:
            with self.subTest(flags=flags), projects.temporary('partial-run') as w:
                install(w)
                self.assertEqual(options(w, LIB, *flags), not flags)

    def test_r2_r7_no_git(self):
        with projects.temporary('no-git') as w:
            install(w)
            root = w / 'project'
            began = self.cli(w, 'begin', '.')
            self.assertEqual(began, proof_runs.begin(root))
            self.cli(w, 'end', '.', began, '0', '--full')
            self.assertIsNone(self.answer(w, 'runs')[began.split()[1]]['commit'])
            put(root / 'b', b'new')
            self.assertEqual(self.cli(w, 'end', '.', began, '0'), 'a file changed while it ran')
            self.cli(w, 'end', '.', began, '2')
            self.assertEqual(proof_runs.runs(root), {})

    def test_r5_r6_kind(self):
        for project, kind, other in [('tracked', 'commit', 'installation'), ('ignored', 'installation', 'commit')]:
            with self.subTest(project=project), installed(project) as w:
                root = w / 'project'
                head = code.oid(w, 'HEAD')
                digest = proof_code.code(root, head)
                began = self.cli(w, 'begin', '.')
                self.cli(w, 'end', '.', began, '0', '--full')
                original = proof_runs.runs(root)[digest]
                self.assertEqual((original['judge'], original['program']), (kind, SOURCE))
                self.assertRegex(original['at'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
                self.error(w, 'needs the program', 'runs', SOURCE='b' * 64)
                self.error(w, 'needs the program', 'end', '.', began, '0', SOURCE='b' * 64)
                self.assertEqual(proof_runs.runs(root)[digest], original)
                old = dict(commit=head, at='now', full=True)
                put(store(w), json.dumps({'same': dict(old, judge=kind, program='b' * 64),
                                          'python': old, digest: dict(old, judge=other, program=SOURCE)}).encode())
                self.assertEqual(self.answer(w, 'runs'), {'same': old, 'python': old})
                self.cli(w, 'end', '.', began, '0')
                self.assertFalse(self.answer(w, 'runs')[digest]['full'])
                put(store(w), b'{"a":{"judge":"alien"}}')
                self.assertEqual(self.answer(w, 'runs'), {})
                # A legacy proof from the opposite kind, judged by its own tree even across a change of HEAD.
                tree = git(w, 'mktree', data=b'').decode().strip() if kind == 'commit' else None
                if tree is None:
                    git(w, 'add', '-f', 'check.sh')
                    tree = git(w, 'write-tree').decode().strip()
                    git(w, 'read-tree', 'HEAD')
                previous = code.commit(w, 'earlier', tree)
                put(store(w), json.dumps({'legacy': dict(commit=previous)}).encode())
                self.assertEqual(self.answer(w, 'runs'), {})
        with projects.temporary('update-cut') as w:
            put(store(w), b'{"a":{"judge":"alien"}}')
            self.error(w, 'was cut', 'runs')
            self.error(w, 'was cut', 'begin', '.')
            self.error(w, 'was cut', 'end', '.', 'began ' + code.oid(w, 'HEAD'), '0')

    def test_r5_cut_during_write(self):
        with installed('tracked') as w:
            began = self.cli(w, 'begin', '.')
            # Start an update in Git's last question before reading the records.
            env = wrapper(w, r"""
if [ "$4" = ls-files ]; then
    echo x >> "$HOME/start"
    if [ "$(wc -l < "$HOME/start")" -eq 1 ]; then
        mkdir -p .harness/backups/interrupted
        echo '{"state":"started"}' > .harness/backups/interrupted/journal.json
    fi
fi
""")
            self.error(w, 'was cut', 'end', '.', began, '0', **env)
            self.assertFalse(store(w).exists())

    def test_r4_r7_bytes(self):
        with installed('tracked') as w:
            root = w / 'project'
            began = self.cli(w, 'begin', '.')
            digest = proof_code.code(root, began.split()[1])
            self.cli(w, 'end', '.', began, '0')
            self.assertEqual(store(w).parent.stat().st_mode & 0o777, 0o700)
            for bad in (b'{broken', b'', b'[]', b'{"a":1}', b'\xff'):
                put(store(w), bad)
                self.assertEqual(self.answer(w, 'runs'), {})
                self.cli(w, 'end', '.', began, '0')
                self.assertEqual(list(self.answer(w, 'runs')), [digest])
            entries = {str(n): {'commit': None, 'memo': ['ñ', {}, [1, 'a"b', '\udcff']]} for n in range(50)}
            put(store(w), json.dumps(entries).encode())
            self.cli(w, 'end', '.', began, '0')
            entries.pop('0')
            entries[digest] = proof_runs.runs(root)[digest]
            self.assertEqual(store(w).read_text(), json.dumps(entries, indent=1) + '\n')
            proof_runs._keep(root, '1', dict(commit=None, full=False))
            self.cli(w, 'end', '.', began, '0')
            self.assertEqual(list(proof_runs.runs(root))[-2:], ['1', digest])

    def test_r4_stores(self):
        for fault in ('link', 'fifo', 'large', 'directory', 'parent', 'lock'):
            with self.subTest(fault=fault), installed('tracked') as w:
                began = self.cli(w, 'begin', '.')
                file = store(w)
                put(w / 'other/checks.json', b'{}')
                if fault == 'parent':
                    file.parent.symlink_to(w / 'other')
                else:
                    file.parent.mkdir()
                    if fault == 'link':
                        file.symlink_to(w / 'other/checks.json')
                    elif fault == 'fifo':
                        os.mkfifo(file)
                    elif fault == 'directory':
                        file.mkdir()
                    elif fault == 'large':
                        with file.open('wb') as stream:
                            stream.truncate(8_000_001)
                    else:
                        os.mkfifo(str(file) + '.lock')
                if fault != 'lock':
                    self.error(w, 'checks.json', 'runs')
                self.error(w, 'smff' if fault == 'parent' else 'checks.json', 'end', '.', began, '0')
                self.assertEqual((w / 'other/checks.json').read_bytes(), b'{}')
                self.assertEqual(list((w / 'other').iterdir()), [w / 'other/checks.json'])

    def test_r4_unseen(self):
        # Isolate all record inputs from Git's own object files. A bad store cannot
        # supply a pass even when the file is replaced with something unreadable.
        with tempfile.TemporaryDirectory() as d:
            cases = []
            for name in ('bad', 'good'):
                root = Path(d) / name
                start(root)
                put(root / '.harness/checks.json', b'{' if name == 'bad' else b'{"ok":{"commit":null,"full":true}}')
                cases.append(dict(project=root, may_unsee={'rs/smff/Cargo.toml': {
                    how: 'The checkout marker is tested for presence only.' for how in ('file', 'oversize', 'fifo')}}))
            cases[0] = dict(project=cases[0]['project'], decides='.harness/checks.json', expected_exit=dict(code=2))
            self.assertEqual(unseen.check([code.DRIVER, 'require'], cases), 24)

    def test_r7_writers_and_lock(self):
        import safe_fs
        with installed('tracked') as w:
            root = w / 'project'
            began = self.cli(w, 'begin', '.')
            # Pause the second judge.of (inside the lock). Ask Python for the same lock.
            read, write = os.pipe()
            script = '''
if [ "$4" = ls-files ]; then
    echo x >> "$HOME/look"
    if [ "$(wc -l < "$HOME/look")" -eq 2 ]; then
        echo ready >&%d
        read reply || exit 1
    fi
fi
''' % write
            env = dict(observe.environment(w), **wrapper(w, script))
            import select
            with sp.Popen([code.DRIVER, 'end', '.', began, '0'], cwd=root, env=env, stdin=sp.PIPE,
                          stdout=sp.PIPE, stderr=sp.PIPE, pass_fds=(write,)) as child:
                os.close(write)
                try:
                    self.assertTrue(select.select([read], [], [], 6)[0])
                    self.assertEqual(os.read(read, 100), b'ready\n')
                    with self.assertRaisesRegex(ValueError, 'holds smff/checks.json.lock'):
                        with safe_fs.workflow_lock(root / '.git', 0, 'smff/checks.json.lock'):
                            pass
                finally:
                    os.close(read)
                    out, err = child.communicate(b'ok\n', timeout=8)
                self.assertEqual((child.returncode, out, err), (0, b'\n', b''))
            # Share the store across worktrees and both languages. Counts cannot depend on scheduling.
            git(w, 'worktree', 'add', '-q', '--detach', '../linked')
            linked = w / 'linked'
            put(linked / '.agents/schemas/versions.json', (ROOT / '.agents/schemas/versions.json').read_bytes())
            put(linked / 'a.txt', b'other')
            git(w, '-C', '../linked', 'commit', '-qam', 'other')
            two = proof_runs.begin(linked)
            with sp.Popen([code.DRIVER, 'end', '.', two, '0', '--full'], cwd=linked, env=observe.environment(w),
                          stdout=sp.PIPE, stderr=sp.PIPE) as child:
                for i in range(5):
                    proof_runs._keep(root, str(i), dict(commit=began.split()[1], at='py', full=False))
                self.assertEqual(child.communicate(timeout=14), (b'\n', b''))
                self.assertEqual(child.returncode, 0)
            self.assertEqual(len(proof_runs.runs(root)), 7)
            self.assertEqual(self.answer(w, 'runs'), self.answer(w, 'runs', folder='../linked'))
            self.assertTrue(proof_runs.runs(root)[proof_code.code(linked, 'HEAD')]['full'])
