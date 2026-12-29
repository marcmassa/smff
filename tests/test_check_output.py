"""What a run of the checks says, line by line: at delivery, at the end of a phase and on an edit."""
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import threading
from unittest import mock

from m1_support import ROOT, RepositoryTest
from test_full_and_affected import FAKE_CARGO

LIB = ROOT / '.agents/lib'
sys.path.insert(0, str(LIB))

import check_run  # noqa: E402
import stacks  # noqa: E402

SYNTAX = '[SKIP] python-syntax (required): no Python sources'
HEAD = [SYNTAX, '[SKIP] pytest (optional): no pytest configuration; framework suites run separately',
        '[SKIP] terraform (optional): no Terraform sources', '[SKIP] helm (optional): no charts directory',
        '[SKIP] go (optional): no go.mod', '[SKIP] npm (optional): no package.json']
ADVICE = 'advisory: fix when convenient; ./check.sh enforces it at delivery'
LONG = [sys.executable, '-c', 'import sys\nfor n in range(2000): print("line", n)\nsys.exit(3)']
LONG_TEXT = ''.join('line {}\n'.format(n) for n in range(2000))
OK, FAIL, ABSENT = ['sh', '-c', 'echo hidden'], ['sh', '-c', 'echo why; exit 4'], ['harness-absent-tool-123']
SLEEP = [sys.executable, '-c', 'import time; print("began", flush=True); time.sleep(30)']
STACK = {'id': 'services', 'up': ['sh', '-c', 'echo "port taken" >&2; exit 3'], 'down': ['true']}
REFUSED = 'stack services did not start (exit 3):'


def tail(shown):
    """The lines of the last `shown` characters of the long output; the first one may be cut."""
    return LONG_TEXT[-shown:].splitlines()


class OutputTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        (self.root / 'tmp').mkdir()
        self.env.update(TMPDIR=str(self.root / 'tmp'), HARNESS_CHECK_SESSION='1',
                        PATH=str(self.root / 'bin') + os.pathsep + self.env['PATH'])
        self.write('.gitignore', 'bin/\ntmp/\nfail\nruns.log\n')
        self.write('src/app.txt', 'one\n')
        self.command('git', 'init', '-q')

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def declare(self, *checks, **settings):
        self.write('.agents/agentic.json', json.dumps(dict(settings, quality_checks=list(checks))))

    def cache(self):
        path = self.root / '.harness/check-cache.json'
        return json.loads(path.read_text()) if path.exists() else None

    def digest(self, command, *names):
        """The record of a pass, worked out here: the command and the content of its inputs."""
        digest = hashlib.sha256(json.dumps(command).encode())
        for name in names:
            content = hashlib.sha256((self.root / name).read_bytes()).hexdigest()
            digest.update('\0{}\0{}'.format(name, content).encode())
        return digest.hexdigest()

    def says(self, script, *args):
        result = self.command(sys.executable, LIB / script, *args, ok=False)
        return result.returncode, result.stdout, result.stderr

    def assert_delivery(self, code, lines, *options, errors=''):
        expected = ''.join(line + '\n' for line in HEAD + lines)
        self.assertEqual(self.says('quality.py', '--root', self.root, *options), (code, expected, errors))

    def assert_continuous(self, lines, *action):
        """The end of a phase or an edit: silent when all passes, else the findings and exit 2."""
        expected = ''.join(line + '\n' for line in lines + [ADVICE]) if lines else ''
        self.assertEqual(self.says('continuous.py', *(action or ('phase',)), '--root', self.root),
                         (2 if lines else 0, '', expected))

    def cargo(self, *checks):
        """A workspace of three crates, b on a, with a first pass of `checks` over all of it."""
        self.write('bin/cargo', FAKE_CARGO)
        (self.root / 'bin/cargo').chmod(0o755)
        for name in 'abc':
            self.write('crates/{}/src/lib.rs'.format(name), '// {}\n'.format(name))
        self.declare(*checks)
        self.command('git', 'add', '-A')
        self.command('git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-q', '-m', 'start')


class DeliveryTest(OutputTest):
    def test_r1_each_kind_of_result_in_the_order_declared(self):
        self.declare({'id': 'fine', 'command': OK, 'paths': ['src/**']},
                     {'id': 'long', 'command': LONG, 'paths': ['src/**']},
                     {'id': 'lenient', 'command': FAIL, 'required': False},
                     {'id': 'absent', 'command': ABSENT},
                     {'id': 'absent-too', 'command': ABSENT, 'required': False},
                     {'id': 'slow', 'command': SLEEP, 'timeout_seconds': 1},
                     {'id': 'mute', 'command': ['sh', '-c', 'exit 5'], 'cache': False},
                     {'id': 'open', 'command': ['sh', '-c', 'printf "a\\r\\n\\nno end"; exit 6'], 'cache': False},
                     {'id': 'last', 'command': OK, 'paths': ['src/**']})
        rest = (['[FAIL] long (required): exit 3'] + tail(6000)
                + ['[FAIL] lenient (optional): exit 4', 'why',
                   '[FAIL] absent (required): missing executable harness-absent-tool-123',
                   '[SKIP] absent-too (optional): missing executable harness-absent-tool-123',
                   '[FAIL] slow (required): exit 124', 'began', '', 'timed out after 1 seconds',
                   '[FAIL] mute (required): exit 5', '',
                   '[FAIL] open (required): exit 6', 'a', '', 'no end'])
        note = '[NOTE] always run, because they declare no `paths`: lenient, absent, absent-too, slow'
        self.assert_delivery(1, ['[PASS] fine (required): exit 0'] + rest + ['[PASS] last (required): exit 0', note])
        passed = self.digest(OK, 'src/app.txt')
        self.assertEqual(self.cache(), {'fine': passed, 'last': passed})
        self.assert_delivery(1, ['[PASS] fine (required): inputs unchanged since it last passed'] + rest
                             + ['[PASS] last (required): inputs unchanged since it last passed', note])

    def test_r1_an_optional_failure_does_not_fail_the_run(self):
        self.declare({'id': 'lenient', 'command': FAIL, 'required': False, 'cache': False})
        self.assert_delivery(0, ['[FAIL] lenient (optional): exit 4', 'why'])
        self.assertEqual(self.cache(), {})

    def test_r1_fresh_full_and_what_is_deferred(self):
        self.declare({'id': 'whole', 'command': OK, 'when': ['full'], 'paths': ['src/**']},
                     {'id': 'unit', 'command': OK, 'paths': ['src/**']},
                     {'id': 'more', 'command': OK, 'when': ['full']})
        ran = '[PASS] unit (required): exit 0'
        unchanged = '[PASS] {} (required): inputs unchanged since it last passed'
        deferred = '[DEFER] in the full verification (./check.sh --full): whole, more'
        self.assert_delivery(0, [ran, deferred])
        self.assert_delivery(0, [unchanged.format('unit'), deferred])
        self.assert_delivery(0, [ran, deferred], '--fresh')
        more = ['[PASS] more (required): exit 0', '[NOTE] always run, because they declare no `paths`: more']
        self.assert_delivery(0, [unchanged.format('unit'), '[PASS] whole (required): exit 0'] + more, '--full')
        self.assert_delivery(0, [unchanged.format('unit'), unchanged.format('whole')] + more, '--full')

    def test_r1_the_packages_a_change_reaches(self):
        command = ['cargo', 'test', '{affected:cargo}']
        self.cargo({'id': 'tests', 'command': command, 'cache': False})
        commit = self.command('git', 'rev-parse', 'HEAD').stdout.strip()
        self.assert_delivery(0, ['[PASS] tests (required): exit 0'])
        self.assertEqual(self.cache(), {'tests#base': {'commit': commit, 'command': command, 'dirty': {}}})
        self.assert_delivery(0, ['[PASS] tests (required): no package it covers changed since it last passed'])
        self.write('crates/a/src/lib.rs', '// a, changed\n')
        self.write('fail', '')
        reached = '[INFO] tests: 2 affected package(s): a, b'
        self.assert_delivery(1, [reached, '[FAIL] tests (required): exit 1', ''])
        (self.root / 'fail').unlink()
        self.assert_delivery(0, [reached, '[PASS] tests (required): exit 0'])
        content = hashlib.sha256(b'// a, changed\n').hexdigest()
        self.assertEqual(self.cache()['tests#base']['dirty'], {'crates/a/src/lib.rs': content})
        self.assert_delivery(0, ['[PASS] tests (required): exit 0'], '--full')

    def test_r1_a_stack_that_cannot_start(self):
        self.declare({'id': 'infra', 'command': OK, 'stack': 'services', 'cache': False},
                     {'id': 'lenient', 'command': OK, 'stack': 'services', 'required': False, 'cache': False},
                     test_stacks=[STACK])
        self.assert_delivery(1, ['[FAIL] infra (required): ' + REFUSED, 'port taken', '',
                                 '[SKIP] lenient (optional): ' + REFUSED, 'port taken', ''])

    def test_r1_where_the_whole_output_is_kept_or_why_it_is_not(self):
        self.declare({'id': 'a/b', 'command': FAIL, 'cache': False})
        lines = ['[FAIL] a/b (required): exit 4', 'why']
        kept = self.root / 'tmp/logs'
        self.assert_delivery(1, lines + ['[INFO] a/b: whole output in {}'.format(kept / 'a_b.log')], '--log-dir', kept)
        self.assertEqual((kept / 'a_b.log').read_text(), 'why\n')
        self.write('tmp/file', '')
        code, said, _ = self.says('quality.py', '--root', self.root, '--log-dir', self.root / 'tmp/file')
        said = said.splitlines()[len(HEAD):]
        self.assertEqual((code, said[1:]), (1, lines))
        self.assertTrue(said[0].startswith('[WARN] a/b: its output could not be kept: '), said[0])

    def test_r1_a_declaration_that_cannot_be_used_stops_the_run(self):
        self.declare({'id': 'fine', 'command': OK, 'cache': False}, {'id': 'bad', 'command': 'echo'})
        self.assert_delivery(1, ['[PASS] fine (required): exit 0'],
                             errors='[FAIL] project-checks (required): bad: command must be a nonempty string array\n')


class WhileBuildingTest(OutputTest):
    def test_r1_the_end_of_a_phase_says_only_what_fails_and_the_last_lines_of_it(self):
        phase = {'when': ['phase']}
        self.declare(dict(phase, id='fine', command=OK, paths=['src/**']),
                     dict(phase, id='long', command=LONG),
                     dict(phase, id='lenient', command=FAIL, required=False),
                     dict(phase, id='absent', command=ABSENT),
                     dict(phase, id='absent-too', command=ABSENT, required=False),
                     dict(phase, id='slow', command=SLEEP, timeout_seconds=1),
                     dict(phase, id='mute', command=['sh', '-c', 'exit 5']),
                     dict(phase, id='blank', command=['sh', '-c', 'seq 20; echo; echo; exit 1']),
                     dict(phase, id='tool', command=['sh', '-c', 'echo "sh: x: not found"; exit 127']),
                     dict(phase, id='infra', command=OK, stack='services'), test_stacks=[STACK])
        expected = (['[FAIL] long (required): exit 3'] + tail(4000)[-15:]
                    + ['[FAIL] lenient (required): exit 4', 'why',
                       '[FAIL] absent (required): missing executable harness-absent-tool-123',
                       '[FAIL] absent-too (required): missing executable harness-absent-tool-123',
                       '[FAIL] slow (required): exit 124', 'began', 'timed out after 1 seconds',
                       '[FAIL] mute (required): exit 5', '[FAIL] blank (required): exit 1']
                    + [str(n) for n in range(6, 21)]
                    + ['tool not run: a tool it needs is not installed in this tree (exit 127); install the project '
                       'dependencies there',
                       '[FAIL] infra (required): ' + REFUSED, 'port taken'])
        for _ in range(2):  # the second time `fine` has its inputs unchanged
            self.assert_continuous(expected)
            self.assertEqual(self.cache(), {'fine': self.digest(OK, 'src/app.txt')})

    def test_r1_the_end_of_a_phase_with_the_packages_a_change_reaches(self):
        self.cargo({'id': 'tests', 'command': ['cargo', 'test', '{affected:cargo}'], 'when': ['phase']})
        self.assert_continuous([])
        self.assert_continuous([])
        self.write('crates/a/src/lib.rs', '// a, changed\n')
        self.write('fail', '')
        self.assert_continuous(['[FAIL] tests (required): exit 1'])
        (self.root / 'fail').unlink()
        self.assert_continuous([])
        self.assertEqual((self.root / 'runs.log').read_text().split(),
                         ['test_--workspace', 'test_-p_a_-p_b', 'test_-p_a_-p_b'])

    def test_r1_an_edit_runs_the_check_once_for_each_file(self):
        script = 'echo "in $0"; grep -q good "$0"'
        self.declare({'id': 'lint', 'command': ['sh', '-c', script, '{file}'], 'when': ['edit'], 'paths': ['src/**'],
                      'required': False})
        self.write('src/a.txt', 'good\n')
        edit = ('on-edit', '--file', 'src/app.txt', '--file', 'src/a.txt')
        self.assert_continuous(['[FAIL] lint src/app.txt (required): exit 1', 'in src/app.txt'], *edit)
        self.assertEqual(self.cache(), {'lint src/a.txt': self.digest(['sh', '-c', script, 'src/a.txt'], 'src/a.txt')})
        self.write('src/app.txt', 'good\n')
        self.assert_continuous([], *edit)


class ResultTest(OutputTest):
    """`check_run.run_check` by itself, in this process."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, self.env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_check(self, check, *args, **options):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = check_run.run_check(check, self.root, *args, **options)
        self.assertEqual((out.getvalue(), err.getvalue()), ('', ''))
        self.assertFalse([line for line in result.lines if '\n' in line], 'one line in each')
        return result

    def test_r9_it_prints_nothing_and_returns_its_result_its_lines_and_its_seconds(self):
        refused = stacks.Stacks(self.root, {'services': STACK})
        cached = ['[PASS] x (required): inputs unchanged since it last passed']
        optional_too = ({'command': ABSENT, 'required': False}, {}, True, ['[SKIP] x (optional): missing executable ' + ABSENT[0]])
        cases = (({'command': OK}, {}, True, ['[PASS] x (required): exit 0']), optional_too,
                 ({'command': OK}, {'quiet_pass': True}, True, []),
                 ({'command': FAIL}, {}, False, ['[FAIL] x (required): exit 4', 'why']),
                 ({'command': FAIL, 'required': False}, {}, True, ['[FAIL] x (optional): exit 4', 'why']),
                 ({'command': LONG}, {'shown': 9}, False, ['[FAIL] x (required): exit 3', 'ine 1999']),
                 ({'command': ABSENT}, {}, False, ['[FAIL] x (required): missing executable ' + ABSENT[0]]),
                 ({'command': OK}, {'cache': {'x': 'd'}, 'digest': 'd'}, True, cached),
                 ({'command': OK, 'stack': 'services'}, {'stacks': refused}, False,
                  ['[FAIL] x (required): ' + REFUSED, 'port taken', '']))
        for check, options, passed, lines in cases:
            result = self.run_check(dict(check, id='x'), **options)
            self.assertEqual((result.passed, result.lines), (passed, lines), check)
            self.assertEqual(result.succeeded, passed and check.get('required', True), 'an optional failure is a failure')
            ran = check['command'] is not ABSENT and 'digest' not in options and 'stack' not in check
            self.assertEqual(result.seconds > 0, ran, 'no time for a command that was not run')
        kept = self.run_check({'id': 'x', 'command': FAIL}, logs=self.root / 'tmp/logs').lines
        self.assertEqual(kept[2:], ['[INFO] x: whole output in {}'.format(self.root / 'tmp/logs/x.log')])
        self.write('tmp/file', '')
        self.assertIn('could not be kept', self.run_check({'id': 'x', 'command': FAIL}, logs=self.root / 'tmp/file').lines[0])
        slow = self.run_check({'id': 'x', 'command': [sys.executable, '-c', 'import time; time.sleep(0.4)']})
        self.assertGreaterEqual(slow.seconds, 0.4)

    def test_r9_two_at_once_in_two_threads_keep_their_lines_apart(self):
        # Each one writes, waits until the other has begun, and writes again: they do overlap.
        script = ('touch $0.began; for n in 1 2 3; do echo "$0 $n"; done; i=0; until [ -e $1.began ]; do i=$((i+1)); '
                  '[ $i -gt 200 ] && exit 9; sleep 0.05; done; for n in 4 5 6; do echo "$0 $n"; done; exit 1')
        results = {}

        def work(name, other):
            check = {'id': name, 'command': ['sh', '-c', script, 'tmp/' + name, 'tmp/' + other]}
            results[name] = check_run.run_check(check, self.root)
        threads = [threading.Thread(target=work, args=pair) for pair in (('a', 'b'), ('b', 'a'))]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(out.getvalue(), '')
        for name in 'ab':
            self.assertEqual(results[name].lines, ['[FAIL] {} (required): exit 1'.format(name)]
                             + ['tmp/{} {}'.format(name, n) for n in range(1, 7)])


if __name__ == '__main__':
    from unittest import main
    main()
