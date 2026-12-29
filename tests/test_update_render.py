"""An update that renders the agent CLIs of the project, and its undoing (.agents/lib/update_render.py)."""
import contextlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
from unittest import main, mock

from install_support import ROOT
from test_install_settings import RECORD, SettingsTest
from test_update import KILLED

import install_record  # noqa: E402
import inventory  # noqa: E402
import update  # noqa: E402
import update_journal  # noqa: E402
import update_render  # noqa: E402

ADAPTER = '.agents/adapters/claude-code/'
SETTINGS, NEW, GONE = '.claude/settings.json', '.claude/workflows/new.js', '.claude/commands/check.md'
MINE = 'ours\n'
AGENTS = ['.claude/agents/architect-qa.md', '.claude/agents/implementer.md']  # the first ones that it writes
# The project's renderer, replaced by one that is killed or that fails when it has written some files.
BROKEN = '''
import os, signal, sys
import render_adapters
_write, _left = render_adapters.write_file, [6]
def _broken(path, *rest):
    import render_core
    if render_core.NOTED is None and not rest[1]:
        _left[0] -= 1
        if not _left[0]:
            {}
    return _write(path, *rest)
render_adapters.write_file = _broken
'''


class RenderTest(SettingsTest):
    """A project of the release `self.release` with Claude Code and Codex, and a later release, `self.next`."""

    def setUp(self):
        super().setUp()
        self.shape('claude-code', 'codex')
        self.next = self.root.resolve() / 'next'
        shutil.copytree(str(self.release), str(self.next))
        self.change(ADAPTER + 'claude-settings.json.tmpl', '"Read(./AGENTS.md)"', '"Read(./NEW.md)",\n      "Read(./AGENTS.md)"')
        self.change(ADAPTER + 'claude-agents/_template.md.tmpl', '\n---\n', '\n---\n\nNew.\n')
        (self.next / ADAPTER / 'claude-workflows/new.js').write_text('export const meta = {}\n')
        self.record_release()

    def change(self, name, old, new):
        path = self.next / name
        text = path.read_text(encoding='utf-8')
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding='utf-8')

    def record_release(self):
        shutil.rmtree(str(self.next / '.harness'))
        install_record.create(self.next)

    def break_the_render(self, how):
        self.change('.agents/adapters/_common/render.py', '\ndef main() -> int:', BROKEN.format(how) + '\n\ndef main() -> int:')
        self.record_release()

    def everything(self):
        """{path: (mode, content or target)} of all of it but the backups, the lock and the folders of Python."""
        return {path.relative_to(self.project).as_posix(): (
            path.lstat().st_mode, os.readlink(str(path)) if path.is_symlink() else path.is_file() and path.read_bytes())
            for path in self.project.rglob('*') if '.harness/backups' not in path.as_posix() and '__pycache__' not in str(path)}

    def differ(self, before, after):
        return {name for name in set(before) | set(after) if before.get(name) != after.get(name)}

    def plan(self, render=True):
        return update.plan_update(self.project, self.next, render)

    def apply(self, render=True):
        return update.apply_update(self.project, self.next, self.plan(render)['plan_digest'], render)

    def drop_command(self, name):
        path = self.project / '.agents/agentic.json'
        commands = json.loads(path.read_text(encoding='utf-8'))['commands']
        self.manifest(commands=[command for command in commands if command['name'] != name])


class PlanTests(RenderTest):
    def test_r4_the_plan_names_the_edited_generated_files_and_changes_nothing(self):
        plain = self.plan(render=False)
        self.assertNotIn('render', plain)
        self.assertEqual(self.plan()['render'], {'clis': ['claude-code', 'codex'], 'edited': {}})
        clean = self.plan()['plan_digest']
        self.write(SETTINGS)
        self.write('.claude/commands/ours.md')
        self.write('.claude/settings.local.json')
        before = self.everything()
        plan = self.plan()
        self.assertEqual(list(plan['render']['edited']), [SETTINGS])
        self.assertEqual(len({clean, plan['plan_digest'], plain['plan_digest']}), 3)
        self.assertEqual(self.plan(render=False), plain, 'the same without the option')
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(update.main(['--release', str(self.next), 'plan', str(self.project), '--render']), 0)
        self.assertIn('  render   claude-code, codex\n  edited   {}  ('.format(SETTINGS), said.getvalue())
        self.assertEqual(self.everything(), before)

    def test_r4_a_generated_file_edited_after_the_plan_stops_it(self):
        for render_first in (True, False):
            digest = self.plan(render_first)['plan_digest']
            self.write(SETTINGS, MINE + str(render_first))
            before = self.everything()
            with self.assertRaisesRegex(ValueError, 'run update-plan again, with --render'):
                update.apply_update(self.project, self.next, digest, True)
            self.assertEqual(self.everything(), before)

    def test_r4_a_generated_file_edited_while_it_applies_stops_it(self):
        before, real = self.everything(), update_journal._mutate

        def mutate(*args):
            self.write(SETTINGS)
            real(*args)
        with mock.patch.object(update_journal, '_mutate', mutate), \
                self.assertRaisesRegex(ValueError, SETTINGS + ' changed after planning; nothing was applied'):
            self.apply()
        self.assertEqual(self.differ(before, self.everything()), {SETTINGS})
        self.assertEqual((self.project / SETTINGS).read_text(), MINE)

    def test_r4_a_link_where_a_render_writes_is_refused(self):
        outside = self.root / 'outside.json'
        outside.write_text(MINE)
        (self.project / SETTINGS).unlink()
        (self.project / SETTINGS).symlink_to(outside)
        before = self.everything()
        self.assertRaisesRegex(ValueError, 'claude-code cannot be rendered: ' + SETTINGS + ' is a link', self.plan)
        self.assertEqual((self.everything(), outside.read_text()), (before, MINE))
        self.apply(render=False)
        self.assertEqual(outside.read_text(), MINE)

    def test_r5_a_project_that_never_rendered_gets_no_adapter(self):
        self.say('clean', '--all')
        self.assertEqual(self.plan()['render'], {'clis': [], 'edited': {}})
        self.apply()
        self.assertFalse((self.project / '.claude').exists())


class ApplyTests(RenderTest):
    def test_r5_r6_each_cli_is_rendered_and_undoing_returns_every_byte(self):
        self.write('.claude/settings.local.json').chmod(0o600)
        self.write('.claude/worktrees/x/ours.txt')
        (self.project / '.claude/ours.md').symlink_to('settings.local.json')
        self.write(SETTINGS)
        (self.project / SETTINGS).chmod(0o640)
        self.drop_command('check')  # its generated file goes with this render
        before = self.everything()
        journal = self.apply()
        self.assertEqual(journal['rendered'], {'clis': ['claude-code', 'codex'], 'changed': AGENTS + [GONE, SETTINGS, NEW],
                                               'replaced': [SETTINGS]})
        self.assertIn('Read(./NEW.md)', (self.project / SETTINGS).read_text())
        self.assertFalse((self.project / GONE).exists())
        self.assertEqual(list(self.project.rglob('__pycache__')), [])
        self.say('claude-code', '--check')
        self.say('version')
        self.assertFalse((self.project / '.harness/backups' / journal['id'] / 'generated/.claude/worktrees').exists())
        update.restore_update(self.project, identifier=journal['id'])
        self.assertEqual(self.differ(before, self.everything()), set())

    def test_r6_undoing_takes_away_a_role_that_the_render_created(self):
        shutil.rmtree(str(self.project / '.agents/subagents/implementer'))
        before = self.everything()
        self.apply()
        self.assertTrue((self.project / '.agents/subagents/implementer/SUBAGENT.md').is_file())
        update.restore_update(self.project)
        self.assertEqual(self.differ(before, self.everything()), set())

    def test_r6_undoing_names_a_generated_file_edited_after_and_not_one_rendered_again(self):
        before = self.everything()
        self.apply()
        self.drop_command('check')
        self.say('claude-code')
        self.write(SETTINGS)
        edited = self.everything()
        with self.assertRaisesRegex(ValueError, 'would overwrite: {}. Rerun'.format(SETTINGS)):
            update.restore_update(self.project)
        self.assertEqual(self.everything(), edited)
        (self.project / SETTINGS).unlink()
        role = '.agents/subagents/implementer/SUBAGENT.md'
        self.write(role, (self.project / role).read_text() + MINE)
        self.say('claude-code')  # so a file that the update changed has another text, which a render wrote
        result = subprocess.run([sys.executable, '-c', KILLED, str(ROOT / '.agents/lib'), '_copy', '2', 'restore',
                                 str(self.project)], capture_output=True, text=True)
        self.assertEqual(result.returncode, -signal.SIGKILL, result.stderr)
        update.restore_update(self.project)  # it goes on, and still knows which files a render wrote
        self.assertEqual(self.differ(before, self.everything()), {'.agents/agentic.json', GONE, role})

    def test_r6_undoing_after_accepting_and_keeping_returns_the_generated_files(self):
        for name in ('docs/quality-checks.md', 'docs/framework-map.md'):
            self.write(name)
        before = self.everything()
        name = self.apply()['id']
        update.accept(self.project, self.next, ['docs/quality-checks.md'])
        update.keep(self.project, ['docs/framework-map.md'])
        update.restore_update(self.project, identifier=name)
        self.assertEqual(self.differ(before, self.everything()), {inventory.INVENTORY})
        self.assertEqual({item['path']: item['action'] for item in self.plan()['actions']}['docs/framework-map.md'], 'keep')

    def test_r5_r6_a_project_without_the_record_of_generated_files(self):
        self.before_the_briefs()  # an older version, which renders over any file
        self.forget()
        self.assertEqual(self.plan()['render'], {'clis': ['claude-code', 'codex'], 'edited': {}})
        self.write(SETTINGS)
        (self.project / GONE).write_text((self.project / GONE).read_text() + MINE)
        self.write(NEW)  # of the project, where the release has a new one
        before = self.everything()
        self.assertEqual(sorted(self.plan()['render']['edited']), [GONE, SETTINGS])
        journal = self.apply()
        self.assertEqual(journal['rendered']['replaced'], [GONE, SETTINGS, NEW])
        self.assertTrue((self.project / RECORD).is_file())
        update.restore_update(self.project)
        self.assertEqual(self.differ(before, self.everything()), set())

    def test_r5_the_commands_give_the_same_from_a_terminal(self):
        def run(*args):
            result = subprocess.run([sys.executable, str(ROOT / '.agents/lib/update.py'), '--release', str(self.next)]
                                    + [str(arg) for arg in args], text=True, capture_output=True, env=dict(
                                        self.env, ROOT_DIR='/nowhere', HARNESS_VERIFY_DIR='/nowhere'))
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        before = self.everything()
        plan = run('plan', self.project, '--json', '--render')
        said = run('apply', self.project, '--plan=' + plan['plan_digest'], '--render')
        self.assertEqual(said['rendered']['changed'], AGENTS + [SETTINGS, NEW])
        self.assertTrue(said['version']['accepted'])
        self.assertIn('installed: ', said['version']['said'])
        self.assertEqual(run('restore', self.project, '--id=' + said['applied'])['restored'], said['applied'])
        self.assertEqual(self.differ(before, self.everything()), set())


class FailureTests(RenderTest):
    def test_r4_a_render_that_fails_leaves_the_project_as_it_was(self):
        self.break_the_render("raise OSError('no room')")
        self.write(SETTINGS)
        before = self.everything()
        with self.assertRaisesRegex(ValueError, r'(?s)the render of claude-code failed: .*no room.*nothing was applied'):
            self.apply()
        self.assertEqual(self.differ(before, self.everything()), set())
        self.assertEqual(self.plan()['render']['edited'].keys(), {SETTINGS})

    def test_r4_a_file_of_the_team_in_the_way_stops_a_new_project_and_names_it(self):
        self.write(NEW)
        before = self.everything()
        with self.assertRaisesRegex(ValueError, r'(?s)the render of claude-code failed: .*' + NEW):
            self.apply()
        self.assertEqual(self.differ(before, self.everything()), set())

    def test_r6_a_render_that_is_killed_is_undone_and_an_edit_made_since_is_named(self):
        self.break_the_render('os.kill(os.getppid(), signal.SIGKILL); os.kill(os.getpid(), signal.SIGKILL)')
        before = self.everything()
        # The whole of it is killed: the renderer, its shell and then the update.
        script = ('import os, signal, sys; sys.path.insert(0, sys.argv[1]); import update, update_render; real = '
                  'update_render._bootstrap\ndef killed(root, cli, *options, **others):\n    result = real(root, cli, *options, **others)\n    '
                  'options or os.kill(os.getpid(), signal.SIGKILL)\n    return result\nupdate_render._bootstrap = killed\nupdate.main(sys.argv[2:])')
        digest = self.plan()['plan_digest']
        result = subprocess.run([sys.executable, '-c', script, str(ROOT / '.agents/lib'), '--release', str(self.next), 'apply',
                                 str(self.project), '--plan', digest, '--render'], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, -signal.SIGKILL, result.stderr)
        self.assertRaisesRegex(ValueError, 'interrupted update', self.plan)
        self.assertIn(AGENTS[0], self.differ(before, self.everything()), 'the render had begun')
        self.write('.claude/commands/.render-0123456789abcdef.tmp')  # what a killed render leaves
        self.write('.claude/settings.local.json')  # not of the render: undoing does not mind it
        self.write(SETTINGS)
        with self.assertRaisesRegex(ValueError, 'would overwrite: {}. Rerun'.format(SETTINGS)):
            update.restore_update(self.project)
        (self.project / SETTINGS).write_bytes(before[SETTINGS][1])
        update.restore_update(self.project)
        self.assertEqual(self.differ(before, self.everything()), {'.claude/settings.local.json'})


if __name__ == '__main__':
    main()
