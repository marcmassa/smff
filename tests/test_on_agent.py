"""FEAT-023, R3, R6, R8 and R10. `on-agent` as a project has it: `bootstrap.sh`, the launcher and the real program, built as a person builds it.

The project of before is made with the files that the switch changed or took away, kept in tests/kept: `bootstrap.sh` and the Python of the
hook. It is what the times are compared with, and what is updated. What the program does with each input is in test_rs_log.py.
"""
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

import real_program
from program_support import BOOT, PROGRAM, ProgramTest, ROOT, digest, finish, script, start

LIB = ROOT / '.agents/lib'
sys.path.insert(0, str(LIB))
import panel_hooks  # noqa: E402

KEPT = ROOT / 'tests/kept'
CATALOGUE, PYTHON, BOOTSTRAP = '.agents/schemas/modules.json', '.agents/lib/agent_events.py', '.agents/bootstrap.sh'
INVENTORY, LOG = '.harness/installed.json', '.git/smff/activity.jsonl'
EVENT = '{"hook_event_name": "SessionStart", "session_id": "one", "source": "startup", "model": "invented"}'
HOOK = ('on-agent', '--hook-input', '--agent', 'claude-code')
PAIRS = 40
made = None


class Made(ProgramTest):
    """Made once: the program in a store, a release of this checkout, and the projects of before."""

    def runTest(self):
        pass

    def make(self):
        self.setUp()
        self.program = real_program.build(self.store)
        self.checkout_ = self.template()
        self.release = self.export('release')
        catalogue = json.loads((self.checkout_ / CATALOGUE).read_text())
        catalogue['modules']['insight']['paths'].append(PYTHON)
        catalogue['modules']['program']['paths'] = ['.agents/program/']
        (self.checkout_ / CATALOGUE).write_text(json.dumps(catalogue, indent=2) + '\n')
        shutil.copy2(KEPT / 'agent_events.py', self.checkout_ / PYTHON)
        self.commit(self.checkout_)
        self.projects = {names: self.before(names) for names in ('insight', 'factory')}
        return self

    def export(self, name, *args):
        self.command(self.checkout_, BOOT, 'export', self.root / name, *args)
        return self.root / name

    def before(self, names):
        """The new `bootstrap.sh` exports it, and then it gets the one of before, also in its inventory."""
        project = self.export(names, '--modules', names)
        shutil.copy2(KEPT / 'bootstrap.sh', project / BOOTSTRAP)
        record = json.loads((project / INVENTORY).read_text())
        record['files'][BOOTSTRAP]['sha256'] = digest(project / BOOTSTRAP)
        (project / INVENTORY).write_text(json.dumps(record))
        return project


def setUpModule():
    global made
    case = Made()
    unittest.addModuleCleanup(case.doCleanups)
    made = case.make()


class HookTest(ProgramTest):
    def setUp(self):
        super().setUp()
        shutil.copytree(made.store, self.store)

    def project(self, names='insight', name='project'):
        project = Path(shutil.copytree(made.projects[names], self.root / name, symlinks=True))
        self.git(project, 'init', '-q')
        return project

    def update(self, operation, project, *args):
        return self.command(self.root, sys.executable, LIB / 'update.py', '--release', made.release, operation, project, *args).stdout

    def updated(self, names='insight', name='project', *args):
        project = self.project(names, name)
        self.notes = json.loads(self.update('plan', project, '--json', *args)).get('notes', [])
        self.update('apply', project, '--plan', json.loads(self.update('plan', project, '--json', *args))['plan_digest'], *args)
        return project

    def hook(self, project, given=EVENT):
        """Milliseconds of one run, which never says a word nor fails. The limit is of a timer: with `timeout`, Python looks for the end of
        a process that closed its output only from time to time, up to 32 ms after it."""
        before = time.monotonic()
        with subprocess.Popen([BOOT, *HOOK], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=project, env=self.env,
                              text=True, start_new_session=True) as process:
            limit = threading.Timer(20, os.killpg, (process.pid, signal.SIGKILL))
            limit.start()
            try:
                said = process.communicate(given)
                took = (time.monotonic() - before) * 1000
            finally:
                limit.cancel()
        self.assertEqual((process.returncode, *said), (0, '', ''))
        return took

    def lines(self, project):
        log = project / LOG
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def receipt(self):
        [receipt] = self.store.glob('*.*')
        return receipt

    def lost(self, project):
        """What the panel says of the log of a project: None when it can be written."""
        with mock.patch.dict(os.environ, self.env, clear=True):
            return (panel_hooks.unkept(str(project), {}) or [None])[0]


class FirstSwitchTests(HookTest):
    def test_r10_the_same_line_in_half_the_time_or_less(self):
        """In pairs, up to three times. In a CI, 0.6."""
        limit = 0.6 if os.getenv('CI') else 0.5
        del self.env['PYTHONDONTWRITEBYTECODE']
        python, rust = self.project(name='python/project'), self.updated('insight', 'rust/project')
        self.assertEqual(((python / PYTHON).exists(), (rust / PYTHON).exists()), (True, False))
        for project in (python, rust):
            self.hook(project)
        self.assertTrue([*(python / '.agents/lib/__pycache__').glob('optional.*.pyc')])
        for turn in range(1, 4):
            pairs = [(self.hook(python), self.hook(rust)) for _ in range(PAIRS)]
            before, now = map(statistics.median, zip(*pairs))
            said = f'on-agent, median of {PAIRS}: {before:.1f} ms, in Rust {now:.1f} ({now / before:.2f})'
            print(said)
            if now <= before * limit:
                break
        lines = self.lines(python)
        for line in lines + self.lines(rust):
            self.assertRegex(line.pop('at'), r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
            self.assertEqual(line, lines[0])
        self.assertEqual((lines[0]['event'], lines[0]['agent']), ('session started', 'claude-code'))
        self.assertEqual([len(self.lines(project)) for project in (python, rust)], [PAIRS * turn + 1] * 2, 'lines')
        self.assertLessEqual(now, before * limit, said)

    def test_r6_a_project_of_today_with_insight_and_without_it(self):
        project = self.updated()
        self.assertEqual([note for note in self.notes if 'Rust' in note], [])
        self.hook(project)
        self.assertEqual(len(self.lines(project)), 1)
        self.assertFalse((project / PYTHON).exists())
        self.assertTrue((project / PROGRAM / 'run.sh').exists())
        without = self.updated('factory', 'without')
        self.assertEqual([note for note in self.notes if 'Rust' in note], [])
        self.hook(without)
        self.assertEqual(self.lines(without), [])
        self.assertTrue((without / PROGRAM / 'run.sh').exists(), 'the launcher is of the core')
        shutil.rmtree(self.store)
        self.updated(name='no program')
        [note] = [note for note in self.notes if 'Rust' in note]
        self.assertIn('./rs/build.sh', note)
        self.updated('factory', 'nor insight')
        self.assertEqual([note for note in self.notes if 'Rust' in note], [])

    def test_r10_the_python_that_a_person_changed_and_kept_is_not_called(self):
        project = self.project()
        with (project / PYTHON).open('a') as file:
            file.write('# mine\n')
        self.update('keep', project, PYTHON)
        self.update('apply', project, '--plan', json.loads(self.update('plan', project, '--json'))['plan_digest'])
        self.assertTrue((project / PYTHON).exists())
        self.hook(project)
        self.assertEqual(len(self.lines(project)), 1, 'the program is called, though that file is here')
        self.receipt().unlink()
        self.hook(project)
        self.assertEqual(len(self.lines(project)), 1)

    def test_r10_the_panel_says_that_it_records_only_where_the_program_can_run(self):
        before, now, without = self.project(name='before'), self.updated(name='now'), self.updated('factory', 'without')
        self.assertEqual([self.lost(project) for project in (before, now, without)], [None, None, 'insight'])
        marks = lambda: panel_hooks.marks(str(now))  # noqa: E731
        with mock.patch.dict(os.environ, self.env, clear=True):
            seen = marks()
            self.receipt().rename(self.root / 'receipt')
            self.assertNotEqual(marks(), seen, 'the page would go on with the answer of before')
        self.assertEqual([self.lost(project) for project in (before, now, without)], [None, 'program', 'insight'])
        self.hook(now)
        self.assertEqual(self.lines(now), [])
        (self.root / 'receipt').rename(self.store / f'{real_program.asked(now)}.{self.target()}')
        self.assertIsNone(self.lost(now))
        launcher = now / PROGRAM / 'run.sh'
        script(launcher, f'#!/bin/bash\ntouch {shlex.quote(str(self.root / "ran"))}\n' + launcher.read_text())
        self.assertEqual(self.lost(now), 'program', 'the hook does not use a launcher that was changed')
        self.assertFalse((self.root / 'ran').exists(), 'the panel ran a file of the project')
        self.hook(now)
        self.assertEqual((self.lines(now), (self.root / 'ran').exists()), ([], False))
        (now / INVENTORY).unlink()  # nothing says now how that launcher was
        self.assertEqual(self.lost(now), 'program')
        self.assertFalse((self.root / 'ran').exists(), 'the panel ran a file of the project')

    def test_r10_a_record_that_git_ignores(self):
        """A clone or a worktree has no record then, and the hook does nothing in it: the plan says it, and the way out."""
        project = self.project()
        (project / '.gitignore').write_text('.harness/\n')
        self.commit(project)
        said = json.loads(self.update('plan', project, '--json'))
        [note] = [note for note in said['notes'] if 'Git ignores' in note]
        order = f'git -C {shlex.quote(str(project))} add -f {INVENTORY}'
        self.assertTrue(note.endswith(': ' + order), note)
        self.update('apply', project, '--plan', said['plan_digest'])
        self.commit(project)
        self.git(project, 'worktree', 'add', '-q', self.root / 'tree', '-b', 'tree')
        self.hook(self.root / 'tree')
        self.assertEqual((self.lines(project), self.lost(self.root / 'tree')), ([], 'program'))
        self.command(self.root, 'bash', '-c', order)
        self.commit(project)
        self.git(self.root / 'tree', 'merge', '-q', '--ff-only', self.git(project, 'rev-parse', 'HEAD'))
        self.hook(self.root / 'tree')
        self.assertEqual((len(self.lines(project)), self.lost(self.root / 'tree')), (1, None))
        self.assertEqual([note for note in json.loads(self.update('plan', project, '--json')).get('notes', []) if 'Git ignores' in note], [])

    def test_r10_the_panel_never_says_yes_when_the_hook_writes_no_line(self):
        project = self.updated()
        catalogue = json.loads((project / CATALOGUE).read_text())
        insight = catalogue['modules']['insight']
        deaf = json.dumps({**catalogue, 'modules': {**catalogue['modules'], 'insight': {**insight, 'listeners': []}}})
        other = next(path for path in insight['paths'] if path.endswith('.md'))
        old, log = (KEPT / 'bootstrap.sh').read_text(), project / LOG
        for path, make, reason in ((BOOTSTRAP, lambda place: place.chmod(0o644), 'unreadable'), (other, lambda place: (place.unlink(), place.mkdir()), 'insight')):
            with self.subTest(path, how='rights or kind'):
                place = project / path
                whole = place.read_bytes()
                make(place)
                self.assertEqual(self.lost(project), reason)
                if place.is_dir():
                    place.rmdir()
                place.write_bytes(whole)
                place.chmod(0o755)
                self.assertIsNone(self.lost(project))
        for path, text, reason in ((INVENTORY, None, 'program'), (other, None, 'insight'), (CATALOGUE, deaf, 'insight'), (BOOTSTRAP, old, 'version'),
                                   ('.agents/agentic.json', '{', 'unreadable'), ('.agents/agentic.json', '[]', 'unreadable')):
            with self.subTest(path, text=text and text[:9]):
                place = project / path
                whole = place.read_bytes()
                place.unlink() if text is None else place.write_text(text)
                self.hook(project)
                self.assertEqual((self.lines(project), self.lost(project)), ([], reason))
                place.write_bytes(whole)
        for name, make in (('folder', log.mkdir), ('link', lambda: log.symlink_to(self.root / 'other')), ('closed', lambda: log.touch(0o400))):
            with self.subTest(name):
                log.parent.mkdir(exist_ok=True)
                make()
                self.hook(project)
                self.assertEqual(((self.root / 'other').exists(), self.lost(project)), (False, 'unreadable'))
                log.rmdir() if name == 'folder' else log.unlink()
        self.hook(project)
        self.assertEqual((len(self.lines(project)), self.lost(project)), (1, None))

    def test_r10_the_panel_waits_for_no_file_that_it_reads(self):
        """A pipe has no end, and nobody writes in it. A link that leaves the project is not followed."""
        project = self.updated()
        look = 'import sys; sys.path.insert(0, sys.argv[1]); import panel_hooks; print(panel_hooks.unkept(sys.argv[2], {}))'
        for name in (BOOTSTRAP, CATALOGUE, '.agents/agentic.json', INVENTORY):
            place, whole = project / name, self.root / 'whole'
            place.rename(whole)
            for how, make in (('it is not a file', os.mkfifo), ('it is a link that leaves the project', lambda place: place.symlink_to(whole))):
                with self.subTest(name, how=how):
                    make(place)
                    said = finish(start(self.root, [sys.executable, '-c', look, LIB, project], self.env), 10)
                    self.assertEqual(said, (f'{("unreadable", name, how)}\n', ''))
                    place.unlink()
            whole.rename(place)
        self.assertIsNone(self.lost(project))

    def test_r10_what_changes_in_the_store_is_looked_at_again(self):
        project = self.updated()
        receipt = self.receipt()
        program = self.store / receipt.read_text().splitlines()[2]
        with mock.patch.dict(os.environ, self.env, clear=True):
            for change in (lambda: program.chmod(0o600), lambda: program.chmod(0o500), lambda: receipt.write_text('x' * receipt.stat().st_size)):
                before = panel_hooks.marks(str(project))
                self.assertEqual(panel_hooks.marks(str(project)), before)
                change()
                self.assertNotEqual(panel_hooks.marks(str(project)), before)

    def test_r6_a_plan_runs_no_program_that_the_settings_of_git_name(self):
        project, mark = self.project(), self.root / 'ran'
        self.commit(project)
        monitor = script(self.root / 'monitor', f'#!/bin/sh\ntouch {shlex.quote(str(mark))}\n')
        self.git(project, 'config', 'core.fsmonitor', shlex.quote(str(monitor)))
        self.git(project, 'status')
        self.assertTrue(mark.exists(), 'Git runs it')
        mark.unlink()
        self.update('plan', project, '--json')
        self.assertFalse(mark.exists())

    def target(self):
        return self.command(ROOT, 'bash', '-c', f'. {PROGRAM}/run.sh; find_store; echo "$target"').stdout.strip()


class BotherTests(HookTest):
    def test_r8_without_a_program_it_ends_without_a_word(self):
        project = self.updated()
        shutil.rmtree(self.store)
        self.hook(project)
        self.assertEqual(self.lines(project), [])

    def test_r8_a_wrong_program_is_never_run(self):
        """It would leave a mark: one that was changed, one of another version, and one that others can write."""
        project, mark = self.updated(), self.root / 'ran'
        text = f'touch {shlex.quote(str(mark))}'
        good = real_program.stand_in(self.store, real_program.asked(project), text)
        self.hook(project)
        self.assertTrue(mark.exists(), 'the program that is right leaves its mark')
        mark.unlink()
        receipt = self.receipt()
        said = receipt.read_text()
        with self.subTest('changed'):
            whole = good.read_bytes()
            script(good, whole.decode() + '# more\n')
            self.hook(project)
            script(good, whole.decode())
        with self.subTest('of another version'):
            receipt.write_text(said.replace(real_program.asked(project), 'a' * 64))
            self.hook(project)
            receipt.write_text(said)
        with self.subTest('that others can write'):
            self.store.chmod(0o777)
            self.hook(project)
            self.store.chmod(0o700)
        self.assertEqual((mark.exists(), self.lines(project)), (False, []))
        self.hook(project)
        self.assertTrue(mark.exists(), 'and it is right again')

    def test_r8_a_program_that_hangs_or_fails_is_stopped_in_time_and_none_stays(self):
        project, own = self.updated(), self.root / 'pid'
        real_program.stand_in(self.store, real_program.asked(project), f'echo said; echo said >&2; echo $$ > {shlex.quote(str(own))}; exec sleep 60')
        took = self.hook(project)
        self.assertLess(took, 3000)
        self.assertGreater(took, 1500, 'it did not hang')
        with self.assertRaises(ProcessLookupError, msg='it stays'):
            for _ in range(100):  # KILL is sent before the hook ends; the system takes the process away a moment later
                os.kill(int(own.read_text()), 0)
                time.sleep(0.02)
        for end in ('exit 9', 'kill -SEGV $$'):
            real_program.stand_in(self.store, real_program.asked(project), end)
            self.assertLess(self.hook(project), 1500)

    def test_r8_an_input_that_has_no_end_does_not_keep_it(self):
        project = self.updated()
        reader, writer = os.pipe()
        self.addCleanup(os.close, writer)
        before = time.monotonic()
        process = subprocess.Popen([BOOT, *HOOK], stdin=reader, cwd=project, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, start_new_session=True)
        os.close(reader)
        self.assertEqual((finish(process, 20), process.returncode), (('', ''), 0))
        self.assertLess(time.monotonic() - before, 3)
        self.assertEqual(self.lines(project), [])

    def test_r8_an_update_that_was_cut_leaves_a_hook_that_is_silent(self):
        """Each of the files that change together, new or of before, with the others of the other side."""
        together = (BOOTSTRAP, '.agents/program/run.sh', '.agents/program/source', CATALOGUE, PYTHON)
        before, now = made.projects['insight'], made.release
        for new in range(1, 2 ** len(together) - 1):
            with self.subTest(new=[path for at, path in enumerate(together) if new >> at & 1]):
                project = self.project(name=f'cut {new}')
                for at, path in enumerate(together):
                    (project / path).unlink(missing_ok=True)
                    source = (now if new >> at & 1 else before) / path
                    if source.exists():
                        (project / path).parent.mkdir(exist_ok=True)
                        shutil.copy2(source, project / path)
                self.hook(project)
                self.assertLessEqual(len(self.lines(project)), 1)


if __name__ == '__main__':
    unittest.main()
