"""The plan along the work (.agents/lib/check_work.py): the end of a phase, and what the delivery and the full verification
do after it. The runs are real; those of one group are in `test_check_group.py`."""
import json
import os
import signal
import subprocess
import sys
import unittest
from unittest import mock

from check_stop_support import StopTest
from test_check_pace import LIB, PaceTest, job
from test_check_plan_runs import ProjectTests
from test_full_and_affected import FAKE_CARGO

import check_resources  # noqa: E402
import check_work  # noqa: E402
import continuous  # noqa: E402

SOURCES = {'paths': ['src/**']}
PHASE = {'when': ['phase']}
TOTALS = r'\[INFO\] time of the checks: [\d.]+ s in total, .*one after another they add up to [\d.]+ s\n'
NOT_INSTALLED = ('{} not run: a tool it needs is not installed in this tree (exit 127); install the project dependencies '
                 'there\n')


class WorkTest(PaceTest):
    def phase(self, *checks, root=None, options=('phase',)):
        """The end of a phase, as its command does it: (exit code, what it says)."""
        if checks:
            self.declare(*checks)
        (self.root / 'events').write_text('')
        done = self.command(sys.executable, LIB / 'continuous.py', *options, '--root', root or self.root, ok=False)
        self.assertEqual(done.stdout, '')
        return done.returncode, done.stderr

    def started(self):
        return sorted(event[1:] for event in self.events() if event[0] == '+')


class AlongTests(WorkTest):
    CHECKS = [job('unit', **PHASE, **SOURCES), job('both', when=['phase', 'delivery'], **SOURCES), job('light', **SOURCES),
              job('parts', '{part}', parts=2, **SOURCES), job('open'), job('big', heavy=True, **SOURCES),
              job('served', stack='services', **SOURCES), job('whole', when=['full'], heavy=False, **SOURCES),
              job('typed', when=['edit'], **SOURCES), job('unsure', cache=False, **SOURCES)]

    def test_r11_the_end_of_a_phase_has_also_the_light_checks_of_the_delivery_with_paths(self):
        code, said = self.phase(*self.CHECKS)
        self.assertEqual((code, self.started()), (0, ['both', 'light', 'parts', 'parts', 'unit', 'unsure']), said)
        self.assertRegex(said, '^' + TOTALS + '$')
        self.assertEqual(sorted(self.kept('check-cache.json')), ['both', 'light', 'parts 1/2', 'parts 2/2', 'unit'])

    def test_r11_what_passed_in_a_phase_is_not_repeated_at_the_delivery(self):
        self.phase(*self.CHECKS)
        code, out = self.go()
        self.assertEqual((code, self.started()), (0, ['big', 'open', 'served', 'unsure']), out)
        for name in ('both', 'light', 'parts 1/2', 'parts 2/2'):
            self.assertIn('[PASS] {} (required): inputs unchanged since it last passed\n'.format(name), out)

    def test_r11_a_change_of_its_files_or_of_its_command_repeats_it(self):
        checks = [job('a', **SOURCES), job('b', paths=['job.py'])]
        self.assertEqual(self.phase(*checks)[0], 0)
        (self.root / 'src/a.txt').write_text('two\n')
        self.assertEqual((self.go()[0], self.started()), (0, ['a']))
        self.assertEqual((self.go(checks[0], job('b', 'linger=0', paths=['job.py']))[0], self.started()), (0, ['b']))
        (self.root / 'src/new.txt').write_text('')
        self.assertEqual((self.phase()[0], self.started()), (0, ['a']))

    def test_r11_the_full_verification_repeats_all_that_passed_in_a_phase(self):
        self.phase(*self.CHECKS)
        code, out = self.go(options=['--full'])
        self.assertEqual((code, self.started()), (0, ['big', 'both', 'light', 'open', 'parts', 'parts', 'served', 'unsure', 'whole']), out)
        self.assertNotIn('unchanged', out)

    def test_r11_what_failed_in_the_full_verification_runs_at_the_delivery(self):
        for name, text in (('bin/cargo', FAKE_CARGO), ('.gitignore', '*\n!crates/\n!crates/**\n'), ('crates/a/lib.rs', '1\n')):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text)
        (self.root / 'bin/cargo').chmod(0o755)
        self.command('git', 'init', '-q')
        self.command('git', 'add', '.')
        self.command('git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-q', '-m', 'start')
        self.env['PATH'] = str(self.root / 'bin') + os.pathsep + self.env['PATH']
        check = {'id': 'tests', 'command': ['cargo', 'test', '{affected:cargo}'], 'when': ['phase', 'delivery']}
        for planned in (True, False):
            with self.subTest(planned=planned):
                self.save_manifest(self.root, {'check_plan': {'enabled': planned}, 'quality_checks': [check]})
                self.assertEqual(self.phase()[0], 0)
                self.assertIn('no package it covers changed', self.go()[1])
                (self.root / 'fail').write_text('')
                self.assertEqual(self.go(options=['--full'])[0], 1)
                self.assertEqual(self.go()[0], 1, 'the pass of the phase does not hide it')
                (self.root / 'fail').unlink()

    def test_r11_the_results_are_of_the_tree_where_it_was_built(self):
        self.declare(job('unit', **PHASE, **SOURCES), job('light', **SOURCES))
        (self.root / '.gitignore').write_text('/tmp/\n/tree/\nevents\n')
        self.command('git', 'init', '-q')
        self.command('git', 'add', '.')
        self.command('git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-q', '-m', 'start')
        tree = self.root / 'tree'
        self.command('git', 'worktree', 'add', '-q', '-b', 'feature', tree)
        (tree / 'src/a.txt').write_text('two\n')
        self.save_manifest(tree, {})  # what counts is what the main tree declares
        with mock.patch.dict(os.environ, self.env):
            report, failed = [], []
            for _ in range(2):  # the second time nothing changed
                self.assertTrue(continuous.phase(self.root, 'x', report, tree, failed), report)
        self.assertEqual((self.kept('check-cache.json'), failed), ({}, []))
        self.assertEqual(sorted(json.loads((tree / '.harness/check-cache.json').read_text())), ['light', 'unit'])
        self.assertEqual(sorted((tree / 'events').read_text().split()), ['+light', '+unit', '-light', '-unit'])
        self.assertEqual((self.go()[0], self.started()), (0, ['light']), 'nothing passed in the main tree')

    def test_r11_the_last_task_of_a_phase_starts_it(self):
        self.declare(job('light', **SOURCES), job('typed', when=['edit'], **SOURCES))
        tasks = self.root / 'specs/one/tasks.md'
        tasks.parent.mkdir(parents=True)
        tasks.write_text('## Phase 1\n\n- [x] T1\n')
        code, said = self.phase(options=('on-edit', '--file', 'specs/one/tasks.md'))
        self.assertEqual((code, self.started()), (0, ['light']), said)
        self.assertRegex(said, '^phase complete in one: Phase 1\n' + TOTALS + '$')
        code, said = self.phase(options=('on-edit', '--file', 'src/a.txt'))
        self.assertEqual((code, self.started(), said), (0, ['typed'], ''), 'an edit has no plan')


class ReportTests(WorkTest):
    def test_r11_what_failed_is_reported_and_how_strict_each_check_is(self):
        checks = [job('strict', 'say=30', 'exit=3', required=False, **PHASE), job('lenient', 'exit=4', required=False, **SOURCES),
                  job('fine', **PHASE), job('parts', 'exit={part}', parts=2, **SOURCES), job('next', needs=['strict'], **PHASE),
                  job('big', heavy=True, **PHASE)]
        self.declare(*checks)
        (self.root / 'events').write_text('')
        with mock.patch.dict(os.environ, self.env):
            report, failed = [], []
            self.assertFalse(continuous.phase(self.root, report=report, failed=failed))
        said = '\n'.join(report) + '\n'
        self.assertEqual((sorted(failed), 'big' in self.started()), (['next', 'parts', 'strict'], False))
        self.assertRegex(said, r'\[FAIL\] strict \(required\): exit 3 \([\d.]+ s\)\n' + '\n'.join(
            'strict {}'.format(n) for n in range(15, 30)) + '\n')
        for line in (r'lenient \(optional\): exit 4 \(', r'parts 1/2 \(required\): exit 1 \(', r'parts 2/2 \(required\): exit 2 \(',
                     r'next \(required\): not run, it needs strict\n'):
            self.assertRegex(said, r'(?m)^\[FAIL\] ' + line)
        self.assertIn('\n[SKIP] big: not run, the light stage failed\n', said)
        self.assertNotIn('fine', said)
        self.assertRegex(said, TOTALS + '$')

    def test_r11_an_optional_check_of_the_delivery_does_not_fail_a_phase(self):
        code, said = self.phase(job('lenient', 'exit=4', required=False, **SOURCES))
        self.assertEqual(code, 0)
        self.assertRegex(said, r'^\[FAIL\] lenient \(optional\): exit 4 \([\d.]+ s\)\n' + TOTALS + '$')

    def test_r1_a_tool_that_is_not_installed_with_the_plan_and_without_it(self):
        checks = [job('tool', 'say=3', 'exit=127', **PHASE), job('split', 'exit=127', '{part}', parts=2, **PHASE)]
        code, said = self.phase(*checks)
        self.assertEqual(code, 2)
        for name in ('tool', 'split 1/2', 'split 2/2'):
            self.assertIn(NOT_INSTALLED.format(name), said)
        self.assertNotIn('tool 0', said)
        self.save_manifest(self.root, {'quality_checks': checks})
        code, said = self.phase()
        self.assertEqual((code, said.count('not run: a tool'), said.startswith(NOT_INSTALLED.format('tool'))), (2, 2, True), said)
        for other in ('exit 1270', 'exit 12', 'exit 127 of them'):
            report = []
            continuous._keep_findings(check_work.Result(False, ['[FAIL] a (required): ' + other], 0, False), report)
            self.assertEqual(report, ['[FAIL] a (required): ' + other])

    def test_r9_the_stacks_and_what_they_warn_of(self):
        (self.root / 'stuck').write_text('')
        code, said = self.phase(job('served', 'env=SERVICE_URL', stack='services', **PHASE))
        self.assertEqual((code, (self.root / 'env-served').read_text()), (0, 'here'), said)
        self.assertIn('cannot stop', said)
        (self.root / 'refuse').write_text('')
        code, said = self.phase()
        self.assertEqual(code, 2)
        self.assertRegex(said, r'\[FAIL\] served \(required\): stack services did not start \(exit 3\):\nport taken\n')
        self.assertEqual((self.root / 'stack.log').read_text().split(), ['up', 'down'] * 2)

    def test_r9_the_result_goes_before_what_was_said_first(self):
        lines = ['[INFO] a: 1 affected package(s): b', '[WARN] stack', 'cannot stop', '[FAIL] a (required): exit 1', '[INFO] mine']
        self.assertEqual(check_work._result_first(lines), [lines[3], lines[1], lines[2], lines[4]])

    def test_r9_what_was_warned_of_a_check_that_passed_is_said(self):
        self.declare(job('fine', **PHASE))
        item = mock.Mock(required=True)
        item.name = 'fine'

        def go(*_args, tell, **_options):
            tell(['[INFO] fine: 1 affected package(s): a', '[WARN] stack', 'more', '[PASS] fine (required): exit 0'], item, True)
            return True
        with mock.patch.object(check_work.check_pace, 'run', go):
            self.assertEqual(check_work.main([str(self.root), str(self.root), str(self.root / 'said')]), 0)
        self.assertEqual(check_work._read(self.root / 'said', 0), (True, [], [], ['[WARN] stack', 'more']))

    def test_r13_a_plan_that_cannot_work_runs_nothing(self):
        code, said = self.phase(job('fine', **PHASE), job('odd', needs=['ghost']))
        self.assertEqual((code, self.events()), (2, []))
        self.assertTrue(said.startswith('[FAIL] check plan: odd: it needs ghost, which'), said)

    def test_r11_a_phase_with_nothing_to_run_starts_nothing(self):
        self.assertEqual(self.phase(job('open')), (0, ''))

    def test_r11_a_run_that_does_not_say_that_it_passed_did_not(self):
        path = self.root / 'said'
        good = json.dumps({'failed': None, 'required': False, 'lines': ['totals']}) + '\n'
        bad = json.dumps({'failed': 'a', 'required': True, 'lines': ['[FAIL] a']}) + '\n'
        cases = ((good + '{"end": true}\n', 0, True), (good, 0, False), ('', 0, False), (good + '{"end": tr', 0, False),
                 (good + '{"end": true}\n', 125, False), (good + '{"end": false}\n', 0, False),
                 (bad + '{"end": true}\n', 0, False), (bad, 125, False))
        for text, code, passed in cases:
            path.write_text(text)
            found = check_work._read(path, code)
            self.assertIs(found[0], passed, (text, code))
            self.assertTrue(passed or found[1] or any(line.startswith('[FAIL] ') for line in found[3]), (text, code))
        path.write_text(bad)
        self.assertIn('[FAIL] the checks of the phase did not end well: exit 125', check_work._read(path, 125)[3])
        path.unlink()
        self.assertFalse(check_work._read(path, 0)[0])


class SupervisedTests(StopTest):
    def launch_phase(self, *checks):
        self.declare(*checks)
        with (self.root / 'said').open('wb') as said:
            run = subprocess.Popen([sys.executable, str(LIB / 'continuous.py'), 'phase', '--root', str(self.root)],
                                   cwd=str(self.root), env=self.env, stdout=said, stderr=said)
        self.addCleanup(lambda: run.poll() is None and (run.kill(), run.wait()))
        return run

    def test_r12_a_phase_that_is_stopped_leaves_nothing_and_keeps_what_passed(self):
        for signum in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(signum):
                (self.root / 'events').write_text('')
                for path in (self.root / '.harness').glob('check-*.json'):
                    path.unlink()
                run = self.launch_phase(self.work('quick', **SOURCES), self.work('deaf', 'stubborn', 'child=1', 'linger=300', **PHASE))
                self.wait_for('+deaf.0')
                self.wait('result of the quick one', lambda: 'quick' in self.kept('check-times.json'))
                run.send_signal(signum)
                self.assert_clean(run, 128 + signum, ['quick'])

    def test_r12_what_a_check_of_a_phase_leaves_behind_is_stopped(self):
        run = self.launch_phase(self.work('one', 'child=1', **SOURCES))
        self.assert_clean(run, 0, ['one'])
        self.assertRegex(self.said(), r'before them, \d+\.\d s waiting for the turn on the machine')

    def test_r12_it_takes_a_shared_turn_and_the_supervisor_of_the_plan(self):
        import check_groups
        self.declare(self.work('one', **SOURCES))
        with mock.patch.object(check_resources, 'run', return_value=125) as asked:
            self.assertFalse(continuous.phase(self.root, report=[]))
        self.assertIs(asked.call_args.kwargs['supervise'], check_groups.supervise)
        self.assertFalse(asked.call_args.kwargs.get('delivery'))


class MissingModuleTests(ProjectTests):
    def test_r1_the_end_of_a_phase_without_the_module_fails_and_says_what_it_needs(self):
        lib = self.without_the_module()
        code, _out, err, ran = self.says('continuous.py', dict(self.PARTS, when=['phase']), lib=lib, options=['phase'],
                                         check_plan={'enabled': True})
        self.assertEqual((code, ran), (2, []))
        self.assertIn("[FAIL] check plan: check_plan needs the module 'pace', which is not installed: ", err)


def load_tests(loader, _tests, _pattern):
    """Not again those that the imported classes bring."""
    found = [loader.loadTestsFromTestCase(case) for case in (AlongTests, ReportTests, SupervisedTests)]
    return unittest.TestSuite(found + [MissingModuleTests('test_r1_the_end_of_a_phase_without_the_module_fails_and_says_what_it_needs')])


if __name__ == '__main__':
    unittest.main()
