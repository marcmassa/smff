"""Throwaway service stacks: started on first use, their addresses exported, always stopped, orphans swept."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from m1_support import ROOT, RepositoryTest

sys.path.insert(0, str(ROOT / '.agents/lib'))

import check_resources  # noqa: E402
import quality  # noqa: E402
import stacks  # noqa: E402

STACK = '''#!/bin/sh
echo "$1 $HARNESS_STACK_NAME" >> stack.log
if [ "$1" = up ]; then
  [ -f refuse ] && { echo "port taken" >&2; exit 3; }
  echo "starting..."
  echo "SERVICE_URL=tcp://127.0.0.1:4$$"
fi
'''
SHOW = ['python3', '-c', 'import os; open("seen.log", "a").write(os.environ.get("SERVICE_URL", "-") + "\\n")']


class StacksTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        self.locks = tempfile.TemporaryDirectory()
        self.addCleanup(self.locks.cleanup)
        patcher = mock.patch.object(check_resources, 'lock_folder', lambda: Path(self.locks.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        subprocess.run(['git', 'init', '-q'], cwd=str(self.root), check=True)
        self.write('.gitignore', '*.log\nrefuse\n')
        self.write('stack.sh', STACK)
        self.write('src/app.py', 'x = 1\n')

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def declare(self, *checks):
        self.write('.agents/agentic.json', json.dumps({
            'quality_checks': list(checks),
            'test_stacks': [{'id': 'services', 'up': ['sh', 'stack.sh', 'up'], 'down': ['sh', 'stack.sh', 'down']}]}))

    def lines(self, name):
        path = self.root / name
        return path.read_text().splitlines() if path.exists() else []

    def delivery(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = quality.main(['--root', str(self.root)] + list(extra))
        return code, out.getvalue()

    def registry(self):
        path = Path(self.locks.name) / stacks.REGISTRY
        return json.loads(path.read_text() or '[]') if path.exists() else []

    def test_a_stack_starts_once_for_the_checks_naming_it_and_stops_when_the_run_ends(self):
        self.declare({'id': 'infra', 'command': SHOW, 'stack': 'services', 'paths': ['src/**']},
                     {'id': 'more', 'command': SHOW, 'stack': 'services', 'paths': ['src/**']},
                     {'id': 'plain', 'command': SHOW, 'paths': ['src/**']})
        self.assertEqual(self.delivery()[0], 0)
        events = self.lines('stack.log')
        self.assertEqual([event.split()[0] for event in events], ['up', 'down'])
        name = events[0].split()[1]
        self.assertEqual(events[1].split()[1], name, 'up and down get the same name')
        self.assertTrue(name.endswith('-services-{}'.format(os.getpid())))
        seen = self.lines('seen.log')
        self.assertEqual(len(seen), 3)
        self.assertTrue(seen[0].startswith('tcp://127.0.0.1:4') and seen[0] == seen[1])
        self.assertEqual(seen[2], '-', 'a check not naming the stack does not get its addresses')
        self.assertEqual(self.registry(), [], 'a stopped stack is no longer recorded')
        self.delivery()
        self.assertEqual(len(self.lines('stack.log')), 2, 'every check passed from the cache: no stack started')

    def test_a_stack_that_cannot_start_fails_its_checks_with_the_reason_and_is_stopped(self):
        self.declare({'id': 'infra', 'command': SHOW, 'stack': 'services'},
                     {'id': 'optional', 'command': SHOW, 'stack': 'services', 'required': False})
        self.write('refuse', '')
        code, said = self.delivery()
        self.assertEqual(code, 1)
        self.assertIn('[FAIL] infra (required): stack services did not start (exit 3):\nport taken', said)
        self.assertIn('[SKIP] optional (optional): stack services did not start', said)
        self.assertEqual([event.split()[0] for event in self.lines('stack.log')], ['up', 'down'],
                         'tried once, and stopped in case it half started')
        self.assertEqual(self.lines('seen.log'), [])

    def test_a_start_that_times_out_stops_everything_it_started_before_the_stop_runs(self):
        self.write('slow.sh', '#!/bin/sh\nsh -c \'echo $$ > child.pid; exec sleep 60\' &\nwait\n')
        self.write('.agents/agentic.json', json.dumps({
            'quality_checks': [{'id': 'infra', 'command': SHOW, 'stack': 'services'}],
            'test_stacks': [{'id': 'services', 'up': ['sh', 'slow.sh'], 'down': ['sh', 'stack.sh', 'down'],
                             'timeout_seconds': 1}]}))
        started = time.monotonic()
        code, said = self.delivery()
        self.assertLess(time.monotonic() - started, 20, 'the timeout bounds the start')
        self.assertEqual(code, 1)
        self.assertIn('stack services did not start (exit 124):\ntimed out after 1 seconds', said)
        child = int((self.root / 'child.pid').read_text())
        with self.assertRaises(ProcessLookupError, msg='the command the start launched is stopped too'):
            os.kill(child, 0)
        self.assertEqual([event.split()[0] for event in self.lines('stack.log')], ['down'])

    def test_a_stack_left_by_a_run_that_died_is_stopped_by_the_next_run(self):
        self.declare({'id': 'infra', 'command': SHOW, 'stack': 'services'})
        dead = subprocess.Popen(['true'])
        dead.wait()
        orphan = {'name': 'old-services-{}'.format(dead.pid), 'pid': dead.pid, 'root': str(self.root),
                  'down': ['sh', 'stack.sh', 'down'], 'timeout': 30}
        alive = dict(orphan, name='busy-services-1', pid=os.getpid())
        (Path(self.locks.name) / stacks.REGISTRY).write_text(json.dumps([orphan, alive]))
        self.delivery()
        events = self.lines('stack.log')
        self.assertEqual(events[0], 'down old-services-{}'.format(dead.pid))
        self.assertNotIn('down busy-services-1', events, 'a stack whose run is alive is left alone')
        self.assertEqual([entry['name'] for entry in self.registry()], ['busy-services-1'])

    def test_bad_declarations_are_refused(self):
        self.write('.agents/agentic.json', json.dumps({'quality_checks': [
            {'id': 'infra', 'command': SHOW, 'stack': 'missing'}]}))
        with self.assertRaisesRegex(ValueError, 'stack missing is not declared'):
            self.delivery()
        for bad in ({'id': 'Bad', 'up': ['x'], 'down': ['y']}, {'id': 'a', 'up': [], 'down': ['y']},
                    {'id': 'a', 'up': ['x'], 'down': ['y'], 'timeout_seconds': 0}):
            with self.assertRaises(ValueError):
                stacks.declared({'test_stacks': [bad]})


if __name__ == '__main__':
    unittest.main()
