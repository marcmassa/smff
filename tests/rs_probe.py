"""Ask the Rust what the Python was asked. The module name selects the unit. Nobody installs its probe.

    import rs_probe, optional
    rs_probe.shadow(optional, 'installed', lambda module: ('optional.installed', dict(root=optional.ROOT, module=module)))
    rs_probe.run('test_modules_core')     # its tests, unchanged; every answer that is another is in rs_probe.DIFFERENT

Export RUSTUP_HOME and BASE_REGISTRY before sourcing isolated.sh, as in tests/test_rs_kernel.sh.
Run this file directly to exercise the phase 1 interfaces and the real build.sh command boundary.
"""
import atexit
import collections
import functools
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from program_support import BOOT, ProgramTest, source_digest
import rust_crates
from test_rs_base_limit import invoke

ROOT = Path(__file__).resolve().parents[1]
ASKED, DIFFERENT = collections.Counter(), []
sys.path.insert(0, str(ROOT / '.agents/lib'))
MODULES = {
    'checks': 'check_resources check_inputs check_run quality stacks continuous',
    'pace': 'check_groups check_plan check_pace check_work affected',
    'proofs': 'proof_code proof_places proof_runs proofs',
    'flow': 'workflow workflow_check workflow_state workflow_ops workflow_cli',
    'factory': 'verify integrate',
}
UNIT = {module: unit for unit, names in MODULES.items() for module in names.split()}


class Raised(Exception):
    """Rust error with its kind (missing, late, stopped, refused or other)."""

    def __init__(self, said, kind):
        super().__init__(said)
        self.kind = kind


@functools.cache
def _workspace():
    """Share dependency builds between probes, never between suites."""
    work = Path(tempfile.mkdtemp(prefix='probe.')).resolve()
    atexit.register(shutil.rmtree, work, ignore_errors=True)
    rust_crates.require(Path(os.environ['BASE_REGISTRY']), work / 'cargo/registry')
    (work / 'home').mkdir()
    env = dict(PATH=os.environ['PATH'], HOME=str(work / 'home'), TMPDIR=str(work), CARGO_HOME=str(work / 'cargo'),
               CARGO_NET_OFFLINE='true', RUSTUP_HOME=os.environ['RUSTUP_HOME'], RUSTUP_AUTO_INSTALL='0')
    return work, env


@functools.cache
def probe(unit='kernel'):
    work, env = _workspace()
    if unit == 'pace':
        env = dict(env, SMFF_SOURCE=source_digest(ROOT))
    example = 'probe' if unit == 'kernel' else f'{unit}_probe'
    done = invoke(work, 'cargo', 'build', '--manifest-path', ROOT / 'rs/Cargo.toml', '--target-dir', work / 'target', '-p', unit,
                  '--features', 'probe', '--example', example, '--offline', '--locked', '-j', '1', env=env, check=False, timeout=110)
    if done.returncode:
        sys.exit(done.stderr.decode(errors='replace'))
    return work / 'target/debug/examples' / example


def plain(value):
    """A value of Python as the probe writes it: bytes are a text with a character for each one."""
    if isinstance(value, bytes):
        return value.decode('latin-1')
    if isinstance(value, dict):
        return {key: plain(one) for key, one in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(one) for one in value]
    if isinstance(value, (set, frozenset)):
        return sorted(map(plain, value))
    return str(value) if isinstance(value, Path) else value


def start(name, **values):
    """The probe at work on one question, for a test that does something meanwhile."""
    unit = UNIT.get(name.partition('.')[0], 'kernel')
    child = subprocess.Popen([str(probe(unit))], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    child.stdin.write(json.dumps(plain(dict(values, ask=name))).encode())
    child.stdin.close()
    child.stdin = None
    return child


def answer(child, seconds=60):
    """What it gave, in the last line that it writes; Raised for an error."""
    try:
        out, errors = child.communicate(timeout=seconds)
    except subprocess.TimeoutExpired:
        child.kill()
        child.communicate()
        raise
    if child.returncode:
        raise AssertionError(f'the probe ended with {child.returncode}: {errors.decode(errors="replace").strip()}')
    said = json.loads(out.splitlines()[-1])
    if 'raised' in said:
        raise Raised(said['raised'], said['kind'])
    return said['gave']


def ask(name, **values):
    ASKED[name] += 1
    return answer(start(name, **values))


def words(error):
    """What an error says, in the words of the newest Python: the Rust has only those, and some words of 3.10 are others."""
    said = str(error).replace(' OR one path is relative and the other is absolute.', '')
    return re.sub(r'Exceeds the limit \((\d+)\) for', r'Exceeds the limit (\1 digits) for', said)


def ended(work, *args, errors=(ValueError, OSError), **more):
    """What a call gave, or the words of its error, to compare it with another."""
    try:
        return 'gave', plain(work(*args, **more))
    except errors as error:
        return 'raised', str(error) if isinstance(error, Raised) else words(error)


def same(test, mine, name, **values):
    """A test asks both: `mine` is a call without arguments to the Python."""
    one, two = ended(mine), ended(ask, name, errors=Raised, **values)
    test.assertEqual((one[0], json.dumps(one[1])), (two[0], json.dumps(two[1])), (name, values))


def shadow(module, function, question):
    """From here on each call to a function of Python is also asked to the Rust. `question` has the arguments of the function and
    gives the name and the values of what to ask, or None. It is asked before, for the function can change files; one that
    changes them needs two copies, and not this."""
    work = getattr(module, function)

    @functools.wraps(work)
    def both(*args, **more):
        asked = question(*args, **more)
        two = asked and ended(ask, asked[0], errors=(Raised, AssertionError), **asked[1])
        failed = None
        try:
            found = work(*args, **more)
            one = 'gave', plain(found)
        except (ValueError, OSError) as error:
            one, failed = ('raised', words(error)), error
        if asked and json.dumps(one) != json.dumps(two):
            DIFFERENT.append((asked, one, two))
        if failed:
            raise failed
        return found
    for known in list(sys.modules.values()):
        if getattr(known, function, None) is work:
            setattr(known, function, both)


def run(*names):
    """Runs the tests of today, with their shadows, and says whether they pass."""
    tests = unittest.defaultTestLoader.loadTestsFromNames(names)
    return unittest.TextTestRunner(verbosity=0).run(tests).wasSuccessful()


# Removing a phase's Rust case also retires its temporary CLI and probe expectations.
# Normal builds must keep refusing the entire command table until the switch.
CASES = ROOT / 'rs/smff/tests/interfaces'
PENDING = {int(p.stem.split('_')[-1]): p for p in sorted(CASES.glob('*_[0-9][0-9].rs'))}
COMMANDS = {
    6: ('check-turn',), 8: ('project-checks',), 9: ('phase-checks', 'suggest-checks'), 10: ('on-edit',),
    15: ('proof-run',),
    19: ('spec-digest', 'workflow-validate', 'workflow-transition', 'workflow-approve', 'workflow-review',
         'workflow-run-hook', 'workflow-recover', 'workflow-check'),
    21: ('verify',), 22: ('integrate',),
}


class Interfaces(ProgramTest):
    def cargo(self, rs, command, *args, **settings):
        work, env = _workspace()
        return invoke(rs, 'cargo', command, '--offline', '--locked', '-j', '1', '--target-dir', work / 'contracts',
                      *args, env=dict(env, **settings), check=False, timeout=110)

    def test_r5_judge_fields_are_private_to_the_kernel_module(self):
        rs = self.checkout() / 'rs'
        fields = ('root', 'program', 'kind')
        body = ''.join(f'let _ = &judge.{field};\n' for field in fields)
        (rs / 'checks/tests/opacity.rs').write_text('fn inspect(judge: &checks::Judge) {\n' + body + '}\n')
        done = self.cargo(rs, 'check', '-p', 'checks', '--test', 'opacity', '--message-format=json')
        self.assertNotEqual(done.returncode, 0)
        diagnostics = [json.loads(line).get('message') for line in done.stdout.splitlines()]
        private = [d['message'] for d in diagnostics if d and (d.get('code') or {}).get('code') == 'E0616']
        for field in fields:
            self.assertTrue(any(f'`{field}`' in message for message in private), (field, private, done.stderr))

    def test_r2_every_unwritten_function_refuses(self):
        rs = self.checkout() / 'rs'
        # Opaque stand-ins exist only in this copy and only until their constructors work.
        for phase, module, name, fields in [
                (2, 'kernel/src/judge', 'Judge', 'root: ".".into(), program: "candidate".into(), kind: Kind::Commit'),
                (6, 'checks/src/turns', 'Watch', '_private: ()'),
                (7, 'checks/src/stacks', 'Stacks', 'declarations: Declarations::new()')]:
            if phase in PENDING:
                with (rs / (module + '.rs')).open('a') as source:
                    source.write(f'\nimpl {name} {{ pub fn fixture() -> Self {{ Self {{ {fields} }} }} }}\n')
        edit = rs / 'checks/src/edit.rs'
        original = edit.read_text().replace('fn main(', 'fn original_main(', 1)
        edit.write_text(original + '\n' + (CASES / 'dispatch.rs').read_text())
        with (rs / 'smff/tests/unfinished.rs').open('w') as source:
            source.write((CASES / 'unfinished.rs').read_text())
            for case in PENDING.values():
                source.write(f'\n#[path = "interfaces/{case.name}"] mod {case.stem};\n')
            if 2 in PENDING:
                source.write('fn judge() -> Judge { Judge::fixture() }\n')
            else:
                source.write('fn judge() -> Judge { checks::judge::of(Path::new("../.."), env!("SMFF_SOURCE")).unwrap() }\n')
        digest = source_digest(rs.parent)
        (rs.parent / '.agents/program/source').write_text(digest + '\n')
        done = self.cargo(rs, 'test', '-p', 'smff', '--features', 'unswitched', '--test', 'unfinished',
                          '--', '--test-threads=1', SMFF_SOURCE=digest)
        self.assertEqual(done.returncode, 0, (done.stdout, done.stderr))
        for case in PENDING.values():
            self.assertIn(f'{case.stem}::'.encode(), done.stdout)
        self.assertIn(b'smff_reports_a_stop_as_a_signal_exit ... ok', done.stdout)

    def test_r2_wrong_lock_owner(self):
        done = self.cargo(ROOT / 'rs', 'test', '-p', 'checks', '--lib', 'private_mode_does_not_authorize_another_owner')
        self.assertEqual(done.returncode, 0, (done.stdout, done.stderr))
        self.assertIn(b'private_mode_does_not_authorize_another_owner ... ok', done.stdout)

    def test_r1_program_of_build_sh_refuses_every_unswitched_command(self):
        here = self.checkout()
        shutil.copy2(ROOT / BOOT, here / BOOT)
        (here / '.agents/lib').mkdir(exist_ok=True)  # bootstrap.sh resolves its root from here
        _, env = _workspace()
        self.command(here, './rs/build.sh', CARGO_HOME=env['CARGO_HOME'])
        digest = source_digest(here)
        version = self.command(here, BOOT, 'program', '--version')
        self.assertEqual(version.stdout, f'smff {digest}\n')
        requests = [(name,) for names in COMMANDS.values() for name in names]
        requests.extend([('unknown',), ('check-worker',)])
        for name, *args in [*requests, ('check-worker', 'phase'), ('check-worker', 'setsid', '/usr/bin/true')]:
            with self.subTest(command=name, args=args):
                said = self.command(here, BOOT, 'program', name, *args, code=2)
                self.assertEqual((said.stdout, said.stderr), ('', f'smff does not serve {name!r}\n'))
        self.command(here, BOOT, 'program', 'on-agent')

    def build_unswitched(self, digest):
        work, env = _workspace()
        done = invoke(work, 'cargo', 'build', '--manifest-path', ROOT / 'rs/Cargo.toml', '--target-dir', work / 'target',
                      '-p', 'smff', '--features', 'unswitched', '--offline', '--locked', '-j', '1', '--message-format=json',
                      env=dict(env, SMFF_SOURCE=digest), check=False, timeout=110)
        self.assertEqual(done.returncode, 0, done.stderr)
        program = work / 'target/debug/smff'
        self.assertEqual(self.command(self.root, program, '--version').stdout, f'smff {digest}\n')
        built = [json.loads(line) for line in done.stdout.splitlines()]
        return program, {item['target']['name']: item['fresh'] for item in built if item['reason'] == 'compiler-artifact'}

    def test_r10_only_smff_rebuilds_for_another_source_digest(self):
        self.build_unswitched('0' * 64)
        _, fresh = self.build_unswitched('1' * 64)
        self.assertTrue(fresh['base'])
        self.assertEqual({name for name in fresh if not fresh[name]}, {'smff'})

    def test_r1_only_the_test_build_recognizes_the_commands(self):
        program, _ = self.build_unswitched(source_digest(ROOT))
        for phase, commands in COMMANDS.items():
            if phase in PENDING:
                for name in commands:
                    with self.subTest(command=name):
                        said = self.command(self.root, program, name, '--help', code=2)
                        self.assertEqual((said.stdout, said.stderr), ('', f'{name} is not written yet\n'))
        bare = self.command(self.root, program, 'check-worker', code=2)
        self.assertIn('check-worker', bare.stderr)
        self.assertNotIn('does not serve', bare.stderr)
        for phase, mode, stage, units in [
                (6, 'setsid', 'checks::turns::session', ('checks', 'pace', 'factory')),
                (13, 'phase', 'pace::work::main', ('pace',))]:
            if phase in PENDING:
                for executable in (program, *map(probe, units)):
                    with self.subTest(worker=executable.name, mode=mode):
                        said = self.command(self.root, executable, 'check-worker', mode, '/usr/bin/true', code=2)
                        self.assertEqual((said.stdout, said.stderr), ('', f'{stage} is not written yet\n'))

    def test_r2_unwritten_probes(self):
        for phase, name, values in (
                *((2, f'look.{op}', dict(path=self.root / 'absent', limit=1)) for op in ('seen', 'entry', 'read')),
                (2, 'judge.of', dict(root=self.root, running='')),
                (2, 'judge.of_candidate', dict(root=self.root, start=self.home, answered=b'', kind='installation')),
                (5, 'check_inputs.paths_of', dict(check={'paths': []})),
                (11, 'check_plan.validate', dict(checks=[{}])),
                (14, 'proof_code.code', dict(root=self.root, commit='missing')),
                (2, 'workflow_check.check_repository', dict(root=self.root, running='')),
                (2, 'verify.passed', dict(root=self.root, running=''))):
            if phase in PENDING:
                with self.subTest(question=name), self.assertRaisesRegex(Raised, 'not written yet'):
                    ask(name, **values)

    def test_r2_tmp_is_used_when_tmpdir_and_temp_are_unset(self):
        import check_resources
        with patch.dict(os.environ, TMP=str(self.root)), patch.object(tempfile, 'tempdir', None):
            for name in ('TMPDIR', 'TEMP'):
                os.environ.pop(name, None)
            folder = check_resources.lock_folder()
            self.assertEqual(folder.parent, self.root)
            self.assertEqual(Path(ask('check_resources.lock_folder')), folder)

    def test_r8_a_second_signal_during_cleanup_keeps_the_first_stop(self):
        for name in ('INT', 'TERM', 'HUP'):
            with self.subTest(signal=name), self.assertRaises(Raised) as raised:
                ask('check_resources.stopped', signal=name)
            self.assertEqual(raised.exception.kind, 'stopped')
            self.assertEqual(str(raised.exception), f'stopped by signal {int(getattr(signal, "SIG" + name))}')

    def test_r2_pool_and_wait(self):
        import check_resources
        pool, wait = 'HARNESS_CHECK_POOL', 'HARNESS_CHECK_WAIT_SECONDS'
        with patch.dict(os.environ):
            os.environ.pop(pool, None)
            os.environ.pop(wait, None)
            self.assertEqual(ask('check_resources.pool'), 'checks')
            for name, maximum in check_resources.WAIT_LIMITS.items():
                os.environ[pool] = name
                os.environ.pop(wait, None)
                self.assertEqual(ask('check_resources.wait'), 120)
                self.assertEqual(ask('check_resources.pool'), name)
                for seconds in ['1', '001', str(maximum), str(maximum + 1), '', '٠', '+2', ' 3', '0', '-1', '9' * 40]:
                    os.environ[wait] = seconds
                    same(self, lambda: check_resources.setting('CHECK_WAIT_SECONDS', 120, maximum), 'check_resources.wait')
            os.environ[pool] = 'other'
            with self.assertRaisesRegex(Raised, 'HARNESS_CHECK_POOL must be one of checks, verify'):
                ask('check_resources.pool')

    def test_r2_same_private_lock_directory_as_python(self):
        import check_resources
        with patch.dict(os.environ, TMPDIR=str(self.root)), patch.object(tempfile, 'tempdir', None):
            folder = Path(ask('check_resources.lock_folder'))
            self.assertEqual(folder, check_resources.lock_folder())
            self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
            folder.chmod(0o750)
            same(self, check_resources.lock_folder, 'check_resources.lock_folder')
            folder.rmdir()
            folder.symlink_to(self.home, target_is_directory=True)
            same(self, check_resources.lock_folder, 'check_resources.lock_folder')
            folder.unlink()
            folder.touch()
            same(self, check_resources.lock_folder, 'check_resources.lock_folder')
            folder.unlink()
        for folder in (self.root / 'absent', self.root / 'absent/../home'):
            with patch.dict(os.environ, TMPDIR=str(folder), TEMP=str(self.root)), patch.object(tempfile, 'tempdir', None):
                same(self, check_resources.lock_folder, 'check_resources.lock_folder')


if __name__ == '__main__':
    os.environ.setdefault('RUSTUP_HOME', str(Path.home() / '.rustup'))
    os.environ.setdefault('BASE_REGISTRY', str(Path(os.environ.get('CARGO_HOME', Path.home() / '.cargo')) / 'registry'))
    unittest.main()
