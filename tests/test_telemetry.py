#!/usr/bin/env python3
"""Opt-in flow telemetry: off by default, never fails a command, sends only guarded properties."""
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / '.agents' / 'lib'
sys.path.insert(0, str(LIB))

import events  # noqa: E402
import telemetry  # noqa: E402

TASKS = '## Phase 1 — Intake\n\n- [x] **T1** — Store _(R1)_\n\n## Phase 2 — Worker\n\n- [ ] **T2** — Queue _(R1)_\n'


class Collector(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        self.server.raw.append((self.path, self.headers.get('Content-Type'), body.decode()))
        self.server.received.append((self.path, json.loads(body)))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{}')

    def log_message(self, *args):
        pass


class FlowTest(unittest.TestCase):
    """A small project whose telemetry goes to a server of this test."""

    def setUp(self):
        self.server = http.server.HTTPServer(('127.0.0.1', 0), Collector)
        self.server.received, self.server.raw = [], []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.host = 'http://127.0.0.1:{}'.format(self.server.server_address[1])
        temp = tempfile.TemporaryDirectory(prefix='harness-telemetry-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(('GIT_', 'CODEX_', 'HARNESS_', 'POSTHOG_')) and key not in ('CLAUDECODE', 'GEMINI_CLI', 'ROOT_DIR')}
        locks = tempfile.TemporaryDirectory(prefix='harness-locks-')  # the checks that a test runs take no turn of the machine's
        self.addCleanup(locks.cleanup)
        self.env.update(HARNESS_TELEMETRY_SYNC='1', POSTHOG_API_KEY='phc_test', TMPDIR=locks.name)
        self.write('.agents/agentic.json', {'telemetry': {'posthog': {'host': self.host}}})
        self.write('feature_list.json', {'features': [{'id': 'F-1', 'name': 'sample', 'status': 'pending', 'sdd': False}]})
        self.write('specs/sample/requirements.md', '### R1 — Rule\nThe tool SHALL work.\n')
        self.write('specs/sample/design.md', '# Design\n')
        spec = self.root / 'specs/sample/tasks.md'
        spec.write_text(TASKS)

    def write(self, relative, data):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data) if not isinstance(data, str) else data)

    def emit(self, *extra, env=None):
        return subprocess.run([sys.executable, str(LIB / 'emit.py'), *extra, '--root', str(self.root)],
                              env=env or self.env, text=True, capture_output=True)

    def events(self):
        return [body for _, body in self.server.received]

    def transition(self, target):
        return subprocess.run([sys.executable, str(LIB / 'workflow_cli.py'), '--root', str(self.root), 'transition',
                               '--feature-id', 'F-1', '--target', target, '--reason', 'waiting'],
                              env=self.env, text=True, capture_output=True, cwd=str(self.root))


class TelemetryTest(FlowTest):
    # --- off unless configured ----------------------------------------------
    def test_nothing_is_sent_without_the_manifest_key(self):
        self.write('.agents/agentic.json', {})
        self.assertEqual(self.emit('flow tested').returncode, 0)
        self.assertEqual(self.events(), [])

    def test_nothing_is_sent_without_the_token_env(self):
        env = dict(self.env)
        del env['POSTHOG_API_KEY']
        self.assertEqual(self.emit('flow tested', env=env).returncode, 0)
        self.assertEqual(self.events(), [])

    def test_nothing_is_sent_when_the_switch_is_off(self):
        self.assertEqual(self.emit('flow tested', env=dict(self.env, HARNESS_TELEMETRY='off')).returncode, 0)
        self.assertEqual(self.events(), [])

    # --- payload ------------------------------------------------------------
    def test_payload_has_event_distinct_id_agent_and_person_properties(self):
        self.emit('flow tested', '--feature-id', 'F-1', '--prop', 'round=2', '--prop', 'ok=true', '--prop', 'ratio=0.5',
                  env=dict(self.env, CLAUDECODE='1'))
        (path,) = [p for p, _ in self.server.received]
        self.assertEqual(path, '/i/v0/e/')
        (event,) = self.events()
        self.assertEqual(event['api_key'], 'phc_test')
        self.assertEqual(event['event'], 'harness flow tested')
        self.assertEqual(event['distinct_id'], 'claude-code-factory')
        self.assertTrue(event['timestamp'])
        props = event['properties']
        self.assertEqual((props['feature_id'], props['round'], props['ok'], props['ratio']), ('F-1', 2, True, 0.5))
        self.assertEqual(props['harness_agent'], 'claude-code')
        self.assertEqual(props['$lib'], 'harness-sdd')
        self.assertEqual(props['harness_version'], telemetry._version(ROOT))
        self.assertEqual(props['$set'], {'tooling': 'agent-factory', 'agent': 'claude-code', '$internal_or_test_user': True})
        self.assertNotIn('harness_project', props)

    def test_agent_detection_and_overrides(self):
        for extra, agent in (({'CODEX_HOME': 'x'}, 'codex'), ({'GEMINI_CLI': '1'}, 'gemini'), ({}, 'unknown'),
                             ({'CLAUDECODE': '1', 'HARNESS_AGENT': 'custom'}, 'custom')):
            self.server.received.clear()
            self.emit('flow tested', env=dict(self.env, **extra))
            self.assertEqual(self.events()[0]['distinct_id'], agent + '-factory')
        self.server.received.clear()
        self.emit('flow tested', env=dict(self.env, HARNESS_TELEMETRY_DISTINCT_ID='me'))
        self.assertEqual(self.events()[0]['distinct_id'], 'me')

    def test_project_label_is_sent_only_when_configured(self):
        self.write('.agents/agentic.json', {'telemetry': {'posthog': {'host': self.host, 'project_label': 'demo'}}})
        self.emit('flow tested')
        self.assertEqual(self.events()[0]['properties']['harness_project'], 'demo')

    def test_unsafe_values_are_dropped(self):
        with mock.patch.dict(os.environ, self.env):
            events.emit(self.root, 'flow tested', {
                'path': '/etc/passwd', 'long': 'a' * 65, 'nested': {'a': 1}, 'Bad Key': 'x', 'ok_text': 'build',
                'ids': ['a-1', 'b-2'], 'bad_list': ['a/b'], 'n': 3})
        props = self.events()[0]['properties']
        self.assertEqual({k: props[k] for k in ('ok_text', 'ids', 'n')}, {'ok_text': 'build', 'ids': ['a-1', 'b-2'], 'n': 3})
        for key in ('path', 'long', 'nested', 'Bad Key', 'bad_list'):
            self.assertNotIn(key, props)
        self.server.received.clear()
        self.emit('flow tested', '--prop', 'where=src/main.rs')
        self.assertNotIn('where', self.events()[0]['properties'])

    def test_an_invalid_event_name_is_a_usage_error(self):
        for name in ('Bad', 'x', 'has/slash', '1abc'):
            result = self.emit(name)
            self.assertEqual(result.returncode, 2, name)
        self.assertEqual(self.events(), [])

    # --- never fails a command ----------------------------------------------
    def test_an_unreachable_host_does_not_change_the_exit_code(self):
        self.write('.agents/agentic.json', {'telemetry': {'posthog': {'host': 'http://127.0.0.1:9'}}})
        self.assertEqual(self.emit('flow tested').returncode, 0)
        result = self.transition('blocked')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads((self.root / 'feature_list.json').read_text())['features'][0]['status'], 'blocked')

    def test_the_detached_sender_returns_without_waiting(self):
        env = {k: v for k, v in self.env.items() if k != 'HARNESS_TELEMETRY_SYNC'}
        self.write('.agents/agentic.json', {'telemetry': {'posthog': {'host': 'http://10.255.255.1'}}})
        import time
        start = time.time()
        self.assertEqual(self.emit('flow tested', env=env).returncode, 0)
        self.assertLess(time.time() - start, 2.5)

    # --- emit points ---------------------------------------------------------
    def test_a_successful_transition_sends_from_and_to(self):
        result = self.transition('blocked')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        (event,) = self.events()
        self.assertEqual(event['event'], 'harness feature transitioned')
        props = event['properties']
        self.assertEqual((props['feature_id'], props['from_status'], props['to_status']), ('F-1', 'pending', 'blocked'))

    def test_a_refused_transition_sends_nothing(self):
        self.assertNotEqual(self.transition('pending').returncode, 0)
        self.assertEqual(self.events(), [])

    def test_next_phase_sends_one_phase_checked_event(self):
        self.write('feature_list.json', {'features': [{'id': 'F-1', 'name': 'sample', 'status': 'in_progress', 'sdd': False}]})
        result = subprocess.run([sys.executable, str(LIB / 'work_brief.py'), 'next', '--root', str(self.root),
                                 '--no-checks', '--no-brief'], env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        (event,) = self.events()
        self.assertEqual(event['event'], 'harness phase checked')
        props = event['properties']
        self.assertEqual((props['feature_id'], props['phase'], props['phases'], props['verdict']), ('F-1', 2, 2, 'build'))

    # --- check.sh --------------------------------------------------------------
    def test_check_sh_emits_once_from_the_real_run_only(self):
        modules = ROOT / '.agents/lib/checks'
        text = (ROOT / 'check.sh').read_text() + '\n'.join(p.read_text() for p in modules.glob('*.sh'))
        self.assertEqual(text.count(' insight emit "checks finished"'), 1)
        text = (modules / 'options.sh').read_text()
        quiet = text[text.index('if $QUIET; then'):text.index('if ! $USE_COLOR')]
        self.assertNotRegex(quiet, r'telemetry|insight emit')
        self.assertTrue(quiet.rstrip().endswith('fi'))
        self.assertIn('exit "$code"', quiet)  # the quiet wrapper exits before the emit block

    def test_the_result_block_sends_the_event_and_keeps_the_result(self):
        os.symlink(str(LIB), str(self.root / '.agents/lib'))
        script = 'section() { :; }; ROOT_DIR="$1"; EXIT_CODE=1; quality_mode=all; FRESH=--fresh\n' \
                 '. "$ROOT_DIR/.agents/lib/checks/result.sh"; exit "$EXIT_CODE"'
        result = subprocess.run(['bash', '-c', script, 'bash', str(self.root)], env=self.env, text=True,
                                capture_output=True)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        (event,) = self.events()
        self.assertEqual(event['event'], 'harness checks finished')
        props = event['properties']
        self.assertEqual((props['result'], props['mode'], props['fresh']), ('fail', 'full', True))

    def test_the_bootstrap_emit_command_dispatches(self):
        result = subprocess.run([str(ROOT / '.agents/bootstrap.sh'), 'emit', 'review recorded', '--feature-id', 'F-1',
                                 '--prop', 'majors=0'], env=dict(self.env, ROOT_DIR=str(self.root)),
                                text=True, capture_output=True, cwd=str(ROOT))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        (event,) = self.events()
        self.assertEqual(event['event'], 'harness review recorded')
        self.assertEqual(event['properties']['majors'], 0)


if __name__ == '__main__':
    unittest.main()
