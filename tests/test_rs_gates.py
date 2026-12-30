"""FEAT-024 T45/T46. Every entry, including calls with a result ready to reuse."""
import functools
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess as sp
import sys
import unittest

import factory_support as fs
import rs_probe
import test_rs_flow_rules as rules
from program_support import BOOT, ROOT, ProgramTest, source_digest
from test_rs_flow import ARGS, command
from twins import observe
from twins.seed import document, put

HERE = Path(__file__).resolve()
table = runpy.run_path(str(HERE.with_suffix('.table.py')))
Entries = table['Entries']
TEAM = table['TEAM']
CHECK = dict(id='unit', command=['touch', 'ran'], paths=['a.txt'], when=['edit', 'phase', 'delivery'], cache=True)
CACHE = '.harness/check-cache.json'
JOURNAL = '.harness/backups/interrupted/journal.json'
RESULTS = 'verify/verified.json'


def forms(root, began):
    """check-turn uses cwd. Proofs and the private worker take positional paths."""
    yield ['check-turn', 'touch', 'ran']
    yield ['proof-run', 'begin', root]
    yield ['proof-run', 'end', root, began, '0', '--full']
    for name, args in [
        ('project-checks', []), ('phase-checks', ['--json']),
        ('on-edit', ['--file', 'a.txt']), ('on-edit', ['--reply-json', '--file', 'a.txt']),
        *((command(op), args) for op, args in ARGS.items()),
        *((op, ['--help']) for op in TEAM),
        ('verify', []), ('verify', ['--status']), ('verify', ['--queue']), ('verify', ['--drain']),
        ('verify', ['--install-hooks']), ('verify', ['--start']),
        ('integrate', ['topic']), ('integrate', ['--queue', 'topic']), ('integrate', ['--status']), ('integrate', ['--drain']),
    ]:
        yield [name, '--root', root, *args]
    yield ['check-worker', 'phase', root, root, root / 'outcomes']


def every(root, began='began ' + '0'*40):
    yield from forms(root, began)
    yield ['proof-run', 'end', root, began, '1']
    yield ['suggest-checks', '--root', root]
    yield ['check-worker', 'setsid', 'touch', 'ran']


@functools.cache
def checkout():
    work, env = rs_probe._workspace()
    rs = work / 'rs'
    shutil.copytree(ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
    folder = rs / 'smff/examples'
    folder.mkdir(exist_ok=True)
    shutil.copyfile(HERE.with_suffix('.rs'), folder / 'managed.rs')
    if sys.platform == 'darwin':
        env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    return rs, dict(env, CARGO_PROFILE_DEV_DEBUG='0', SMFF_SOURCE=fs.A)


def build(*targets):
    rs, env = checkout()
    rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j2', '-p', 'smff', '--features', 'unswitched',
                    '--bin', 'smff', *targets, env=env, timeout=50)
    return rs / 'target/debug/smff'


@functools.cache
def program():
    return build('--example', 'managed')


class Release(ProgramTest):
    def test_r1_control_characters_in_flags(self):
        here = self.checkout()
        tools = self.script_cargo()
        for flag, control in [((), '\x1f'), (('--pack=aarch64-darwin',), '\t')]:
            folder = self.root / ('folder' + control + 'name')
            folder.mkdir()
            shutil.copytree(tools, folder / 'bin')
            for name, env in [('work', dict(TMPDIR=str(folder))),
                              ('sysroot', dict(PATH=f'{folder}/bin:{self.env["PATH"]}'))]:
                with self.subTest(path=name, flag=flag):
                    said = self.command(here, './rs/build.sh', *flag, code=2, **env)
                    self.assertIn('control character', said.stderr)
                    self.assertFalse((folder / 'bin/built').exists())
                    self.assertEqual(self.builds(), 0)

    def test_r1_program(self):
        here = self.checkout()
        shutil.copy2(ROOT / BOOT, here / BOOT)
        (here / '.agents/lib').mkdir(exist_ok=True)
        self.command(here, './rs/build.sh', CARGO_HOME=rs_probe._workspace()[1]['CARGO_HOME'])
        version = f'smff {source_digest(here)}\n'
        self.assertEqual(self.command(here, BOOT, 'program', '--version').stdout, version)
        names = {name for name, _, _ in table['rows'](table['TABLE'].read_text())} - {'changes', 'on-agent', 'zones'}
        self.assertEqual({name for name, *_ in every(here)}, names)
        for args in every(here):
            with self.subTest(command=args[0], args=args[3:]):
                said = self.command(here, BOOT, 'program', *args, code=2)
                self.assertEqual((said.stdout, said.stderr), ('', f'smff does not serve {args[0]!r}\n'))
        self.assertFalse((here / 'ran').exists())
        hook = self.command(here, BOOT, 'program', 'on-agent')
        self.assertEqual((hook.stdout, hook.stderr), ('', ''))
        self.assertIn('Usage:', self.command(here, BOOT, 'program', 'changes', code=1).stderr)
        self.assertIn('Usage:', self.command(here, BOOT, 'program', 'zones', code=2).stderr)


class Managed(fs.One):
    def test_r11_r5_verified(self):
        # The real verifier must ask about HEAD, even if topic is already known to pass.
        exe = program().parent / 'examples/managed'

        def decision(why=None):
            code, out, err = fs.ask(self.world, [exe])
            self.assertEqual((code, out), (2 if why else 0, ''), err)
            if why:
                self.assertIn(why, err)
            else:
                self.assertEqual(err, '')

        path = self.root / rules.MANIFEST
        full = dict(verification=dict(require_full_before_done=True))
        document(path, full)
        rules.listing(self.root, rules.FEATURE)
        fs.quiet(self.world, 'branch', 'topic', 'HEAD~')
        topic = fs.head(self.world, 'topic')
        record = self.world / RESULTS
        passed = dict(result='pass', judge='commit', program=fs.A)
        missing = f'full verification of {self.head[:12]} has not passed'
        document(record, {topic: passed, self.head: dict(passed, result='fail')})
        decision(missing)
        document(record, {self.head: dict(passed, judge='installation')})
        decision('judged by')
        record.unlink()
        os.mkfifo(record)
        decision('verified.json')
        record.unlink()
        document(record, {self.head: passed})
        decision()
        fs.forget(self.world, fs.A)
        decision('./rs/build.sh ' + fs.A)
        document(path, dict(**full, team_policy='blocked.json'))
        decision('blocked.json')
        document(path, dict(verification=dict(require_full_before_done=False)))
        decision()


class Recorded(fs.One):
    """Run Recorded for both kinds while phase 22 corrects commit reuse."""

    def test_r5_r6_recorded_program(self):
        self.recorded('commit')

    def test_r5_r6_installation(self):
        self.head = fs.ignore(self.world)
        self.recorded('installation')

    def recorded(self, kind):
        exe = program()
        document(self.root / rules.MANIFEST, dict(verification=dict(require_full_before_done=True)))
        rules.listing(self.root, rules.FEATURE)
        # Same HEAD, same judge kind, different program. A result from
        # Python has neither judge nor program and is a different case.
        row = dict(result='pass', judge=kind, program=fs.B, tree=fs.head(self.world, 'HEAD^{tree}'))
        document(self.world / RESULTS, {self.head: row})
        for args in ([exe, 'verify', '--root', '.', '--status'], [exe.parent / 'examples/managed']):
            with self.subTest(kind=kind, entry=args[0].name):
                code, out, err = fs.ask(self.world, args)
                if kind == 'commit':
                    self.assertNotEqual(code, 0, (out, err))
                    self.assertNotIn('[PASS]', out)
                else:
                    self.assertEqual((code, err), (0, ''), out)
                    self.assertEqual('[PASS]' in out, args[0] == exe)


class Gates(fs.One):
    def setUp(self):
        super().setUp()
        self.exe = program()
        self.env = observe.environment(self.world)
        put(self.root / fs.CATALOGUE, (ROOT / fs.CATALOGUE).read_bytes())

    def call(self, args, code, **more):
        result = sp.run([self.exe, *args], cwd=self.root if args[0] == 'check-turn' else self.world,
                        env=self.env, timeout=8, input=b'',
                        **dict(dict(stdout=sp.PIPE, stderr=sp.PIPE), **more))
        self.assertEqual(result.returncode, code, (args, result.stdout, result.stderr))
        return result

    def snapshot(self):
        # No writes to the kept answers, proofs, refs, queue, feature, hooks or work files.
        paths = [self.world / 'verify', self.root / '.git/smff', self.root / '.git/refs',
                 self.root / '.git/hooks', self.root / 'progress', self.root / '.harness']
        files = [self.root / rules.LIST, self.root / 'outcomes', self.root / 'ran', self.world / 'ran']
        return {p: p.read_bytes() for p in [*files, *(p for path in paths for p in path.rglob('*'))] if p.is_file()}

    def kept(self):
        root = self.root
        spec = rules.spec(root)
        rules.listing(root, dict(rules.FEATURE, spec_approval=rules.approved(spec)))
        document(root / rules.PROOF, rules.START)
        document(root / rules.MANIFEST, dict(quality_checks=[CHECK]))
        put(root / '.git/info/exclude', b'/.harness/\n/ran\n')
        self.head = fs.commit(self.world, fs.CATALOGUE, 'specs', rules.LIST, rules.PROOF, rules.MANIFEST)
        fs.quiet(self.world, 'branch', 'topic')
        begin = self.call(['proof-run', 'begin', root], 0).stdout.decode().strip()
        self.assertEqual(begin, 'began ' + self.head)
        self.call(['proof-run', 'end', root, begin, '0', '--full'], 0)
        self.assertTrue(json.loads((root / '.git/smff/checks.json').read_bytes()))
        document(self.world / RESULTS, {self.head: dict(result='pass', judge='commit', program=fs.A,
                                                        tree=fs.head(self.world, 'HEAD^{tree}'))})
        self.assertIn(b'[PASS]', self.call(['verify', '--root', root, '--status'], 0).stdout)
        self.assertEqual(self.call(['workflow-check', '--root', root], 0).stderr, b'')
        project = ['project-checks', '--root', root]
        self.call(project, 0)
        self.assertIn('unit', json.loads((root / CACHE).read_bytes()))
        (root / 'ran').unlink()
        self.call(project, 0)
        self.assertFalse((root / 'ran').exists(), 'the pass should be reusable with the right program')
        return begin

    def refused(self, began, why):
        before = self.snapshot()
        for args in forms(self.root, began):
            with self.subTest(reason=why, command=args[0], args=args[3:]):
                reply = '--reply-json' in args
                one = args[0] == 'on-edit'
                said = self.call(args, 0 if reply else 1 if one else 2)
                self.assertEqual(said.stdout, b'{}\n' if reply else b'')
                self.assertIn(why.encode(), said.stderr)
                self.assertNotIn(b'panic', said.stderr)
                self.assertEqual(self.snapshot(), before)
        # A failed run revokes the old pass even when the caller must be refused.
        saved = self.root / '.git/smff/checks.json'
        records = json.loads(before[saved])
        others = {key: row for key, row in records.items() if row['commit'] != self.head}
        self.assertEqual(len(records) - len(others), 1)
        for status in ('1', '7'):
            with self.subTest(command='proof-run', status=status):
                saved.write_bytes(before[saved])
                said = self.call(['proof-run', 'end', self.root, began, status], 2)
                self.assertIn(why.encode(), said.stderr)
                self.assertEqual(json.loads(saved.read_bytes()), others)
                self.assertEqual(said.stdout, b'\n')
                self.assertEqual(self.snapshot(), {**before, saved: saved.read_bytes()})

    def test_r5_kept_input_changed(self):
        self.kept()
        root = self.root
        for index, name in enumerate(('phase-checks', 'on-edit', 'project-checks')):
            with self.subTest(command=name):
                put(root / 'a.txt', str(index).encode())
                args = ['--file', 'a.txt'] if name == 'on-edit' else []
                said = self.call([name, '--root', root, *args], 0)
                self.assertNotIn(b'inputs unchanged', said.stdout + said.stderr)
                self.assertTrue((root / 'ran').is_file(), said)
                (root / 'ran').unlink()

    def test_r5_another_program(self):
        began = self.kept()
        put(self.root / fs.SOURCE, (fs.B + '\n').encode())
        fs.record(self.root)
        self.refused(began, 'needs the program ' + fs.B)

    def test_r5_cut(self):
        began = self.kept()
        document(self.root / JOURNAL, dict(state='started'))
        self.refused(began, 'was cut and not finished')

    def test_r4_r5_unseen(self):
        began = self.kept()
        journal = self.root / JOURNAL
        journal.parent.mkdir(parents=True)
        os.mkfifo(journal)
        self.refused(began, 'journal cannot be used')

    def dead(self):
        with sp.Popen(['true']) as child:
            self.assertEqual(child.wait(timeout=3), 0)
        self.env['HARNESS_CHECK_SESSION'] = str(child.pid)
        return f'the supervisor of this run is gone: HARNESS_CHECK_SESSION={child.pid}\n'

    def test_r8_supervisor(self):
        self.kept()
        gone = self.dead()
        before = self.snapshot()
        for args, label, code in [
            (['project-checks', '--root', self.root], 'project-checks (required)', 1),
            (['phase-checks', '--root', self.root, '--json'], 'continuous checks', 1),
            (['check-turn', 'touch', 'ran'], 'check resources', 2),
            *[(['on-edit', '--root', self.root, '--file', 'a.txt', *reply], 'continuous checks', 0 if reply else 1)
              for reply in ([], ['--reply-json'], ['--re'])],
        ]:
            with self.subTest(args=args):
                said = self.call(args, code)
                self.assertEqual(said.stdout, b'{}\n' if not code else b'')
                self.assertEqual(said.stderr, f'[FAIL] {label}: {gone}'.encode())
                self.assertEqual(self.snapshot(), before)

    def test_r8_outside_planner(self):
        began = self.kept()
        gone = self.dead()
        for args in (['proof-run', 'begin', self.root], ['workflow-check', '--root', self.root],
                     ['suggest-checks', '--root', self.root], ['verify', '--root', self.root, '--status'],
                     ['integrate', '--root', self.root, '--status']):
            with self.subTest(args=args):
                said = self.call(args, 0)
                self.assertNotIn(gone.encode(), said.stderr)
                if args[0] == 'proof-run':
                    self.assertEqual(said.stdout.decode().strip(), began)
        worker = self.call(['check-worker', 'setsid', 'true'], 2)
        self.assertEqual(worker.stderr, b'no check-worker channel\n')

    def test_r7_r8_verify_session(self):
        check = b'#!/bin/sh\necho checking-session\ntest -z "${HARNESS_CHECK_SESSION+x}"\n'
        head = fs.commit(self.world, *fs.start(self.root, check=check))
        self.dead()
        verify = ['verify', '--root', self.root]
        self.call([*verify, '--queue'], 0)
        self.assertEqual([x['commit'] for x in json.loads((self.world / 'verify/queue.json').read_bytes())], [head])
        self.call([*verify, '--drain'], 0)
        self.assertIn('checking-session', self.log())
        self.assertEqual(self.record()['result'], 'pass')

    def test_r2_r8_stop(self):
        self.env.pop('HARNESS_CHECK_SESSION', None)
        stop = 'test "$PPID" = "$HARNESS_CHECK_SESSION" && kill -TERM "$PPID"'
        said = self.call(['check-turn', 'sh', '-c', stop], 143)
        self.assertEqual((said.stdout, said.stderr), (b'', b''))

    def test_r11_incomplete(self):
        path = checkout()[0] / 'smff/src/entries.rs'
        original = path.read_text()
        try:
            path.write_text(original.replace('"verify", Gate', '"verify", Hook'))
            build()
            self.assertEqual(self.call(['--version'], 0).stdout, f'smff {fs.A}\n'.encode())
            self.assertIn(b'inconsistent command classes', self.call(['on-agent'], 2).stderr)
        finally:
            path.write_text(original)
            build()

    def test_r2_root_streams_and_bytes(self):
        for args in (['proof-run', '--root', self.root, 'begin'], ['check-turn', '--root', self.root, 'touch', 'ran']):
            self.call(args, 2)
        self.assertFalse((self.root / 'ran').exists())
        turn = ['check-turn', 'sh', '-c', 'echo out; echo err >&2; exit 7']
        said = self.call(turn, 7)
        self.assertEqual((said.stdout, said.stderr), (b'out\n', b'err\n'))
        for args in ([b'bad-\xff'], ['--version', 'more']):
            said = self.call(args, 2)
            self.assertEqual(said.stdout, b'')
            self.assertIn(b'smff does not serve', said.stderr)
            self.assertNotIn(b'panic', said.stderr)
        for name in ('workflow-check', 'project-checks', 'phase-checks', 'verify', 'integrate'):
            said = self.call([name, '--root', self.root, b'--bad=\xff'], 2)
            self.assertEqual(said.stdout, b'')
            self.assertNotIn(b'panic', said.stderr)
            self.assertIn(b'--bad', said.stderr)

    def test_r2_closed_pipes(self):
        reader, writer = os.pipe()
        os.close(reader)
        self.addCleanup(os.close, writer)
        for args, code in [(['--version'], 2), (['proof-run', 'begin', self.root], 2),
                           (['workflow-check', '--root', self.root], 1),
                           (['phase-checks', '--root', self.root, '--json'], 1),
                           (['verify', '--root', self.root, '--status'], 2),
                           (['integrate', '--root', self.root, '--status'], 2)]:
            with self.subTest(args=args):
                said = self.call(args, code, stdout=writer)
                self.assertNotIn(b'panic', said.stderr)
        for args in (['unknown'], ['project-checks', '--bad'], ['workflow-validate']):
            self.assertEqual(self.call(args, 2, stderr=writer).stdout, b'')
        self.call(['project-checks', '--root', self.root, '--group', 'none'], 1, stderr=writer)
        for name in ('verify', 'integrate'):
            # Phase 22 owns the two remaining usage diagnostics.
            file = 'verify_cli' if name == 'verify' else 'integrate_queue'
            usage = (ROOT / f'rs/factory/src/{file}.rs').read_text()
            code = 101 if 'eprintln!' in usage else 2
            self.assertEqual(self.call([name, '--bad'], code, stderr=writer).stdout, b'')


if __name__ == '__main__':
    if sys.argv[1:] == ['--mutations']:
        runpy.run_path(str(HERE.with_suffix('.mutations.py')), run_name='__main__')
    elif sys.argv[1:] == ['--program']:
        unittest.main(argv=[sys.argv[0], 'Release'])
    else:
        unittest.main(defaultTest=['Entries', 'Managed', 'Recorded.test_r5_r6_installation', 'Gates'])
