"""FEAT-024 T20, R4, R5, R8, R9. The hook of an edit never bothers: what fails, what is taken by others, and two edits at once."""
import fcntl
import json
import os
from pathlib import Path
import select
import shutil
import subprocess as sp
import tempfile
import time

import unittest

import test_rs_checks_edit as edit
import test_rs_checks_phase as phase
import unseen
from test_rs_checks_edit import EDIT, LINT, PENDING, STAMP, STATE, event
from test_rs_checks_phase import NESTED, fifo
from test_rs_checks_quality import CACHE, CHECKOUT, MANIFEST, MODULES, SOURCE, setup, write

setUpModule = edit.setUpModule
WHOLE = '## One\n- [x] T1 a\n'
TASKS = 'specs/one/tasks.md'


class More(edit.Case):
    def make(self, *args, **more):
        super().make(*args, **more)
        setup(self.root, dict(EDIT, id='lint', command=LINT, paths=['*.txt']))
        write(self.root / 'a.txt', 'bad')

    def quiet(self, *args, why='', by_hand=1, **more):
        """The two forms of a failure: the reason and its code by hand, and only {} and 0 for a CLI."""
        done = self.edit(*args, code=by_hand, **more)
        self.assertEqual(done.stdout, '')
        self.assertIn(why, done.stderr)
        done = self.edit(*args, '--reply-json', **more)
        self.assertEqual(done.stdout, '{}\n')
        self.assertIn(why, done.stderr)
        return done

    def test_r5_r9_the_program_is_asked_before_anything(self):
        self.make()
        write(self.root / TASKS, WHOLE)
        planted = [(SOURCE, 'b' * 64 + '\n', 'needs the program'), (SOURCE, '', ''),
                   ('.harness/backups/1/journal.json', '{"state": "started"}', 'was cut')]
        for name, text, why in planted:
            before = (self.root / name).read_text() if (self.root / name).exists() else None
            write(self.root / name, text)
            tree = {p: p.stat().st_mtime_ns for p in self.root.rglob('*')}
            for args in (['--file', 'a.txt', '--file', TASKS], ['--changed']):
                self.quiet(*args, why=why)
            # The event is not read either: its writer never ends.
            for args, code in ((['--hook-input'], 1), (['--hook-input', '--reply-json'], 0)):
                job = self.spawn([*edit.GATE, *args])
                until = time.monotonic() + 20
                while job.poll() is None and time.monotonic() < until:
                    time.sleep(.01)
                self.assertEqual(job.returncode, code)
                self.assertEqual(job.stdout.read(), b'' if code else b'{}\n')
            self.assertEqual({p: p.stat().st_mtime_ns for p in self.root.rglob('*')}, tree)
            if before is None:
                (self.root / name).unlink()
            else:
                write(self.root / name, before)
        self.assertEqual(self.edit('--file', 'a.txt', code=2).stdout, '')

    def test_r5_a_worktree_of_another_program(self):
        tree = self.topic(dict(EDIT, id='lint', command=LINT, paths=['*.txt']))
        write(tree / 'a.txt', 'bad')
        write(tree / '.harness/backups/1/journal.json', dict(state='started'))
        self.quiet('--file', 'a.txt', '--file', str(tree / 'a.txt'), why='was cut', by_hand=2)
        self.assertEqual((self.ran(), self.ran(tree)), (['a.txt'] * 2, []), 'only that one is left without its checks')
        self.assertEqual(self.pending(), [str(tree / 'a.txt'), 'a.txt'])

    def test_r6_a_program_that_changes_settles_nothing(self):
        self.make()
        write(self.root / PENDING, dict(files=['a.txt']))
        setup(self.root, dict(EDIT, id='swap', command=['sh', '-c', 'exit 0'], cache=False), hooks=[dict(event='on_code_edit')])
        self.hook(f'echo b > {SOURCE}')
        self.quiet('--file', 'a.txt', why='source')
        self.assertEqual(self.pending(), ['a.txt'])

    def test_r4_r9_what_is_broken(self):
        self.make()
        for data in ('', '{', 'not json', '[]', '3', '"a.txt"', 'null', '{"tool_input": {"file_path": "a.txt"}'):
            self.quiet('--hook-input', data=data, why='[WARN] the event is not a JSON object', by_hand=0)
        for data in ('{"tool_input": [1]}', '{"tool_input": "a.txt"}'):
            self.quiet('--hook-input', data=data, why='tool_input', by_hand=0)
        for data in ('{"tool_input": {"file_path": 3}}', '{"tool_input": {"file_path": ["a.txt"]}}'):
            self.quiet('--hook-input', data=data, why='file_path', by_hand=0)
        self.assertEqual((self.ran(), self.pending()), ([], None), 'the clock runs, and nothing changed')
        later = time.time() + 9
        os.utime(self.root / 'a.txt', (later, later))
        self.edit('--hook-input', code=2)
        self.assertEqual((self.ran(), self.pending()), (['a.txt'], ['a.txt']), 'as --changed')
        (self.root / PENDING).unlink()
        for args in (['--nothing'], ['--file'], ['--json'], ['--workdir', '.'], ['a.txt'], ['--reply-json=1']):
            self.assertEqual(self.edit(*args, code=0 if '=' in args[0] else 2).stdout, '{}\n' if '=' in args[0] else '')
            self.assertEqual(self.edit(*args, '--reply-json').stdout, '{}\n', args)
        for short in ('--re', '--reply'):
            self.assertEqual(self.edit(short, '--root', 'gone').stdout, '{}\n')
        for text, why in (('{', 'agentic.json'), ('{"quality_checks": 3}', 'quality_checks'), ('{"hooks": 3}', 'hooks'),
                          ('{"quality_checks": [{"id": "a", "when": ["edit"], "command": "ls"}]}', 'command')):
            write(self.root / MANIFEST, text)
            self.quiet('--file', 'a.txt', why=why)
        setup(self.root, dict(EDIT, id='lint', command=LINT, paths=['*.txt']))
        write(self.root / TASKS, '## One\n- [x] a\n- [')
        self.quiet('--file', TASKS, why='is cut', by_hand=2)

    def test_r4_what_cannot_be_seen(self):
        self.make('normal')
        write(self.root / 'closed/a.txt', 'bad')
        (self.root / 'closed').chmod(0)
        try:
            self.quiet('--file', 'closed/a.txt', why='closed', by_hand=2)
        finally:
            (self.root / 'closed').chmod(0o700)
        shutil.rmtree(self.root / 'closed')
        (self.root / PENDING).unlink()
        # What was found before is lost with a note: the edit itself is still checked.
        for text in ('{', '[]'):
            write(self.root / PENDING, text)
            self.assertIn('is lost', self.edit('--file', 'a.txt', code=2).stderr)
            self.assertEqual(self.pending(), ['a.txt'])
        # A list that cannot be made leaves the clock where it was.
        self.edit('--changed', code=2)
        os.utime(self.root / STAMP, ns=(10**18, 10**18))
        fake = self.world / 'bin/git'
        real = shutil.which('git', path=self.env['PATH'])
        write(fake, f'#!/bin/sh\ncase "$*" in "ls-files -co"*) exit 9;; esac\nexec {real} "$@"\n', 0o755)
        (self.root / PENDING).unlink()
        self.quiet('--changed', why='[FAIL] continuous checks', PATH=f'{self.world}/bin:{self.env["PATH"]}')
        self.assertEqual((self.root / STAMP).stat().st_mtime_ns, 10**18)
        self.edit('--changed', code=2)

    def locks(self):
        return Path(self.env['TMPDIR']) / f'harness-checks-{os.getuid()}'

    def test_r9_the_folder_of_the_locks(self):
        self.make()
        self.env.pop('HARNESS_CHECK_SESSION')
        folder = self.locks()
        shutil.rmtree(folder, ignore_errors=True)
        write(folder, 'a file')
        self.quiet('--file', 'a.txt', why='harness-checks')
        folder.unlink()
        folder.mkdir()
        folder.chmod(0o777)
        self.quiet('--file', 'a.txt', why='unsafe check lock directory')
        self.assertEqual(self.ran(), [])
        folder.rmdir()
        self.edit('--file', 'a.txt', code=2)
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700, 'its known side effect')

    def test_r9_it_waits_for_no_turn(self):
        self.make()
        self.env.pop('HARNESS_CHECK_SESSION')
        self.env['HARNESS_CHECK_WAIT_SECONDS'] = '15'
        hooks = [dict(event='on_phase_complete'), dict(event='on_code_edit')]
        self.hook('echo "$1" >> ran')
        checks = [dict(EDIT, id='lint', command=LINT, paths=['*.txt']),
                  dict(when=['phase'], id='unit', command=['sh', '-c', 'echo unit >> ran'], paths=['*.txt'])]
        setup(self.root, *checks, hooks=hooks)
        write(self.root / 'a.txt', 'good')
        write(self.root / TASKS, WHOLE)
        self.locks().mkdir(mode=0o700, exist_ok=True)
        with open(self.locks() / 'checks.gate', 'w') as gate:
            fcntl.flock(gate, fcntl.LOCK_EX)
            began = time.monotonic()
            for _ in range(2):
                done = self.edit('--file', 'a.txt', '--file', TASKS)
                self.assertNotIn('advisory', done.stderr)
                self.assertIn('[SKIP] lint a.txt: no free checks slot', done.stderr)
                self.assertIn('phase complete in one: One\n[SKIP] the checks here: no free checks slot', done.stderr)
                self.assertEqual((self.ran(), self.pending()), (['on_code_edit'], ['a.txt', TASKS]))
            self.assertEqual(self.edit('--file', 'a.txt', '--reply-json').stdout, '{}\n')
            self.assertLess(time.monotonic() - began, 30)
            self.ran()
        self.assertIn('phase complete in one: One', self.edit('--changed').stderr)
        self.assertEqual((sorted(self.ran()), self.pending()), (sorted(['a.txt', 'on_code_edit', 'unit', 'on_phase_complete']), []))
        self.assertEqual(self.edit('--file', TASKS).stderr, '')

    def test_r9_a_plan_waits_for_no_turn(self):
        self.make()
        self.env.pop('HARNESS_CHECK_SESSION')
        self.env['HARNESS_CHECK_WAIT_SECONDS'] = '15'
        setup(self.root, check_plan=dict(enabled=True))
        write(self.root / 'script.json', dict(items=[], end=True))
        write(self.root / TASKS, WHOLE)
        prefix = [phase.PROBE, 'on-edit', '--root', '.']
        self.locks().mkdir(mode=0o700, exist_ok=True)
        with open(self.locks() / 'checks.gate', 'w') as gate:
            fcntl.flock(gate, fcntl.LOCK_EX)
            self.assertIn('the checks of the phase: no free', self.edit('--file', TASKS, prefix=prefix).stderr)
        self.assertEqual(self.edit('--changed', prefix=prefix).stderr, 'phase complete in one: One\n')
        self.assertEqual(json.loads((self.root / STATE).read_bytes()), dict(one=['One']))

    def test_r8_r9_two_edits_at_once(self):
        self.make()
        ready = fifo(self, 'ready')
        go = ['sh', '-c', 'echo "$0" >> ran; echo go > ready; read code; exit "$code"', 'unit']
        setup(self.root, dict(when=['phase'], id='unit', command=go, paths=['*.txt']),
              dict(EDIT, id='lint', command=['sh', '-c', 'exit 1'], paths=['b.txt']))
        write(self.root / TASKS, WHOLE)
        write(self.root / 'b.txt', 'b')
        write(self.root / PENDING, dict(files=['c.txt']))
        write(self.root / 'c.txt', 'c')
        first = self.spawn([*edit.GATE, '--file', TASKS])
        self.assertTrue(select.select([ready], [], [], 60)[0])
        os.read(ready, 3)
        self.assertEqual(self.edit('--file', TASKS).stderr, '', 'the phase is of the first one')
        self.edit('--file', 'b.txt', code=2)
        self.assertEqual(self.pending(), ['b.txt'])
        first.communicate(b'1\n', timeout=60)
        self.assertEqual((first.returncode, self.ran()), (2, ['unit']))
        self.assertEqual(self.pending(), ['b.txt', 'c.txt', TASKS], 'what each one found')

    def test_r8_what_another_edit_finds_in_the_same_file(self):
        self.make()
        ready = fifo(self, 'ready')
        write(self.root / PENDING, dict(files=[]))
        setup(self.root, dict(EDIT, id='slow', command=['sh', '-c', 'echo go > ready; read code; exit "$code"'], paths=['a.txt']))
        first = self.spawn([*edit.GATE, '--file', 'a.txt'])
        self.assertTrue(select.select([ready], [], [], 60)[0])
        os.read(ready, 3)
        write(self.root / PENDING, dict(files=['a.txt']))
        first.communicate(b'0\n', timeout=60)
        self.assertEqual((first.returncode, self.pending()), (0, ['a.txt']))

    def test_r8_many_edits_at_once(self):
        self.make()
        setup(self.root, dict(when=['phase'], id='unit', command=['sh', '-c', 'echo unit >> ran'], cache=False, paths=['*.txt']))
        write(self.root / TASKS, WHOLE)
        jobs = [self.spawn([*edit.GATE, '--file', TASKS]) for _ in range(8)]
        said = [job.communicate(timeout=60)[1] for job in jobs]
        self.assertEqual((sum(b'phase complete' in one for one in said), self.ran()), (1, ['unit']), said)

    def test_r2_a_project_in_a_folder_of_its_repository(self):
        self.make()
        home = self.world / 'whole'
        shutil.copytree(self.root, home / 'app')
        for args in (['init', '-q', '-b', 'main', str(home)], ['-C', str(home), 'add', '-f', 'app/a.txt'],
                     ['-C', str(home), 'commit', '-qm', 'one'], ['-C', str(home), 'worktree', 'add', '-q', '-b', 'x/one', str(self.world / 'side')]):
            self.git(*args)
        self.root, tree = home / 'app', self.world / 'side/app'
        write(self.world / 'side/a.txt', 'bad')
        write(tree / TASKS, WHOLE)
        for files in ([tree / 'a.txt'], [self.world / 'side/a.txt'], [home / 'b.txt'], [tree / TASKS], ['a.txt', tree / 'gone/x.txt'], ['.']):
            with self.subTest(files=files):
                self.both([self.root, tree], *[part for file in files for part in ('--file', str(file))])
        # The spec stays in the project: its phase is checked where the feature is built.
        write(self.root / TASKS, WHOLE)
        (self.root / STATE).unlink()
        self.assertIn(f'(checks run in {tree})', self.edit('--file', TASKS, code=2).stderr)

    def test_r4_a_worktree_that_git_does_not_list(self):
        tree = self.topic(dict(EDIT, id='lint', command=LINT, paths=['*.txt']))
        moved = self.world / 'moved'
        tree.rename(moved)
        write(moved / 'a.txt', 'bad')
        self.quiet('--file', str(moved / 'a.txt'), why='that Git does not list', by_hand=2)
        self.git('worktree', 'repair', str(moved))
        self.edit('--file', str(moved / 'a.txt'), code=2)

    def test_r2_a_name_that_is_also_a_pattern(self):
        self.make()
        for name in ('[id].txt', 'a[!b]*.txt', 'what?.txt'):
            write(self.root / name, 'good')
            self.edit('--file', name)
            write(self.root / name, 'bad')
            self.assertIn(f'found in {name}', self.edit('--file', name, code=2).stderr, name)
            (self.root / name).unlink()

    def test_r9_nobody_reads_its_answer(self):
        self.make()
        for args, code in ((['--reply-json'], 0), ([], 2)):
            out, into = os.pipe()
            os.close(out)
            done = sp.run([*edit.GATE, '--file', 'a.txt', *args], cwd=self.root, env=self.env, stdout=into, stderr=into, timeout=60)
            os.close(into)
            self.assertEqual(done.returncode, code)
        shut = 'exec "$@" >&- 2>&- <&-'
        done = sp.run(['sh', '-c', shut, 'sh', *edit.GATE, '--file', 'a.txt', '--reply-json'], cwd=self.root, env=self.env, timeout=60)
        self.assertEqual(done.returncode, 0)

    def test_r4_unseen(self):
        writes = {CACHE: 'empty cache', '.harness/.gitignore': 'cache directory', STATE: 'which phases were said', PENDING: 'what was found',
                  STAMP: 'the clock'}
        presence = {CHECKOUT: dict.fromkeys(('file', 'oversize', 'fifo'), 'Only marks the framework checkout by presence.'),
                    MODULES: dict.fromkeys(unseen.FAULTS, 'No check of these asks for a module.')}
        with tempfile.TemporaryDirectory() as place:
            cases = []
            for n, (broken, args, data) in enumerate([
                    ('a.txt', ['--file', 'a.txt'], ''), ('hooks/run-hooks.sh', ['--hook-input'], event('b.txt')),
                    (TASKS, ['--file', TASKS], ''), (None, ['--file', 'good.txt'], ''), (None, ['--hook-input'], event('b.txt'))]):
                tree = Path(place).resolve() / str(n)
                lint = dict(EDIT, id='a', command=['grep', '-q', 'good', '{file}'], paths=['*.txt'])
                hooks = []
                if data:
                    lint['cache'], hooks = False, [dict(event='on_code_edit')]
                    write(tree / 'hooks/run-hooks.sh', f'#!/bin/sh\nexit {int(broken == "hooks/run-hooks.sh")}\n', 0o755)
                setup(tree, lint, dict(when=['phase'], id='unit', command=['false']), hooks=hooks)
                file = args[-1] if args[0] == '--file' else 'b.txt'
                write(tree / file, WHOLE if file == TASKS else 'bad' if broken == file else 'good')
                case = dict(project=tree, writes=writes, env=NESTED, args=args, stdin=data)
                case.update(dict(decides=broken, expected_exit=dict(code=2, reason='broken')) if broken else
                            dict(may_unsee=presence))
                cases.append(case)
            self.assertGreater(unseen.check(edit.GATE, cases, timeout=60), 60)


if __name__ == '__main__':
    unittest.main()
