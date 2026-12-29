"""FEAT-024. Exercise the actual Python gates in disposable worlds and test the comparison itself."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import twins
from . import Failure, machine, observe, projects, rules

LIB = Path(__file__).resolve().parents[2] / '.agents/lib'
PY = [sys.executable, '-B']
VERIFY = [*PY, LIB / 'verify.py']


def rule(field, value, **kw):
    return dict(field=field, value=value, reason='An independent run has its own ' + value, **kw)


def seconds(field, after, before=''):
    return rule(field, 'seconds', after=after, before=before)


def split():
    return rule('stdout', 'part-order', check='split', parts=2)


class Comparisons(unittest.TestCase):
    def test_r2_documented_timed_part_preserves_the_limit_and_the_part_that_printed_it(self):
        examples = re.findall(r'```json\n(.*?)\n```', Path(__file__).with_name('README.md').read_text(), re.S)
        [case] = [row for row in map(json.loads, examples) if row.get('name') == 'timed part']
        rules.validate(case)

        def result(data):
            fields = dict(stdout=data)
            rules.normalize(fields, case['normalize'], Path('/test'), 1)
            return fields

        ok = b'[PASS] split 1/2 (required): exit 0 (0.1 s)\n'
        failed = b'[FAIL] split 2/2 (required): exit 124 (9.1 s)\n'
        note = b'timed out after 9 seconds\n'
        expected = result(ok + failed + note)
        twins.compare(expected, result(ok + failed.replace(b'9.1', b'9.2') + note))
        with self.assertRaises(Failure):
            twins.compare(expected, result(ok + failed + note.replace(b'9', b'8')))
        with self.assertRaises(Failure):
            twins.compare(expected, result(failed + ok + note))

    def twice(self, case, command):
        rules.validate(case)
        with tempfile.TemporaryDirectory() as folder:
            seed = Path(folder).resolve() / 'seed'
            projects.prepare(seed, case['project'])
            initial = twins.strings(observe.snapshot(seed))
            answers = []
            for side in ('one', 'two'):
                destination = seed.parent / side
                observe.copy(seed, destination)
                answer = twins.answer(destination, initial, command, case, 5, 'python')
                self.assertEqual(answer['exit'], 0, answer['stderr'])
                answers.append(answer)
            twins.compare(*answers)

    def test_r2_parts_in_two_real_plans(self):
        normalize = [split(), seconds('stdout', 'time of the checks: ', ' s in total'),
                     seconds('stdout', 'light stage ', ' s'), seconds('stdout', 'they add up to ', ' s')]
        for check in ('setup', 'split 1/2', 'split 2/2'):
            normalize.append(seconds('stdout', check + ' (required): exit 0 (', ' s)'))
            normalize.append(seconds('file:project/.harness/check-times.json', '"' + check + '": {\n  "seconds": '))
        self.twice(dict(project='parts', normalize=normalize, env={'HARNESS_CHECK_SESSION': 'nested'}),
                   [*PY, LIB / 'quality.py', '--root', '.'])

    def test_r2_two_real_verifications(self):
        log = 'file:project/.git/smff/activity.jsonl'
        result = 'file:verify/verified.json'
        work = 'file:project/.git/worktrees/tree/'
        normalize = [rule('stdout', 'root', before='/verify/tree'), rule('stdout', 'root', before='/verify/logs/'),
                     seconds('stdout', ': exit 0 in ', ' s, log '),
                     rule(work + 'gitdir', 'root'), rule(work + 'index', 'index-stat'),
                     rule('file:verify/tree/.git', 'root'), rule(result, 'root'),
                     rule(result, 'iso-utc', after='"finished": "'), rule(result, 'iso-utc', after='"started": "'),
                     rule(log, 'run-id', after='"run": "', copies=2), rule(log, 'pid', after='"pid": '),
                     rule(log, 'moment', before='", "event": "verification started"'),
                     rule(log, 'moment', before='", "event": "verification finished"'), seconds(log, '"seconds": ')]
        try:
            if subprocess.check_output(['ps', '-o', 'lstart=', '-p', str(os.getpid())], stderr=subprocess.DEVNULL).strip():
                normalize.append(rule(log, 'moment', after='"since": "'))
        except (OSError, subprocess.CalledProcessError):
            pass
        self.twice(dict(project='crlf', normalize=normalize), VERIFY)

    def test_r2_only_the_declared_variation_disappears(self):
        def changed(rule, data):
            rules.validate(dict(normalize=[rule]))
            fields = dict(stdout=data)
            rules.normalize(fields, [rule], Path('/test'), 1)
            return fields

        for item, first, second, malformed in [
                (rule('stdout', 'iso-utc', after='at='), b'at=2025-01-31T12:00:00+00:00',
                 b'at=2026-02-28T15:00:30+00:00', b'at=2026-02-31T15:00:30+00:00'),
                (rule('stdout', 'run-id', after='run=', copies=2), b'run=aaaaaaaaaaaa run=aaaaaaaaaaaa',
                 b'run=0123456789ab run=0123456789ab', b'run=aaaaaaaaaaaa run=bbbbbbbbbbbb'),
                (seconds('stdout', 'in ', ' s'), b'in 0.1 s', b'in 3.412 s', b'in 3.4123 s')]:
            with self.subTest(item=item):
                left = changed(item, first + b' exit 0')
                twins.compare(left, changed(item, second + b' exit 0'))
                with self.assertRaises(Failure):
                    twins.compare(left, changed(item, second + b' exit 1'))
                with self.assertRaises(Failure):
                    changed(item, malformed)
        a = b'[PASS] split 1/2 (required): exit 0 (0.0 s)\n'
        b = a.replace(b'1/2', b'2/2')
        left = changed(split(), a + b)
        twins.compare(left, changed(split(), b + a))
        with self.assertRaises(Failure):
            twins.compare(left, changed(split(), b + a.replace(b'PASS', b'FAIL')))
        for malformed in (a, a + a, a + b'other\n' + b):
            with self.assertRaises(Failure):
                changed(split(), malformed)

    def test_r2_verification_runs_the_tracked_program(self):
        for name in ('lfs', 'crlf', 'runs', 'shallow', 'dirty-submodule', 'merged', 'fast-forward',
                     'squashed', 'rebased', 'resolved', 'branch-worktree'):
            with self.subTest(name=name), projects.temporary(name) as world:
                self.assertTrue(projects.git(world, 'ls-tree', 'HEAD', 'check.sh').startswith(b'100755 blob '))
                _, code, out, err = observe.run(world, VERIFY)
                self.assertEqual(code, 0, (out, err))
                commit = projects.git(world, 'rev-parse', 'HEAD').decode().strip()
                receipt = json.loads((world / 'verify/verified.json').read_bytes())[commit]
                self.assertEqual((receipt['result'], receipt['exit']), ('pass', 0))
                self.assertEqual((world / 'verify/tree/check.sh').read_bytes(), b'#!/bin/sh\nexit 0\n')
                if name in ('runs', 'lfs', 'crlf'):
                    blob = projects.git(world, '-C', '../verify/tree', 'hash-object', '--path=a.txt', 'a.txt')
                    self.assertEqual(blob, projects.git(world, 'rev-parse', 'HEAD:a.txt'))


class Boundaries(unittest.TestCase):
    def test_r2_waiter_deadline_is_thirty_seconds(self):
        with projects.temporary('hang') as world:
            probe = """import runpy, select, sys
def stop(r, w, x, timeout=None):
    print(timeout)
    return [], [], []
select.select = stop
sys.argv = ['./wait', 'hang']
runpy.run_path('./wait')
"""
            _, status, out, err = observe.run(world, [*PY, '-c', probe])
            self.assertEqual((status, out, err), (124, b'30\n', b''))

    def test_r2_command_runs_against_the_opposite_holder(self):
        probe = """import fcntl, sys
with open('../verify/tree.lock') as lock:
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: sys.exit(0)
    sys.exit(1)
"""
        cases = [dict(kind='normal', name='held', project='tree-held', args=['-c', probe])]
        cases += [dict(kind=k, name=k, project=p, args=['-c', 'pass']) for k, p in [('broken', 'empty'), ('hostile', 'link')]]
        binary = machine.rust_holder()
        with patch.object(subprocess, 'Popen', wraps=subprocess.Popen) as invoked:
            twins.check(dict(command='probe', cases=cases, git=False), python=PY, rust=PY)
        holders = [call.args[0][0] for call in invoked.call_args_list if str(call.args[0][-1]).endswith('/verify/tree.lock')]
        self.assertEqual(holders, [binary, sys.executable])

    def test_r2_overrides_and_private_directories(self):
        for key in ('HOME', 'GIT_DIR', 'HARNESS_VERIFY_DIR'):
            with self.assertRaises(Failure):
                observe.overrides({'env': {key: 'away'}})
        with projects.temporary('turn-held') as world:
            slot = """import sys, os
sys.path.insert(0, sys.argv[1])
import check_resources
print(os.environ['HARNESS_CHECK_CORES'])
try:
    with check_resources.slot(delivery=True): pass
except TimeoutError: sys.exit(1)
"""
            case = dict(project='turn-held', env={'HARNESS_CHECK_CORES': '2'})
            _, status, out, err = observe.run(world, [*PY, '-c', slot, LIB], case=case)
            self.assertEqual((status, out, err), (1, b'2\n', b''))
        with projects.temporary('tree-held') as world:
            _, status, out, err = observe.run(world, VERIFY, case=dict(project='tree-held'))
            self.assertEqual(status, 2)
            self.assertIn(b'verification tree is busy', err)

    def test_r2_macos_permission_error_with_dead_or_live_leader(self):
        with projects.temporary('empty') as world:
            for live in (False, True):
                child = Mock(pid=999999, returncode=0)
                child.poll.return_value = None if live else 0
                child.communicate.return_value = b'', b''
                with patch('subprocess.Popen') as popen, patch('os.killpg', side_effect=PermissionError), patch('sys.stderr'):
                    popen.return_value.__enter__.return_value = child
                    if live:
                        with self.assertRaisesRegex(Failure, 'left a process'):
                            observe.run(world, ['probe'])
                        child.kill.assert_called_once()
                    else:
                        self.assertEqual(observe.run(world, ['probe'])[1], 0)
                        child.kill.assert_not_called()
