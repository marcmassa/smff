"""What runs together, what does not and what is said and kept, in real runs of a project with a plan
(.agents/lib/check_pace.py).

Each check is a small command that writes in `events` when it starts and when it ends. What must go together waits for the
others, and what must not lingers a moment, so that a run that is wrong is seen: a slow machine never fails a run that is right.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from m1_support import ROOT, RepositoryTest

LIB = ROOT / '.agents/lib'
sys.path.insert(0, str(LIB))

import check_resources  # noqa: E402

JOB = '''import os, sys, time
name, *words = sys.argv[1:]
def note(sign):
    with open("events", "a") as events:
        events.write(sign + name + "\\n")
note("+")
code = 0
for word in words:
    what, _, value = word.partition("=")
    if what == "meet":  # until all of them have started
        limit = time.monotonic() + 60
        while not {"+" + other for other in value.split(",")} <= set(open("events").read().split()):
            if time.monotonic() > limit:
                sys.exit("alone")
            time.sleep(0.01)
    elif what == "linger":
        time.sleep(float(value or 0.5))
    elif what == "say":
        for line in range(int(value)):
            print(name, line, flush=line % 100 == 0)
    elif what == "write":
        open(value, "w").write("made\\n")
    elif what == "env":
        open("env-" + name, "w").write(" ".join(os.environ.get(one, "-") for one in value.split(",")))
    elif what == "exit":
        code = int(value)
note("-")
sys.exit(code)
'''
STACK = '''echo "$1" >> stack.log
if [ "$1" = down ] && [ -f stuck ]; then echo "cannot stop"; exit 5; fi
if [ "$1" = up ]; then
  tries=0
  while [ -f patient ] && ! grep -q +plain events; do
    tries=$((tries + 1)); [ $tries -lt 200 ] || exit 4; sleep 0.1
  done
  if [ -f refuse ]; then echo "port taken" >&2; exit 3; fi
  echo "SERVICE_URL=here"
fi
'''
# The limits are given, so that the tests are the same on a machine with fewer cores.
RUN = 'import sys\nsys.path.insert(0, {!r})\nimport check_resources, check_run, quality, optional\n' \
      'check_resources.budgets = lambda: ({}, {})\n{}\nsys.exit(quality.main(sys.argv[1:]))\n'
SHARE = 'HARNESS_CHECK_CORES_SHARE,CARGO_BUILD_JOBS,RUST_TEST_THREADS'


def job(name, *words, **members):
    return dict({'id': name, 'command': [sys.executable, 'job.py', name] + list(words)}, **members)


class PaceTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        for name in ('job.py', 'stack.sh', 'src/a.txt'):
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text({'job.py': JOB, 'stack.sh': STACK}.get(name, 'one\n'))
        (self.root / 'tmp').mkdir()
        (self.root / '.agents').mkdir()
        for name in list(self.env):
            if name.startswith('HARNESS_') or name in SHARE:
                del self.env[name]
        # What a supervisor tells its planner: without it, a run is part of another one.
        self.env.update(TMPDIR=str(self.root / 'tmp'), HARNESS_CHECK_SESSION='1', HARNESS_CHECK_GROUPS=str(self.root / 'tmp/notes'))

    def declare(self, *checks):
        self.save_manifest(self.root, {
            'check_plan': {'enabled': True}, 'quality_checks': list(checks),
            'test_stacks': [{'id': 'services', 'up': ['sh', 'stack.sh', 'up'], 'down': ['sh', 'stack.sh', 'down']}]})

    def go(self, *checks, options=(), cores=4, memory=1000, before='', **env):
        """Run the project with these checks: (exit code, what it printed). `self.err` has what went to stderr."""
        if checks:
            self.declare(*checks)
        (self.root / 'events').write_text('')
        done = subprocess.run([sys.executable, '-c', RUN.format(str(LIB), memory, cores, before), '--root', str(self.root)]
                              + list(options), cwd=str(self.root), env=dict(self.env, **env), text=True,
                              capture_output=True, timeout=300)
        self.err = done.stderr
        return done.returncode, done.stdout

    def events(self):
        return (self.root / 'events').read_text().split()

    def together(self, **weights):
        """The most that the weights of the checks that ran at once added up to; without a weight, 1."""
        now = most = 0
        for event in self.events():
            weight = weights.get(event[1:], 1)
            now += weight if event[0] == '+' else -weight
            most = max(most, now)
        self.assertEqual(now, 0, 'each one that started ended')
        return most

    def kept(self, name):
        path = self.root / '.harness' / name
        return json.loads(path.read_text()) if path.exists() else {}

    def remember(self, times):
        (self.root / '.harness').mkdir(exist_ok=True)
        (self.root / '.harness/check-times.json').write_text(times if isinstance(times, str) else json.dumps(times))


class TogetherTests(PaceTest):
    def test_r4_as_many_as_the_cores_and_never_more(self):
        first = [job(name, 'meet=a,b,c', 'linger') for name in 'abc']
        code, out = self.go(*first, *[job(name, 'linger') for name in 'de'], job('two', 'linger', cores=2), cores=3)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.together(two=2), 3)

    def test_r4_the_memory_of_the_last_time_counts(self):
        self.remember({name: {'mib': 400} for name in 'abcd'})
        code, out = self.go(job('a', 'meet=a,b', 'linger'), job('b', 'meet=a,b', 'linger'), job('c', 'linger'), job('d', 'linger'))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.together(), 2)
        self.assertTrue(all(1 <= entry['mib'] < 400 for entry in self.kept('check-times.json').values()), 'measured again')

    def test_r4_what_needs_more_than_a_limit_runs_alone(self):
        self.remember({'fat': {'mib': 5000}})
        code, out = self.go(job('a', 'linger'), job('wide', 'linger', cores=9), job('fat', 'linger'), job('b', 'linger'))
        self.assertEqual(code, 0, out)
        self.assertLessEqual(self.together(wide=10, fat=10), 10)

    def test_r5_never_two_with_one_resource(self):
        code, out = self.go(job('a', 'meet=a,free', 'linger', uses=['db', 'port']), job('b', 'linger', uses=['port']),
                            job('c', 'linger', uses=['db']), job('d', 'linger', uses=['db']), job('free', 'meet=a,free'))
        self.assertEqual(code, 0, out)
        self.assertLessEqual(self.together(a=10, b=5, c=5, d=6, free=0), 10)

    def test_r5_what_smff_discovers_goes_one_at_a_time_in_the_light_stage(self):
        for name in 'xy':
            (self.root / 'charts' / name).mkdir(parents=True)
        (self.root / 'bin').mkdir()
        (self.root / 'bin/helm').write_text('#!/bin/sh\nexec "{}" job.py "$(basename "$2")" linger\n'.format(sys.executable))
        (self.root / 'bin/helm').chmod(0o755)
        code, out = self.go(job('big', heavy=True), job('a', 'linger'), PATH=str(self.root / 'bin') + os.pathsep + self.env['PATH'])
        self.assertEqual((code, self.events()[-2:]), (0, ['+big', '-big']), out)
        self.assertLessEqual(self.together(x=10, y=10), 11)
        self.assertIn('[PASS] helm-x (required): exit 0 (', out)

    def test_r6_the_parts_of_a_check_go_together_and_each_has_its_result(self):
        parts = {'id': 'p', 'command': [sys.executable, 'job.py', 'p{part}', 'meet=p1,p2,p3', 'say={part}'], 'parts': 3,
                 'paths': ['src/**']}
        code, out = self.go(parts)
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(self.kept('check-cache.json')), ['p 1/3', 'p 2/3', 'p 3/3'])
        self.assertEqual(sorted(self.kept('check-times.json')), ['p 1/3', 'p 2/3', 'p 3/3'])
        self.assertEqual(sorted(re.findall(r'\[PASS\] (p ./3) \(required\): exit 0 \(', out)), ['p 1/3', 'p 2/3', 'p 3/3'])

    def test_r7_serial_runs_one_at_a_time_the_longest_first(self):
        self.remember({'b': {'seconds': 5}, 'd': {'seconds': 9}, 'a': 'broken', 'c': {'seconds': 'x'}})
        checks = [job(name, 'env=' + SHARE, cores=2) for name in 'abcd']
        code, out = self.go(*checks, HARNESS_CHECK_SERIAL='1')
        self.assertEqual((code, self.events()), (0, ['+d', '-d', '+b', '-b', '+a', '-a', '+c', '-c']), out)
        self.assertEqual((self.root / 'env-a').read_text(), '2 2 2', 'a command is told its real cores')
        for broken in ('{', '[1]'):
            self.remember(broken)
            self.assertEqual(self.go(HARNESS_CHECK_SERIAL='1')[0], 0)
            self.assertEqual(self.events()[::2], ['+a', '+b', '+c', '+d'])
            self.assertEqual(sorted(self.kept('check-times.json')), ['a', 'b', 'c', 'd'])

    def test_r4_the_cores_that_a_command_is_told(self):
        (self.root / 'Cargo.toml').write_text('')
        word = 'env=' + SHARE
        checks = job('none', word), job('three', word, cores=3), job('many', word, cores=64)
        self.assertEqual(self.go(*checks)[0], 0)
        self.assertEqual([(self.root / ('env-' + one['id'])).read_text() for one in checks], ['1 2 2', '3 3 3', '4 4 4'])
        self.assertEqual(self.go(CARGO_BUILD_JOBS='7')[0], 0)
        self.assertEqual([(self.root / ('env-' + one['id'])).read_text() for one in checks], ['1 7 2', '3 7 3', '4 7 4'])


class FailureTests(PaceTest):
    def test_r3_no_heavy_check_after_a_light_failure(self):
        code, out = self.go(job('big', heavy=True), job('bad', 'meet=bad,good', 'exit=3'), job('good', 'meet=bad,good', 'linger'),
                            job('late', 'exit=4', needs=['good']), job('full', when=['full']), options=['--full'])
        self.assertEqual(code, 1)
        self.assertEqual(sorted(self.events()), sorted(sign + name for name in ('bad', 'good', 'late') for sign in '+-'))
        for line in (r'\[FAIL\] bad \(required\): exit 3 \(', r'\[PASS\] good \(required\): exit 0 \(',
                     r'\[FAIL\] late \(required\): exit 4 \(', r'\[SKIP\] big: not run, the light stage failed$',
                     r'\[SKIP\] full: not run, the light stage failed$', r'.*light stage [\d.]+ s, heavy stage not run;'):
            self.assertRegex(out, '(?m)^' + line)

    def test_r3_an_optional_light_failure_and_a_heavy_one_let_the_others_run(self):
        code, _out = self.go(job('bad', 'exit=3', required=False), job('big', 'exit=1', heavy=True), job('huge', heavy=True))
        self.assertEqual((code, self.together() > 0, self.events()[:2]), (1, True, ['+bad', '-bad']))
        self.assertIn('-huge', self.events())
        self.assertEqual(self.go(job('bad', 'exit=3', required=False), job('big', heavy=True))[0], 0)

    def test_r3_python_that_does_not_compile_stops_the_heavy_stage_too(self):
        (self.root / 'src/bad.py').write_text('def (:\n')
        code, out = self.go(job('light'), job('big', heavy=True))
        self.assertEqual((code, self.events()), (1, ['+light', '-light']))
        self.assertIn('[SKIP] big: not run, the light stage failed\n', out)

    def test_r5_a_need_ends_first_and_one_that_failed_stops_who_needs_it(self):
        self.assertEqual(self.go(job('b', needs=['a']), job('a', 'linger'))[0], 0)
        self.assertEqual(self.events(), ['+a', '-a', '+b', '-b'])
        code, out = self.go(job('b', needs=['a']), job('a', 'exit=1', required=False), job('c', required=False, needs=['b']))
        self.assertEqual((code, self.events()), (1, ['+a', '-a']))
        self.assertIn('\n[FAIL] b (required): not run, it needs a\n[SKIP] c (optional): not run, it needs b\n', out)

    def test_r12_a_time_limit(self):
        code, out = self.go(job('slow', 'linger=60', timeout_seconds=1), job('other', 'linger'), job('big', heavy=True))
        self.assertEqual(code, 1)
        self.assertRegex(out, r'\[FAIL\] slow \(required\): exit 124 \([\d.]+ s\)\n\ntimed out after 1 seconds\n')
        self.assertIn('-other', self.events())
        self.assertNotIn('+big', self.events())

    def test_r3_an_error_in_a_thread_is_a_failure_of_its_check(self):
        tool = self.root / 'tool'
        tool.write_text('#!/no/such/interpreter\n')
        tool.chmod(0o755)
        broken = {'id': 'broken', 'command': [str(tool)], 'paths': ['src/**']}
        code, out = self.go(broken, job('other', 'linger'), job('big', heavy=True))
        self.assertEqual((code, self.events()), (1, ['+other', '-other']))
        self.assertRegex(out, r'(?m)^\[FAIL\] broken \(required\): FileNotFoundError: .*/tool')
        self.assertEqual((self.kept('check-cache.json'), list(self.kept('check-times.json'))), ({}, ['other']))
        self.assertEqual(self.go(dict(broken, required=False), job('other'))[0], 0)
        for error in ('SystemExit(0)', 'KeyboardInterrupt()'):
            code, out = self.go(job('a'), before='def bad(*_): raise {}\ncheck_run.execute = bad'.format(error))
            self.assertEqual(code, 1)
            self.assertIn('[FAIL] a (required): ' + error.split('(')[0], out)

    def test_r3_an_error_before_the_command_is_a_failure_of_its_check(self):
        both = {'id': 'both', 'command': ['sh', '{affected:cargo}', '{owners:cargo}']}
        code, out = self.go(both, job('other'))
        self.assertEqual((code, self.events()), (1, ['+other', '-other']))
        self.assertIn('[FAIL] both (required): ValueError: a check command may name one package selector', out)

    def test_r12_an_error_of_the_run_itself_leaves_no_command_behind(self):
        code, _out = self.go(job('quick', 'meet=slow'), job('slow', 'linger=2'), before=(
            'import check_pace\ndef bad(lines): raise OSError("closed")\ncheck_pace._say = bad\n'
            'main = quality.main\ndef safe(argv):\n    try: return main(argv)\n    except OSError: return 9\nquality.main = safe'))
        self.assertEqual((code, self.events()[-1]), (9, '-slow'))


class SaidTests(PaceTest):
    def test_r9_long_outputs_at_once_are_not_mixed(self):
        names = ['a', 'b', 'c', 'd']
        meet = 'meet=' + ','.join(names)
        code, out = self.go(*[job(name, meet, 'say=3000', 'exit=2') for name in names], options=['--log-dir', 'logs'])
        self.assertEqual((code, self.together()), (1, 4))
        blocks = re.split(r'(?m)^\[FAIL\] (.) \(required\): exit 2 \([\d.]+ s\)\n', out)[1:]
        self.assertEqual(sorted(blocks[::2]), names)
        for name, text in zip(blocks[::2], blocks[1::2]):
            whole = ''.join('{} {}\n'.format(name, line) for line in range(3000))
            path = self.root / 'logs' / (name + '.log')
            self.assertEqual(path.read_text(), whole)
            self.assertTrue(text.startswith(whole[-6000:] + '[INFO] {}: whole output in logs/{}.log\n'.format(name, name)), text[:200])

    def test_r8_the_seconds_and_the_totals(self):
        checks = job('a', 'linger', paths=['src/**']), job('b', 'linger', heavy=True)
        code, out = self.go(*checks, HARNESS_CHECK_WAITED='12.3')
        number = r'(\d+\.\d) s'
        lines = [line for line in out.splitlines() if ' s' in line and re.search(number, line)]
        said = [re.fullmatch(pattern, line) for pattern, line in zip((
            r'\[PASS\] a \(required\): exit 0 \(' + number + r'\)', r'\[PASS\] b \(required\): exit 0 \(' + number + r'\)',
            r'\[INFO\] time of the checks: {0} in total, light stage {0}, heavy stage {0}; before them, 12\.3 s waiting for the turn '
            r'on the machine; one after another they add up to {0}'.format(number)), lines)]
        self.assertTrue(len(said) == 3 and all(said), out)
        a, b = (float(found.group(1)) for found in said[:2])
        total, light, heavy, added_up = map(float, said[2].groups())
        self.assertTrue(a >= 0.5 and b >= 0.5 and light >= a - 0.1 and heavy >= b - 0.1, out)
        self.assertAlmostEqual(added_up, a + b, delta=0.16)
        self.assertGreaterEqual(total, light + heavy - 0.16)
        self.assertEqual(code, 0)
        out = self.go()[1]
        self.assertIn('[PASS] a (required): inputs unchanged since it last passed\n', out)
        self.assertIn('the wait for the turn on the machine is not known', out)
        self.assertIn('[NOTE] always run, because they declare no `paths`: b\n', out)

    def test_r8_a_supervised_run_is_told_how_long_it_waited(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile() as out, \
                patch.object(check_resources.tempfile, 'gettempdir', return_value=folder), \
                patch.dict(os.environ, HARNESS_CHECK_WAIT_SECONDS='60'):  # the full verification waits longer, in its own pool
            held, pause = check_resources.slot(delivery=True), time.sleep
            held.__enter__()

            def release(_seconds):
                if held.gen.gi_frame:
                    pause(0.3)
                    held.__exit__(None, None, None)
            with patch.object(check_resources.time, 'sleep', side_effect=release):
                check_resources.run([sys.executable, '-c', 'import os; print(os.environ["HARNESS_CHECK_WAITED"])'],
                                    {name: value for name, value in self.env.items() if name != 'HARNESS_CHECK_SESSION'},
                                    delivery=True, stdout=out)
            out.seek(0)
            self.assertGreaterEqual(float(out.read()), 0.3)


if __name__ == '__main__':
    unittest.main()
