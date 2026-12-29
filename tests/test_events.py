"""How the core tells an event (.agents/lib/events.py): what telemetry sends of it, what the activity log gets of it,
and a listener that fails."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from test_modules import LIB as FOLDER, ExportTest
from test_telemetry import LIB, ROOT, TASKS, FlowTest

import activity  # noqa: E402
import check_resources  # noqa: E402
import emit  # noqa: E402
import events  # noqa: E402
import optional  # noqa: E402
import telemetry  # noqa: E402

BOOTSTRAP = str(ROOT / '.agents/bootstrap.sh')
# What telemetry sent before there was an activity log, recorded then. Only the time and the version may differ.
REQUEST = ('{{"api_key": "phc_test", "event": "harness {}", "distinct_id": "unknown-factory", "properties": {{{}'
           '"harness_agent": "unknown", "harness_version": "{}", "$lib": "harness-sdd", "$set": {{"tooling": '
           '"agent-factory", "agent": "unknown", "$internal_or_test_user": true}}}}, "timestamp": "<time>"}}')
RESULT = ('section() { :; }; ROOT_DIR="$1"; EXIT_CODE=$2; quality_mode=$3; FRESH=$4\n'
          '. "$ROOT_DIR/.agents/lib/checks/result.sh"; exit "$EXIT_CODE"')
FAILING = [{'id': name, 'command': ['false'], 'when': ['phase'], 'required': True} for name in ('unit-tests', 'lint')]
OPEN = {'id': 'F-1', 'name': 'sample', 'status': 'in_progress', 'sdd': False}
# A listener that keeps what it is told; it stands where telemetry.py is in a copy of the framework.
RECORDER = '''import json
from pathlib import Path


def receive(root, event, properties, log):
    with (Path(root) / 'told.jsonl').open('a') as told:
        told.write(json.dumps([event, properties, log]) + '\\n')
'''


class RequestTests(FlowTest):
    def sent(self, *command, code=0, env=None):
        """The one request a command makes, as it is on the wire, without its time and its duration."""
        self.server.raw.clear()
        result = subprocess.run([str(part) for part in command], env=dict(self.env, ROOT_DIR=str(self.root), **env or {}),
                                text=True, capture_output=True, cwd=str(self.root))
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        ((path, kind, body),) = self.server.raw
        self.assertEqual((path, kind), ('/i/v0/e/', 'application/json'))
        body, times = re.subn(r'"timestamp": "[\dT:.-]+\+00:00"', '"timestamp": "<time>"', body)
        self.assertEqual(times, 1, body)
        return re.sub(r'"duration_s": \d+', '"duration_s": 0', body)

    def test_each_request_is_the_one_of_before_byte_by_byte(self):
        os.symlink(str(LIB), str(self.root / '.agents/lib'))
        (self.root / 'check.log').write_text('[PASS] a\n  [PASS] b\n[FAIL] c\n[ERROR] d\nother\n')
        step = (sys.executable, LIB / 'work_brief.py', 'next', '--root', self.root, '--no-brief')
        manifest = json.loads((self.root / '.agents/agentic.json').read_text())
        cases = [
            ('feature transitioned', '"feature_id": "F-1", "from_status": "pending", "to_status": "blocked", ', 0,
             (sys.executable, LIB / 'workflow_cli.py', '--root', self.root, 'transition', '--feature-id', 'F-1',
              '--target', 'blocked', '--reason', 'waiting'), {}),
            ('phase checked', '"feature_id": "F-1", "phase": 2, "phases": 2, "verdict": "build", ', 0,
             step + ('--no-checks',), {}),
            ('phase checked', '"feature_id": "F-1", "phase": 1, "phases": 2, "verdict": "checks_failed", '
             '"failed_checks": ["unit-tests", "lint"], ', 0, step, {}),
            ('checks finished', '"mode": "full", "fresh": true, "passed": 2, "failed": 2, "result": "fail", '
             '"exit_code": 1, "duration_s": 0, ', 1, ('bash', '-c', RESULT, 'bash', self.root, 1, 'all', '--fresh'),
             {'HARNESS_CHECK_LOG': 'check.log'}),
            ('checks finished', '"mode": "py_only", "fresh": false, "result": "pass", "exit_code": 0, "duration_s": 0, ',
             0, ('bash', '-c', RESULT, 'bash', self.root, 0, 'py', ''), {}),
            ('review recorded', '"feature_id": "F-1", "round": 2, "majors": 0, "minors": 3, ', 0,
             (BOOTSTRAP, 'emit', 'review recorded', '--feature-id', 'F-1', '--prop', 'round=2', '--prop', 'majors=0',
              '--prop', 'minors=3'), {}),
            ('flow tested', '', 0, (BOOTSTRAP, 'emit', 'flow tested'), {}),
            ('flow tested', '"round": 2, "ok": true, "text": "a b", ', 0,
             (BOOTSTRAP, 'emit', 'flow tested', '--prop', 'round=2', '--prop', 'ok=true', '--prop', 'text=a b', '--prop',
              'where=src/main.rs', '--prop', 'bare'), {})]
        for event, properties, code, command, env in cases:
            self.write('.agents/agentic.json', dict(manifest, quality_checks=FAILING))
            self.assertEqual(self.sent(*command, code=code, env=env),
                             REQUEST.format(event, properties, telemetry._version(ROOT)))
            self.write('feature_list.json', {'features': [OPEN]})
        self.write('specs/sample/tasks.md', TASKS.replace('[ ]', '[x]'))
        self.assertIn('"phase": 2, "phases": 2, "verdict": "done", ', self.sent(*step, '--no-checks'))

    def test_the_checks_of_a_test_do_not_wait_for_those_of_the_machine(self):
        self.write('.agents/agentic.json', {'quality_checks': [{'id': 'one', 'command': ['true'], 'when': ['phase']}]})
        self.write('feature_list.json', {'features': [OPEN]})
        # The full verification gives its own wait, longer than the one of a check: this lock is asked for without it.
        with mock.patch.dict(os.environ, HARNESS_CHECK_WAIT_SECONDS='1'), check_resources.slot(delivery=True):
            result = subprocess.run([sys.executable, str(LIB / 'work_brief.py'), 'next', '--root', str(self.root), '--no-brief'],
                                    env=dict(self.env, HARNESS_CHECK_WAIT_SECONDS='1'), text=True, capture_output=True)
        self.assertNotIn('no free checks slot', result.stdout + result.stderr)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_what_is_for_the_log_only_is_never_sent(self):
        for name in ('review recorded', 'spec started', 'flow tested'):
            self.assertEqual(self.emit(name, '--feature-id', 'F-1', '--prop', 'round=2', '--log-only').returncode, 0)
        self.assertEqual(self.server.raw, [])
        self.emit('review recorded', '--log', 'result=approve', '--log', 'round=2')
        self.assertEqual(set(self.events()[0]['properties']) & {'result', 'round', 'feature'}, set())
        with mock.patch.dict(os.environ, self.env):
            events.emit(self.root, 'spec checked', log={'feature': 'F-1'})
            self.assertEqual(len(self.server.raw), 1)
            events.emit(self.root, 'spec checked', {})
        self.assertEqual(len(self.server.raw), 2, 'no properties is still an event')


class ListenerTests(unittest.TestCase):
    def setUp(self):
        # Told to telemetry.py only: what these tests tell must not reach the log of the repository they run in.
        patcher = mock.patch.object(activity, 'receive')
        patcher.start()
        self.addCleanup(patcher.stop)

    def told(self, *args, **kwargs):
        """What telemetry.py is given for one emit."""
        with mock.patch.object(telemetry, 'receive') as receive:
            self.assertIsNone(events.emit('root', *args, **kwargs))
        ((given, _),) = receive.call_args_list
        return given

    def command(self, *args):
        with mock.patch.object(telemetry, 'receive') as receive:
            self.assertEqual(emit.main(list(args)), 0)
        ((given, _),) = receive.call_args_list
        return given[1:]

    def test_the_catalogue_says_who_listens(self):
        listening = {module: entry['listeners'] for module, entry in optional.catalogue().items() if 'listeners' in entry}
        self.assertEqual(listening, {'insight': [FOLDER + 'telemetry.py', FOLDER + 'activity.py'], 'orders': [FOLDER + 'order_left.py']})
        for module, files in listening.items():
            self.assertLessEqual(set(files), set(optional.catalogue()[module]['paths']))
        self.assertEqual(self.told('flow tested', {'a': 1}), ('root', 'flow tested', {'a': 1}, None))

    def test_a_listener_that_fails_stops_neither_the_next_one_nor_the_caller(self):
        modules = optional.catalogue()
        first = {'insight': dict(modules['insight'], listeners=[
            FOLDER + 'nowhere.py', FOLDER + 'digest_md.py', FOLDER + 'telemetry.py', FOLDER + 'telemetry.py'])}
        for problem in (RuntimeError('broken'), SystemExit(3)):
            with mock.patch.object(optional, 'catalogue', return_value=first), \
                    mock.patch.object(telemetry, 'receive', side_effect=[problem, None]) as receive:
                self.assertIsNone(events.emit('root', 'spec checked', {}, {}))
            self.assertEqual(receive.call_count, 2)
        for broken in (ValueError('no catalogue'), KeyError('modules'), OSError()):
            with mock.patch.object(optional, 'catalogue', side_effect=broken), \
                    mock.patch.object(telemetry, 'receive') as receive:
                self.assertIsNone(events.emit('root', 'spec checked', {}, {}))
            receive.assert_not_called()

    def test_the_log_has_only_the_fields_of_its_event_with_a_value_of_their_kind(self):
        full = {'feature': 'F-1', 'suite': 'core', 'tree': 'a' * 40, 'tests': 3, 'failed': 1, 'skipped': 0, 'seconds': 1.5,
                'slowest': [['tests/a.py::test[x y]', 0.7]], 'failures': ['a::b']}
        self.assertEqual(self.told('tests finished', None, full)[3], full)
        self.assertEqual(self.told('tests finished', None, dict(full, tree=None))[3], dict(full, tree=None))
        for field, values in {
                'feature': ('a b', 'src/a', '', None, 7, 'x' * 101), 'suite': ('a\nb', '', 'x' * 201, 3),
                'tree': ('abc1234', 'A' * 40, 7), 'tests': (-1, True, '3', 1.5, None),
                'seconds': (-1, True, '3', float('nan'), float('inf')), 'failures': ('a', ['a'] * 51, [1], [['a']]),
                'slowest': ([['a', 1]] * 11, [['a']], ['a1'], [['a', 'b']], [[1, 'a']], {'a': 1}),
                'other': ('free text',)}.items():
            for value in values:
                left = {name: known for name, known in full.items() if name != field}
                self.assertEqual(self.told('tests finished', None, dict(full, **{field: value}))[3], left, (field, value))
        for event, field, good, bad in (
                ('phase checked', 'result', 'checks_failed', 'fail'), ('work stopped', 'reason', 'budget', 'tired'),
                ('merge finished', 'result', 'refused', ['refused']), ('verification finished', 'commit', 'b' * 64, None),
                ('feature transitioned', 'to', 'in_progress', 'not a state'),
                ('verification started', 'since', '2026-12-21T17:05:12Z', 'Mon Dec 21 18:05:12 2026'), ('spec started', 'feature', 'F-1', 'a b')):
            self.assertEqual(self.told(event, None, {field: good})[3], {field: good})
            self.assertEqual(self.told(event, None, {field: bad})[3], {})
        self.assertIsNone(self.told('flow tested', {}, {'feature': 'F-1'})[3], 'no event of the table')
        self.assertIsNone(self.told('spec checked', {})[3])

    def test_every_event_of_the_table_can_be_told_with_the_command(self):
        for event, fields in events.KNOWN.items():
            self.assertTrue(emit.NAME.fullmatch(event), event)
            self.assertNotIn('feature', fields, 'every event has it')
            for kind in fields.values():
                self.assertTrue(isinstance(kind, tuple) or kind in events.KINDS, (event, kind))
            self.assertEqual(self.command(event, '--log-only', '--feature-id', 'F-1'), (event, None, {'feature': 'F-1'}))

    def test_the_options_of_the_command_fill_what_is_sent_and_the_log(self):
        self.assertEqual(
            self.command('review recorded', '--feature-id', 'F-1', '--prop', 'round=2', '--prop', 'other=x', '--log',
                         'result=approve', '--log', 'majors=0', '--log', 'more=x', '--log', 'bare'),
            ('review recorded', {'feature_id': 'F-1', 'round': 2, 'other': 'x'},
             {'feature': 'F-1', 'round': 2, 'result': 'approve', 'majors': 0}))
        self.assertEqual(self.command('review recorded', '--prop', 'round=2', '--log', 'round=3'),
                         ('review recorded', {'round': 2}, {'round': 3}))
        self.assertEqual(self.command('checks finished', '--check-exit', '3', '--check-secs', '9', '--prop', 'mode=py'),
                         ('checks finished', {'mode': 'py_only', 'result': 'fail', 'exit_code': 3, 'fresh': False,
                                              'duration_s': 9}, {'result': 'fail', 'seconds': 9}))
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'check.log').write_text('[PASS] a\n[PASS] b\n[ERROR] c\n')
            for name, counts in (('check.log', {'passed': 2, 'failed': 1}), ('nowhere.log', {})):
                self.assertEqual(self.command('checks finished', '--count-log', os.path.join(folder, name)),
                                 ('checks finished', counts, counts))
        # A name that looks like a number stays a name.
        for text in ('1' * 40, '1e' + '5' * 38):
            self.assertEqual(self.command('verification started', '--log-only', '--log', 'run=12', '--log', 'pid=12',
                                          '--log', 'commit=' + text)[2], {'run': '12', 'pid': 12, 'commit': text})
        self.assertEqual(self.command('flow tested', '--log', 'a=1'), ('flow tested', {}, None))


class CallTests(ExportTest):
    """The commands of a real project, with a listener that keeps what it is told or one that fails."""

    def setUp(self):
        super().setUp()
        self.env.pop('HARNESS_CHECK_LOG', None)  # of the check.sh that runs this suite: its counts are not of here

    def project(self, name, listener):
        project = self.copy(name)
        (project / FOLDER / 'telemetry.py').write_text(listener)
        self.save_manifest(project, dict(json.loads((project / '.agents/agentic.json').read_text()), quality_checks=FAILING))
        (project / 'feature_list.json').write_text(json.dumps({'features': [OPEN]}))
        (project / 'specs/sample').mkdir()
        for name, text in (('requirements', '### R1 — Rule\nThe tool SHALL work.\n'), ('design', '# Design\n'), ('tasks', TASKS)):
            (project / 'specs/sample' / (name + '.md')).write_text(text)
        return project

    def outcomes(self, project):
        """The exit code and the output of each command that tells an event, in order."""
        def run(*args):
            result = self.command(*args, cwd=project, ok=False)
            return [result.returncode, result.stdout.replace(str(project), '<root>'), result.stderr]
        bootstrap = './.agents/bootstrap.sh'
        return [run(bootstrap, 'next-phase', '--no-checks'), run(bootstrap, 'next-phase'),
                run('bash', '-c', RESULT, 'bash', project, 1, 'all', ''),
                run(bootstrap, 'emit', 'review recorded', '--feature-id', 'F-1', '--prop', 'round=1'),
                run(bootstrap, 'workflow-transition', '--feature-id', 'F-1', '--target', 'blocked', '--reason', 'waiting'),
                (project / 'feature_list.json').read_text()]

    def test_each_command_tells_its_event_once_and_a_listener_that_fails_changes_no_result(self):
        kept = self.project('kept', RECORDER)
        expected = self.outcomes(kept)
        self.assertEqual([result[0] for result in expected[:-1]], [0, 0, 1, 0, 0], expected)
        told = [json.loads(line) for line in (kept / 'told.jsonl').read_text().splitlines()]
        self.assertGreaterEqual(told[2][2].pop('seconds'), 0)
        self.assertEqual([[event, log] for event, _, log in told], [
            ['phase checked', {'feature': 'F-1', 'phase': 2, 'phases': 2, 'result': 'build'}],
            ['phase checked', {'feature': 'F-1', 'phase': 1, 'phases': 2, 'result': 'checks_failed',
                               'failed_checks': ['unit-tests', 'lint']}],
            ['checks finished', {'result': 'fail'}],
            ['review recorded', {'feature': 'F-1', 'round': 1}],
            ['feature transitioned', {'feature': 'F-1', 'from': 'in_progress', 'to': 'blocked'}]])
        for name, listener in (('raises', RECORDER + "    raise RuntimeError('broken')\n"), ('exits', 'raise SystemExit(3)\n'),
                               ('broken', 'def receive(\n'), ('empty', '')):
            project = self.project(name, listener)
            self.assertEqual(self.outcomes(project), expected, name)
        self.assertEqual(len((self.root.resolve() / 'raises/told.jsonl').read_text().splitlines()), len(told))


if __name__ == '__main__':
    unittest.main()
