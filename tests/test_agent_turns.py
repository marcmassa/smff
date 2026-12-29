"""The turns of a session in the activity log (R25): what `on-agent` keeps of the events that begin and end a turn, the
hooks that each adapter renders for them, and what the panel says of a CLI of a project whose sessions are not recorded."""
import json
import subprocess
import time
from unittest import main

from panel_support import LIB
from test_agent_events import HOOKS, INPUTS as STARTS, LOG, MANIFEST, OWN, SETTINGS, AgentTest, setUpModule, short, texts  # noqa: F401

import panel_hooks  # noqa: E402
import panel_read  # noqa: E402
import panel_swarm  # noqa: E402

TURNS = {'UserPromptSubmit': 'turn started', 'Stop': 'turn finished', 'Interrupt': 'turn finished',
         'StopFailure': 'turn finished'}
TEMPLATES = {'claude-code': LIB.parent / 'adapters/claude-code/agent-hooks.json.tmpl',
             'codex': LIB.parent / 'adapters/codex/hooks.json.tmpl'}
# The input of each hook with the fields that the documents of each CLI give (as read on 2026-12-21 for this phase: the
# prompt, the turn of Codex, the last answer, `source` and `reason` of an interruption in Claude Code). The other fields
# of `StopFailure`, and every value, are invented: the documents seen do not list them.
_CLAUDE = {'session_id': '7d9f0c1e-aaaa-4bbb-8ccc-0123456789ab', 'cwd': '/home/ana/secret-client/app',
           'transcript_path': '/home/ana/.claude/projects/secret-client/7d9f0c1e.jsonl', 'permission_mode': 'default'}
_CODEX = {'session_id': '019b0000-1111-7222-8333-444455556666', 'cwd': '/home/ana/secret-client/app',
          'transcript_path': '/home/ana/.codex/sessions/rollout-secret.jsonl', 'model': 'gpt-invented'}
INPUTS = {
    'claude-code': [
        dict(_CLAUDE, hook_event_name='UserPromptSubmit', prompt='The client is ACME; its password is hunter22'),
        dict(_CLAUDE, hook_event_name='Stop', stop_hook_active=False, last_assistant_message='I paid the bill of ACME.'),
        dict(_CLAUDE, hook_event_name='Interrupt', source='escape-key-invented', reason='stopped by Ana, invented'),
        dict(_CLAUDE, hook_event_name='StopFailure', error='overloaded-invented', error_details='529 for ACME, invented',
             last_assistant_message='Half an answer about ACME')],
    'codex': [
        dict(_CODEX, hook_event_name='UserPromptSubmit', turn_id='turn-019b-0007', prompt='Move the money of ACME'),
        dict(_CODEX, hook_event_name='Stop', turn_id='turn-019b-0007', stop_hook_active=False,
             last_assistant_message='The money of ACME moved.'),
        dict(_CODEX, hook_event_name='Interrupt', turn_id='turn-019b-0008')]}


class TurnTest(AgentTest):
    def swarm(self, project=None):
        """The sessions of today as the panel sees them now."""
        raw = panel_read.read(project or self.project)
        return [one for one in panel_swarm.swarm(raw, now=int(time.time())) if one['kind'] == 'session']

    def clis(self, project=None):
        return {one['cli']: one for one in panel_read.read(project or self.project)['clis']}

    def declare(self, *clis, project=None, **more):
        project = project or self.project
        manifest = json.loads((project / MANIFEST).read_text(encoding='utf-8'))
        self.save_manifest(project, dict(manifest, target_clis=list(clis), **more))


class RecordTests(TurnTest):
    def test_r25_each_turn_event_of_each_cli_is_one_line_with_its_session_alone(self):
        for cli, inputs in INPUTS.items():
            for given in inputs:
                before = len(self.told())
                self.tell(given, '--agent', cli)
                line, = self.told()[before:]
                self.assertRegex(line.pop('at'), r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
                self.assertEqual(line, {'v': 1, 'event': TURNS[given['hook_event_name']], 'feature': None, 'agent': cli,
                                        'worktree': 'project', 'session': short(given['session_id'])})

    def test_r25_nothing_of_the_prompt_or_the_answer_is_written(self):
        for cli, inputs in INPUTS.items():
            for given in inputs:
                self.tell(given, '--agent', cli)
        kept = (self.project / LOG).read_text(encoding='utf-8')
        for given in sum(INPUTS.values(), []):
            for field, value in given.items():
                for text in texts(value) if field != 'hook_event_name' else ():
                    self.assertNotIn(json.dumps(text)[1:-1], kept, field) if len(text) > 5 else None
        self.assertNotRegex(kept, r'(?i)acme|hunter|turn-019b|/home|invented')

    def test_r25_a_turn_without_its_session_is_not_written_and_only_a_compacted_start_opens_nothing(self):
        start = INPUTS['claude-code'][0]
        for given in (dict(start, session_id=None), dict(start, session_id=''), {'hook_event_name': 'Stop'}):
            self.tell(given)
        self.tell(dict(INPUTS['claude-code'][2], source='compact'))
        self.assertEqual([line['event'] for line in self.told()], ['turn finished'], 'only a compacted start opens nothing')


class RenderTests(TurnTest):
    def test_r25_both_clis_run_on_agent_on_each_turn_after_the_present_hooks_print_nothing_and_exit_0(self):
        for cli, name in (('claude-code', SETTINGS), ('codex', HOOKS)):
            self.bootstrap(cli)
            hooks = json.loads((self.project / name).read_text(encoding='utf-8'))['hooks']
            self.assertEqual(set(TURNS) & set(hooks), {given['hook_event_name'] for given in INPUTS[cli]})
            for given in INPUTS[cli]:
                entries = hooks[given['hook_event_name']]
                self.assertEqual(entries[-1]['hooks'][0]['command'], hooks['SessionStart'][-1]['hooks'][0]['command'])
                env = {'CLAUDE_PROJECT_DIR': str(self.project)} if cli == 'claude-code' else {}
                self.run_hook(entries[-1]['hooks'][0]['command'], given, self.project / 'docs', **env)
            self.assertEqual([line['event'] for line in self.told()[-len(INPUTS[cli]):]],
                             [TURNS[given['hook_event_name']] for given in INPUTS[cli]])
        settings = json.loads((self.project / SETTINGS).read_text(encoding='utf-8'))['hooks']
        self.assertIn('on-run-end', settings['Stop'][0]['hooks'][0]['command'], 'the run-end refresh stays first')
        self.assertLessEqual(json.loads((self.project / HOOKS).read_text(encoding='utf-8'))['hooks']['Interrupt'][0][
            'hooks'][0]['timeout'], 3, 'Codex gives an interruption 3 seconds at most')
        self.bootstrap('--check')

    def run_hook(self, command, given, cwd, **env):
        result = subprocess.run(['sh', '-c', command], cwd=str(cwd), env=dict(self.env, **env), capture_output=True,
                                input=json.dumps(given).encode(), timeout=20)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, b'', b''), command)

    def test_r25_a_codex_hooks_file_of_the_project_is_left_alone_with_the_lines_to_add(self):
        mine = self.project / HOOKS
        mine.parent.mkdir()
        rendered = json.loads(TEMPLATES['codex'].read_text(encoding='utf-8'))['hooks']
        own = json.loads(OWN)
        own['hooks']['SessionStart'] = rendered['SessionStart']
        mine.write_text(json.dumps(own), encoding='utf-8')
        said = self.bootstrap('codex')
        self.assertIn("is the project's own file; left as it is", said)
        missing = [event for event in rendered if event != 'SessionStart']
        for event in missing:
            self.assertIn(event, said)
        self.assertNotIn('SessionStart', said)
        self.assertIn(rendered['SessionStart'][0]['hooks'][0]['command'], said, 'the command as the adapter renders it')
        self.assertEqual(json.loads(mine.read_text(encoding='utf-8')), own)
        self.declare('codex')
        found = self.clis()['codex']
        self.assertEqual((found['recorded'], found['reason'], found['file'], found['missing']),
                         (False, 'own-file', HOOKS, missing))


class PanelTests(TurnTest):
    def test_r25_an_interrupted_turn_ends_and_its_session_stops_working(self):
        start, _, interrupt = INPUTS['codex']
        self.tell(STARTS['codex'][0], '--agent', 'codex')
        self.tell(start, '--agent', 'codex')
        session, = self.swarm()
        self.assertEqual((session['working'], session['started'], session['cli'], len(session['turns'])), (True, True, 'codex', 1))
        self.tell(interrupt, '--agent', 'codex')
        session, = self.swarm()
        self.assertEqual((session['working'], session['to'], session['turns'][0][2]), (False, None, 'log'))

    def test_r25_a_session_without_its_start_counts_from_its_first_turn(self):
        self.tell(INPUTS['claude-code'][0], '--agent', 'claude-code')
        session, = self.swarm()
        self.assertEqual((session['started'], session['working'], session['from']), (False, True, session['turns'][0][0]))
        self.assertEqual(session['session'], short(_CLAUDE['session_id']))

    def test_r25_a_turn_without_its_end_ends_with_its_session(self):
        self.tell(STARTS['claude-code'][0], '--agent', 'claude-code')
        self.tell(INPUTS['claude-code'][0], '--agent', 'claude-code')
        self.tell(STARTS['claude-code'][3], '--agent', 'claude-code')
        session, = self.swarm()
        self.assertEqual((session['working'], session['turns'][0][2], session['turns'][0][1]), (False, 'session', session['to']))

    def test_r25_the_panel_says_which_cli_is_not_recorded_why_and_what_is_missing(self):
        self.declare('claude-code', 'codex', 'cursor')
        found = self.clis()
        self.assertEqual({cli: (one['recorded'], one['reason']) for cli, one in found.items()}, {
            'claude-code': (False, 'not-rendered'), 'codex': (False, 'not-rendered'), 'cursor': (False, 'no-hooks')})
        self.bootstrap('claude-code')
        self.bootstrap('codex')
        self.assertEqual([self.clis()[cli]['reason'] for cli in ('claude-code', 'codex')], ['silent', 'silent'])
        self.tell(STARTS['codex'][0], '--agent', 'codex')
        self.assertEqual(self.clis()['codex']['reason'], 'turns', 'sessions without turns: it was open before the hooks')
        self.tell(INPUTS['codex'][0], '--agent', 'codex')
        self.assertEqual((self.clis()['codex']['recorded'], self.clis()['codex']['reason']), (True, None))
        older = self.project / HOOKS  # rendered before the turns were recorded
        hooks = json.loads(older.read_text(encoding='utf-8'))
        for event in ('UserPromptSubmit', 'Stop', 'Interrupt'):
            del hooks['hooks'][event]
        older.write_text(json.dumps(hooks), encoding='utf-8')
        found = self.clis()['codex']
        self.assertEqual((found['recorded'], found['reason'], found['missing']),
                         (False, 'missing', ['UserPromptSubmit', 'Stop', 'Interrupt']))
        self.declare('codex', activity={'enabled': False})
        self.assertEqual(self.clis()['codex']['reason'], 'off')

    def test_r25_a_cli_that_the_log_names_counts_as_used_even_when_it_is_not_declared(self):
        self.declare('claude-code')
        self.bootstrap('claude-code')
        self.tell(STARTS['codex'][1], '--agent', 'codex')
        found = self.clis()
        self.assertEqual({cli: (one['declared'], one['reason']) for cli, one in found.items()},
                         {'claude-code': (True, 'silent'), 'codex': (False, 'not-rendered')})

    def test_r25_a_project_without_insight_says_so_and_records_no_turn(self):
        project = self.repository('without', without=('insight',))
        self.declare('claude-code', 'codex', project=project)
        for cli in ('claude-code', 'codex'):
            self.bootstrap(cli, project=project)
            for given in INPUTS[cli]:
                self.tell(given, '--agent', cli, project=project)
        self.assertFalse((project / LOG).parent.exists())
        self.assertEqual({cli: (one['recorded'], one['reason']) for cli, one in self.clis(project).items()},
                         {'claude-code': (False, 'insight'), 'codex': (False, 'insight')})

    def test_r25_a_hooks_file_that_cannot_be_read_is_not_known_with_the_reason(self):
        self.declare('codex', 'claude-code')
        (self.project / '.claude').mkdir()
        (self.project / HOOKS).parent.mkdir()
        (self.project / HOOKS).write_text('{"hooks": ', encoding='utf-8')
        (self.project / '.claude/settings.local.json').symlink_to('/etc/hosts')
        found = self.clis()
        self.assertEqual([(found[cli]['recorded'], found[cli]['reason']) for cli in ('codex', 'claude-code')],
                         [(None, 'unreadable')] * 2)
        self.assertEqual([found[cli]['why'] for cli in ('codex', 'claude-code')],
                         ['it is not valid JSON', 'it is a link that leaves the project'])

    def test_r25_hooks_in_a_file_the_panel_does_not_read_by_event_are_not_known(self):
        self.declare('codex')
        (self.project / '.codex').mkdir()
        (self.project / '.codex/config.toml').write_text(
            '[[hooks.Stop]]\n[[hooks.Stop.hooks]]\ncommand = "./.agents/bootstrap.sh on-agent --hook-input"\n')
        found = self.clis()['codex']
        self.assertEqual((found['recorded'], found['reason'], found['file']), (None, 'elsewhere', '.codex/config.toml'))

    def test_r25_the_panel_looks_for_the_events_that_the_adapters_render(self):
        for cli, template in TEMPLATES.items():
            said = json.loads(template.read_text(encoding='utf-8'))
            self.assertEqual(list(panel_hooks.EVENTS[cli]), list(said.get('hooks', said)), cli)

    def test_r25_a_new_hooks_file_makes_the_panel_read_again(self):
        self.declare('codex')
        before = panel_read.stamp(self.project)
        self.bootstrap('codex')
        self.assertNotEqual(panel_read.stamp(self.project), before)


if __name__ == '__main__':
    main()
