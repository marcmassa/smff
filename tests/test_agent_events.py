"""Sessions and sub-agents of an agent CLI in the activity log: what `on-agent` keeps of the event a hook receives, and
the hooks that each adapter renders to call it."""
import hashlib
import json
import os
import shutil
import subprocess
import time
from unittest import main

from m1_support import ROOT
import real_program
from test_modules import ExportTest

MANIFEST, LOG = '.agents/agentic.json', '.git/smff/activity.jsonl'
SETTINGS, HOOKS = '.claude/settings.json', '.codex/hooks.json'
TEMPLATE = ROOT / '.agents/adapters/claude-code/claude-settings.json.tmpl'
OWN = '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "./ours.sh"}]}]}}\n'
# The events in the order of a run: a session, one sub-agent of it, their ends.
NAMES = {'SessionStart': 'session started', 'SubagentStart': 'agent started', 'SubagentStop': 'agent finished',
         'SessionEnd': 'session finished'}
TURNS = ('UserPromptSubmit', 'Stop', 'StopFailure', 'Interrupt')  # tests/test_agent_turns.py

# The input of each hook with the fields of the documents of each CLI (read on 2026-12-21: code.claude.com/docs/en/hooks
# for 2.1.353, learn.chatgpt.com/docs/hooks for 0.178.0). Every value is invented.
_CLAUDE = {'session_id': '7d9f0c1e-aaaa-4bbb-8ccc-0123456789ab', 'cwd': '/home/ana/secret-client/app',
           'transcript_path': '/home/ana/.claude/projects/secret-client/7d9f0c1e.jsonl',
           'scratchpad_dir': '/tmp/claude-1000/secret-client/scratchpad'}
_AGENT = {'prompt_id': '550e8400-e29b-41d4-a716-446655440000', 'agent_id': 'a4d2c8e6f01b3957a',
          'agent_type': 'backend-implementer'}
_CODEX = {'session_id': '019b0000-1111-7222-8333-444455556666', 'cwd': '/home/ana/secret-client/app',
          'transcript_path': '/home/ana/.codex/sessions/rollout-secret.jsonl'}
_THREAD = {'turn_id': 'turn-019b-0009', 'agent_id': '019b0000-9999-7222-8333-444455557777', 'agent_type': 'explorer',
           'model': 'gpt-invented', 'permission_mode': 'default'}
INPUTS = {
    'claude-code': [
        dict(_CLAUDE, hook_event_name='SessionStart', source='startup', model='claude-invented',
             session_title='The merger nobody knows of'),
        dict(_CLAUDE, hook_event_name='SubagentStart', **_AGENT),
        dict(_CLAUDE, hook_event_name='SubagentStop', permission_mode='acceptEdits', stop_hook_active=False,
             effort={'level': 'high'}, model='claude-invented', context_window={'context_window_size': 200000},
             agent_transcript_path='/home/ana/.claude/projects/secret-client/subagents/agent-a4d2.jsonl',
             last_assistant_message='The password of the client is in the design.\nI changed `pay.py`.',
             background_tasks=[{'id': 'task-001', 'type': 'shell', 'status': 'running', 'description': 'tail the logs',
                                'command': 'tail -f /var/log/client.log'}],
             session_crons=[{'id': 'cron-001', 'schedule': '0 9 * * 1-5', 'recurring': True,
                             'prompt': 'ask how the merger goes'}], **_AGENT),
        dict(_CLAUDE, hook_event_name='SessionEnd', reason='prompt_input_exit')],
    'codex': [
        dict(_CODEX, hook_event_name='SessionStart', source='startup', model='gpt-invented', permission_mode='default'),
        dict(_CODEX, hook_event_name='SubagentStart', **_THREAD),
        dict(_CODEX, hook_event_name='SubagentStop', stop_hook_active=False,
             workspace_roots=['/home/ana/secret-client'],
             agent_transcript_path='/home/ana/.codex/sessions/rollout-secret-child.jsonl',
             last_assistant_message='The client pays late; see the notes.', **_THREAD),
        dict(_CODEX, hook_event_name='SessionEnd', reason='other')]}


def setUpModule():
    real_program.build(real_program.home_store())


def short(identifier):
    return hashlib.sha256(identifier.encode()).hexdigest()[:12]


def texts(value):
    if isinstance(value, dict):
        value = list(value.values())
    return [text for item in value for text in texts(item)] if isinstance(value, list) else [str(value)]


class AgentTest(ExportTest):
    """A project that is a git repository, with every module, and nothing in the environment that names a CLI."""

    def setUp(self):
        super().setUp()
        self.env = {key: value for key, value in self.env.items()
                    if not key.startswith(('CODEX_', 'HARNESS_', 'CLAUDE')) and key != 'GEMINI_CLI'}
        self.project = self.repository('project')

    def repository(self, name, without=()):
        project = self.copy(name, without)
        self.command('git', 'init', '-q', '-b', 'main', cwd=project)
        return project

    def bootstrap(self, *args, project=None, code=0):
        """What a command prints; its exit code is `code`."""
        result = self.command('./.agents/bootstrap.sh', *args, cwd=project or self.project, ok=False)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def tell(self, given, *options, project=None):
        """Give an event to `on-agent` as a hook does; it never answers."""
        given = given if isinstance(given, bytes) else json.dumps(given).encode()
        result = subprocess.run(['./.agents/bootstrap.sh', 'on-agent', '--hook-input'] + list(options), input=given,
                                cwd=str(project or self.project), env=self.env, capture_output=True, timeout=20)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b'', b''), given[:80])

    def told(self, project=None):
        path = (project or self.project) / LOG
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.exists() else []


class RecordTests(AgentTest):
    def test_r13_each_event_of_each_cli_is_one_line_with_its_type_and_its_identifiers_hashed(self):
        for cli, inputs in INPUTS.items():
            for given in inputs:
                before = len(self.told())
                self.tell(given, '--agent', cli)
                line, = self.told()[before:]
                self.assertRegex(line.pop('at'), r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
                expected = {'v': 1, 'event': NAMES[given['hook_event_name']], 'feature': None, 'agent': cli,
                            'worktree': 'project', 'session': short(given['session_id'])}
                if 'agent_id' in given:
                    expected.update(id=short(given['agent_id']), type=given['agent_type'])
                self.assertEqual(line, expected)

    def test_r13_no_text_of_the_input_reaches_the_log(self):
        for cli, inputs in INPUTS.items():
            for given in inputs:
                self.tell(given, '--agent', cli)
        kept = (self.project / LOG).read_text(encoding='utf-8')
        for given in sum(INPUTS.values(), []):
            for field, value in given.items():
                for text in texts(value) if field not in ('hook_event_name', 'agent_type', 'effort') else ():
                    self.assertNotIn(json.dumps(text)[1:-1], kept, field) if len(text) > 5 else None
        self.assertNotRegex(kept, r'client|/home|\.jsonl"')

    def test_r13_whatever_it_is_given_it_answers_nothing_exits_zero_and_writes_no_line(self):
        start, stop = INPUTS['claude-code'][1], INPUTS['claude-code'][2]
        for given in (b'', b'{"hook_event_name": "Subagen', b'\xff\xfe\x00', b'[]', b'null', b'"SubagentStop"', b'{}',
                      dict(start, hook_event_name='PreToolUse'), dict(start, hook_event_name=['SubagentStart']),
                      dict(start, session_id=None), dict(start, session_id=''), dict(start, session_id={'a': 1}),
                      {key: value for key, value in start.items() if key != 'agent_id'}, dict(stop, agent_id=7),
                      dict(stop, agent_type=None)):
            self.tell(given)
        self.tell(start, '--unknown-option')
        self.assertEqual(self.told(), [])

    def test_r13_a_log_that_cannot_be_written_or_is_off_or_a_broken_manifest_changes_nothing(self):
        manifest = self.project / MANIFEST
        whole = manifest.read_text(encoding='utf-8')
        for text in ('{broken', json.dumps(dict(json.loads(whole), activity={'enabled': False})),
                     json.dumps(dict(json.loads(whole), version=99, activity=None))):
            manifest.write_text(text, encoding='utf-8')
            self.tell(INPUTS['claude-code'][1])
        manifest.write_text(whole, encoding='utf-8')
        (self.project / '.git/smff').write_text('a file where the folder goes\n')
        self.tell(INPUTS['claude-code'][1])
        (self.project / '.git/smff').unlink()
        self.assertEqual(self.told(), [])

    def test_r13_an_input_that_nobody_closes_is_read_and_does_not_hold_the_session(self):
        process = subprocess.Popen(['./.agents/bootstrap.sh', 'on-agent', '--hook-input'], cwd=str(self.project),
                                   env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT)
        try:
            process.stdin.write(json.dumps(INPUTS['codex'][1]).encode())
            process.stdin.flush()
            self.assertEqual(process.wait(timeout=10), 0)
        finally:
            process.kill()
            self.assertEqual(process.communicate()[0], b'')
        self.assertEqual([line['event'] for line in self.told()], ['agent started'])

    def test_r13_without_insight_it_answers_nothing_exits_zero_and_leaves_no_log(self):
        project = self.repository('without', without=('insight',))
        for given in INPUTS['claude-code'] + [b'{broken']:
            self.tell(given, project=project)
        self.assertFalse((project / LOG).parent.exists())

    def test_r13_a_session_that_is_compacted_does_not_start_again_and_one_that_is_resumed_is_the_same(self):
        start, _, _, end = INPUTS['claude-code']
        for given in (start, dict(start, source='compact'), end, dict(start, source='resume')):
            self.tell(given)
        self.assertEqual([(line['event'], line['session']) for line in self.told()],
                         [(name, short(start['session_id'])) for name in
                          ('session started', 'session finished', 'session started')])

    def test_r13_an_agent_that_the_cli_runs_for_itself_is_not_recorded_and_any_name_of_a_role_is(self):
        stop = INPUTS['claude-code'][2]
        for name in ('', 'my-plugin:reviewer', 'Code Reviewer', 'x' * 300):
            self.tell(dict(stop, agent_type=name))
        self.assertEqual([line['type'] for line in self.told()], ['my-plugin:reviewer', 'Code-Reviewer', 'x' * 100])

    def test_r13_the_cli_is_the_one_of_the_hook_unless_the_environment_names_a_program(self):
        self.env['CLAUDECODE'] = '1'  # Codex started from a shell of Claude Code
        self.tell(INPUTS['codex'][1], '--agent', 'codex')
        self.env['HARNESS_AGENT'] = 'our-driver'
        self.tell(INPUTS['codex'][1], '--agent', 'codex')
        self.assertEqual([line['agent'] for line in self.told()], ['codex', 'our-driver'])

    def test_r13_it_takes_less_than_150_ms(self):
        quickest = 9
        for _ in range(30):  # the machine can be busy: one quick run is enough
            began = time.monotonic()
            self.tell(INPUTS['claude-code'][2], '--agent', 'claude-code')
            quickest = min(quickest, time.monotonic() - began)
            if quickest < 0.15:
                return
        self.fail('the quickest of 30 took {:.0f} ms'.format(quickest * 1000))


class RenderTests(AgentTest):
    def render(self, *clis, project=None):
        return ''.join(self.bootstrap(cli, project=project) for cli in clis)

    def hooks(self, name, project=None):
        return json.loads(((project or self.project) / name).read_text(encoding='utf-8'))['hooks']

    def run_hook(self, command, given, cwd, **env):
        result = subprocess.run(['sh', '-c', command], cwd=str(cwd), env=dict(self.env, **env), capture_output=True,
                                input=json.dumps(given).encode(), timeout=20)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b'', b''), command)

    def test_r13_without_insight_no_adapter_renders_a_hook_for_agents_and_claude_code_gets_the_bytes_of_before(self):
        project = self.repository('without', without=('insight',))
        before = set(project.rglob('*'))
        said = self.render('opencode', 'gemini-cli', 'claude-code', 'cursor', 'codex', 'antigravity', project=project)
        self.assertEqual((project / SETTINGS).read_bytes(), TEMPLATE.read_bytes())
        self.assertFalse((project / '.codex').exists())
        self.assertIn('  codex: AGENTS.md native entry + .agents/skills repo-scope skills — no generated files '
                      'required\n', said)
        for path in set(project.rglob('*')) - before:
            if path.is_file() and '__pycache__' not in path.parts:
                self.assertNotIn(b'on-agent', path.read_bytes(), path)

    def test_r13_with_insight_the_hooks_of_claude_code_come_after_the_present_ones(self):
        self.render('claude-code')
        present, found = json.loads(TEMPLATE.read_text(encoding='utf-8')), self.hooks(SETTINGS)
        self.assertEqual(set(found), set(present['hooks']) | set(NAMES) | set(TURNS))
        for event, entries in found.items():
            before = present['hooks'].get(event, [])
            self.assertEqual(entries[:len(before)], before, event)
            self.assertEqual(len(entries) - len(before), event in NAMES or event in TURNS, event)
        whole = json.loads((self.project / SETTINGS).read_text(encoding='utf-8'))
        self.assertEqual({key: value for key, value in whole.items() if key != 'hooks'},
                         {key: value for key, value in present.items() if key != 'hooks'})
        self.bootstrap('--check')

    def test_r13_the_hooks_of_codex_are_its_seven_events_within_the_time_it_allows_and_it_says_who_must_trust_them(self):
        said = self.render('codex')
        self.assertIn('AGENTS.md native entry', said)
        self.assertIn('/hooks', said)
        found = self.hooks(HOOKS)
        self.assertEqual(set(found), set(NAMES) | set(TURNS) - {'StopFailure'})
        self.assertLessEqual(found['SessionEnd'][0]['hooks'][0]['timeout'], 3)
        self.assertIn('AUTOGENERATED FROM .agents/agentic.json',
                      json.loads((self.project / HOOKS).read_text(encoding='utf-8'))['description'])
        self.command('git', 'check-ignore', '-q', HOOKS, cwd=self.project)

    def test_r13_each_rendered_command_records_its_event_and_is_silent_where_the_framework_is_older_or_gone(self):
        self.render('claude-code', 'codex')
        inner = self.project / 'docs'
        for cli, name, cwd, env in (('claude-code', SETTINGS, self.root, {'CLAUDE_PROJECT_DIR': str(self.project)}),
                                    ('codex', HOOKS, inner, {})):
            found = self.hooks(name)
            commands = {event: found[event][-1]['hooks'][0]['command'] for event in NAMES}
            for given in INPUTS[cli]:
                self.run_hook(commands[given['hook_event_name']], given, cwd, **env)
            self.assertEqual([(line['event'], line['agent']) for line in self.told()][-4:],
                             [(event, cli) for event in NAMES.values()])
            script = self.project / '.agents/bootstrap.sh'
            whole, lines = script.read_bytes(), len(self.told())
            script.write_text('#!/bin/sh\necho "No adapter for CLI $1" >&2\nexit 2\n')  # as before this command
            self.run_hook(commands['SubagentStop'], given, cwd, **env)
            script.unlink()
            self.run_hook(commands['SubagentStop'], given, cwd, **env)
            script.write_bytes(whole)
            script.chmod(0o755)
            self.assertEqual(len(self.told()), lines)

    def test_r13_the_command_of_codex_works_in_a_project_without_git(self):
        self.render('codex')
        shutil.rmtree(str(self.project / '.git'))
        self.run_hook(self.hooks(HOOKS)['SubagentStart'][0]['hooks'][0]['command'], INPUTS['codex'][1], self.project)
        self.assertIn('agent started', (self.project / '.harness/activity.jsonl').read_text(encoding='utf-8'))

    def test_r13_a_hooks_file_of_the_project_is_left_as_it_is_with_a_warning(self):
        mine = self.project / HOOKS
        mine.parent.mkdir()
        # The second is a project that took our line into its own file, as the warning says.
        for text in (OWN, OWN.replace('./ours.sh', './.agents/bootstrap.sh on-agent --hook-input')):
            mine.write_text(text, encoding='utf-8')
            said = self.render('codex')
            self.assertIn("is the project's own file; left as it is", said)
            self.assertIn('on-agent --hook-input --agent codex', said)
            self.bootstrap('codex', '--check')
            self.bootstrap('--check')
            self.assertEqual(json.loads(self.bootstrap('detect', '--clis'))['codex']['state'], 'absent')
            self.bootstrap('clean', '--all')
            self.assertEqual(mine.read_text(encoding='utf-8'), text)

    def test_r13_the_file_of_codex_is_detected_checked_for_drift_and_cleaned(self):
        self.render('codex')
        ours = self.project / HOOKS
        text = ours.read_text(encoding='utf-8')
        self.assertEqual(json.loads(self.bootstrap('detect', '--clis'))['codex'],
                         {'generated_paths': [HOOKS], 'state': 'present'})
        self.bootstrap('--check')
        ours.write_text(text.replace('on-agent', 'on-something'), encoding='utf-8')
        self.assertIn('DRIFT: ', self.bootstrap('--check', code=1))
        self.render('codex')
        self.assertEqual(ours.read_text(encoding='utf-8'), text)
        (self.project / '.codex/config.toml').write_text('model = "invented"\n')
        self.bootstrap('clean', 'codex')
        self.assertTrue(ours.exists())
        self.assertIn('removed: ' + HOOKS, self.bootstrap('clean', 'claude-code'))
        self.assertEqual([path.name for path in ours.parent.iterdir()], ['config.toml'])

    def test_r13_check_sh_looks_at_the_file_of_codex(self):
        def checked():
            step = 'section() { :; }; say() { echo "$@"; }\n' + '\n'.join(
                '{}() {{ say {} "$1"; }}'.format(name.lower(), name) for name in ('PASS', 'FAIL', 'WARN'))
            return self.command('bash', '-c', step + '\n. .agents/lib/checks/adapters.sh', cwd=self.project).stdout
        self.assertIn('WARN No CLI adapter generated', checked())
        self.render('codex')
        self.assertIn('PASS Generated adapters are in sync', checked())
        manifest = json.loads((self.project / MANIFEST).read_text(encoding='utf-8'))
        self.save_manifest(self.project, dict(manifest, target_clis=['cursor']))
        self.assertIn("generated adapter '.codex/hooks.json' belongs to 'codex' which is not in target_clis", checked())
        ours = self.project / HOOKS
        ours.write_text(ours.read_text(encoding='utf-8').replace('on-agent', 'on-something'), encoding='utf-8')
        self.assertIn('FAIL Generated adapter drift detected', checked())
        ours.write_text(OWN, encoding='utf-8')
        self.assertNotIn('codex', checked())

    def test_r13_when_insight_leaves_the_project_its_file_is_drift_and_the_next_render_takes_it_away(self):
        self.render('codex')
        (self.project / '.agents/lib/activity.py').unlink()
        self.assertIn('DRIFT: ', self.bootstrap('--check', code=1))
        self.assertIn('REMOVED: ', self.render('codex'))
        self.assertFalse((self.project / HOOKS).exists())
        self.bootstrap('--check')


if __name__ == '__main__':
    main()
