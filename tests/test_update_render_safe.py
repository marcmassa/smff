"""A render inside an update writes only what can be undone, and what a person wrote is copied before
(.agents/lib/update_render.py)."""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from unittest import main, mock

from install_support import ROOT
from test_update_render import AGENTS, MINE, SETTINGS, RenderTest

import update  # noqa: E402
import update_render  # noqa: E402

ROLE = '.agents/subagents/implementer/SUBAGENT.md'
ADAPTERS = '.agents/adapters/_common/render_adapters.py'
HOOKS = '.agents/hooks.json'
TEAM = '.claude/skills/team/SKILL.md'


class SafeRenderTest(RenderTest):
    def refused(self, reason, *outside):
        """The plan says it, and nothing changes here or there."""
        before, there = self.everything(), [os.path.lexists(str(path)) for path in outside]
        self.assertRaisesRegex(ValueError, reason, self.plan)
        self.assertEqual(self.everything(), before)
        self.assertEqual([os.path.lexists(str(path)) for path in outside], there)

    def role(self, **fields):
        path = self.project / '.agents/agentic.json'
        roles = json.loads(path.read_text(encoding='utf-8'))['subagents']
        next(role for role in roles if role['name'] == 'implementer').update(fields)
        self.manifest(subagents=roles)

    def rendering(self, act):
        """A patch: `act(cli)` happens just before each render, and not before a check."""
        real = update_render._bootstrap

        def bootstrap(root, cli, *options, **others):
            if not options:
                act(cli)
            return real(root, cli, *options, **others)
        return mock.patch.object(update_render, '_bootstrap', bootstrap)

    def with_a_file_of_its_own(self):
        """The project's renderer writes one more file, that the release knows nothing about."""
        path = self.project / ADAPTERS
        text, mark = path.read_text(encoding='utf-8'), '    # Saved workflows (run as'
        self.assertIn(mark, text)
        path.write_text(text.replace(mark, '    ok &= write_file(root / "{}", "generated\\n", check, None)\n{}'.format(
            TEAM, mark), 1), encoding='utf-8')
        self.before_the_briefs()  # a new project refuses to replace it


class OutsideTests(SafeRenderTest):
    def test_r4_a_role_that_a_render_would_create_through_a_link_is_refused(self):
        there, folder = self.root / 'roles', (self.project / ROLE).parent
        there.mkdir()
        (self.project / ROLE).unlink()
        (self.project / ROLE).symlink_to(there / 'SUBAGENT.md')
        self.refused('claude-code cannot be rendered: {} is a link'.format(ROLE), there / 'SUBAGENT.md')
        shutil.rmtree(str(folder))
        folder.symlink_to(there)
        self.refused('claude-code cannot be rendered: {} is a link'.format(ROLE), there / 'SUBAGENT.md')
        (there / 'SUBAGENT.md').write_text(MINE)
        self.apply()  # it is there: no render writes it
        self.assertEqual((there / 'SUBAGENT.md').read_text(), MINE)

    def test_r4_a_role_outside_the_project_is_refused(self):
        for name in ('../escaped.md', str(self.root / 'escaped.md'), 'docs/../../escaped.md'):
            self.role(role_file=name)
            self.refused('{} is outside the project'.format(name), self.project.parent / 'escaped.md', self.root / 'escaped.md')

    def examples(self, folder, there):
        """A manifest whose render creates one file more in a folder, which is also at another place."""
        self.before_the_briefs()
        shutil.copytree(str(self.project / folder), str(there))
        self.manifest(**{folder: [], '_template_{}_examples'.format(folder): [
            {'name': 'x', 'file': 'steering/created.md', 'script': 'hooks/created.sh', 'event': 'x', 'description': 'x'}]})

    def test_r4_a_generated_file_outside_the_project_is_refused(self):
        path = self.project / '.agents/agentic.json'
        commands = json.loads(path.read_text(encoding='utf-8'))['commands']
        self.manifest(commands=commands + [dict(commands[0], name='../../../escaped')])
        self.refused('escaped.md is outside the project', self.project.parent / 'escaped.md')

    def test_r4_the_steering_that_a_render_creates_goes_when_undoing_and_never_through_a_link(self):
        there = self.root / 'there'
        self.examples('steering', there)
        before = self.everything()
        self.apply()
        self.assertTrue((self.project / 'steering/created.md').is_file())
        update.restore_update(self.project)
        self.assertEqual(self.differ(before, self.everything()), set())
        shutil.rmtree(str(self.project / 'steering'))
        (self.project / 'steering').symlink_to(there)
        self.refused('steering/created.md is a link, or is below one', there / 'created.md')

    def test_r4_a_hook_is_never_created_through_a_link_and_one_that_nobody_can_tell_whose_it_is_stays(self):
        there = self.root / 'there'
        self.examples('hooks', there)
        before = self.everything()
        with self.rendering(lambda _cli: self.write('hooks/created.sh')):
            self.break_the_render("raise OSError('no room')")
            with self.assertRaisesRegex(ValueError, 'or may have edited, meanwhile: hooks/created.sh'):
                self.apply()
        self.assertEqual(self.differ(before, self.everything()), {'hooks/created.sh'})
        shutil.rmtree(str(self.project / 'hooks'))
        (self.project / 'hooks').symlink_to(there)
        self.refused('hooks/created.sh is a link, or is below one', there / 'created.sh')

    def test_r6_a_role_at_another_place_is_taken_away_when_undoing(self):
        self.role(role_file='docs/roles/implementer.md')
        before = self.everything()
        self.apply()
        self.assertTrue((self.project / 'docs/roles/implementer.md').is_file())
        name = update.restore_update(self.project)['restored']
        self.assertEqual(self.differ(before, self.everything()), set())
        # No record says whose text it has: a copy of it stays.
        copies = self.project / '.harness/backups' / (name + '.restored-1') / 'edited'
        self.assertTrue((copies / 'docs/roles/implementer.md').is_file())

    def test_r6_a_role_that_the_render_prunes_is_returned(self):
        path = self.project / '.agents/agentic.json'
        document = json.loads(path.read_text(encoding='utf-8'))
        self.manifest(**{key: [role for role in document.get(key, []) if role['name'] != 'implementer']
                         for key in ('subagents', '_template_subagents_examples')})
        before = self.everything()
        self.apply()
        self.assertFalse((self.project / ROLE).exists())
        update.restore_update(self.project)
        self.assertEqual(self.differ(before, self.everything()), set())

    def test_r6_a_role_that_a_person_wrote_meanwhile_stays(self):
        (self.project / ROLE).unlink()
        before = self.everything()
        with self.rendering(lambda _cli: self.write(ROLE)):
            self.apply()
        update.restore_update(self.project)
        self.assertEqual((self.differ(before, self.everything()), (self.project / ROLE).read_text()), ({ROLE}, MINE))

    def test_r4_a_file_with_another_name_is_refused(self):
        there = self.root / 'there.json'
        os.link(str(self.project / SETTINGS), str(there))
        text = there.read_bytes()
        self.refused('claude-code cannot be rendered: {} has another name'.format(SETTINGS))
        self.apply(render=False)
        self.assertEqual(there.read_bytes(), text)


class EditedTests(SafeRenderTest):
    def test_r6_a_generated_file_with_a_parenthesis_in_its_name_is_copied_and_returned(self):
        copies = ['.claude/commands/spec (mine).md', '.claude/commands/spec (1) (2).md']
        text = (self.project / '.claude/commands/spec.md').read_text(encoding='utf-8') + MINE
        for name in copies:
            (self.project / name).write_text(text, encoding='utf-8')
        before = self.everything()
        self.assertEqual(sorted(self.plan()['render']['edited']), sorted(copies))
        rendered = self.apply()['rendered']
        self.assertEqual([name for name in copies if (self.project / name).exists()], [], 'the render removes them')
        self.assertEqual(sorted(set(copies) & set(rendered['replaced'])), sorted(copies))
        update.restore_update(self.project)
        self.assertEqual(self.differ(before, self.everything()), set())

    def test_r4_what_the_plan_calls_edited_is_copied_also_when_the_check_does_not_name_it(self):
        name = '.claude/commands/spec (mine).md'
        text = (self.project / '.claude/commands/spec.md').read_text(encoding='utf-8') + MINE
        (self.project / name).write_text(text, encoding='utf-8')
        real = update_render._to_change

        def silent(root, cli):
            found, said, whole = real(root, cli)
            return found - {name}, said, whole
        with mock.patch.object(update_render, '_to_change', silent):
            self.apply()
        update.restore_update(self.project)
        self.assertEqual((self.project / name).read_text(encoding='utf-8'), text)

    def test_r4_a_project_in_a_folder_with_a_parenthesis_can_be_rendered(self):
        self.drop_command('check')
        there = self.project.parent / 'app (1)' / 'project'
        there.parent.mkdir()
        self.project.rename(there)
        self.project = there
        self.assertEqual(self.plan()['render']['edited'], {})
        self.apply()
        self.assertFalse((there / '.claude/commands/check.md').exists())

    def test_r4_a_missing_hook_example_is_created_whole(self):
        manifest = json.loads((self.project / '.agents/agentic.json').read_text(encoding='utf-8'))
        name = manifest['_template_hooks_examples'][0]['script']
        self.manifest(hooks=[])
        (self.project / name).unlink(missing_ok=True)
        self.apply()
        said = subprocess.run(['bash', str(self.project / name)], env=dict(os.environ, FEATURE_ID='F-1'),
                              stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
        self.assertIn('feature=F-1 ?', said)

    def test_r4_a_file_edited_while_another_cli_renders_stops_it_and_stays(self):
        self.manifest(target_clis=['claude-code', 'codex', 'antigravity'])
        self.say('antigravity')
        before, typed = self.everything(), '{"on-edit": "typed by a person"}\n'
        with self.rendering(lambda cli: cli == 'codex' and self.write(HOOKS, typed)), \
                self.assertRaisesRegex(ValueError, HOOKS + ' changed after planning; nothing was applied'):
            self.apply()
        self.assertEqual((self.differ(before, self.everything()), (self.project / HOOKS).read_text()), ({HOOKS}, typed))

    def test_r6_a_file_that_only_the_projects_renderer_writes_is_copied_and_returned(self):
        self.with_a_file_of_its_own()
        self.write(TEAM, 'precious\n')
        before = self.everything()
        self.assertEqual(list(self.plan()['render']['edited']), [TEAM])
        journal = self.apply()
        self.assertEqual(((self.project / TEAM).read_text(), journal['rendered']['replaced']), ('generated\n', [TEAM]))
        update.restore_update(self.project)
        self.assertEqual(self.differ(before, self.everything()), set())

    def test_r6_a_file_of_that_renderer_that_was_not_there_goes(self):
        self.with_a_file_of_its_own()
        before = self.everything()
        self.apply()
        self.assertTrue((self.project / TEAM).is_file())
        update.restore_update(self.project)
        self.assertEqual(self.differ(before, self.everything()), set())

    def test_r4_a_renderer_that_cannot_say_what_it_writes_is_not_run(self):
        self.with_a_file_of_its_own()
        path, before = self.project / ADAPTERS, None
        written = 'write_file(root / "{}"'.format(TEAM)
        path.write_text(path.read_text().replace(written, 'check and 1 / 0 or ' + written))
        self.write(TEAM, 'precious\n')
        before = self.everything()
        with self.assertRaisesRegex(ValueError, r'(?s)claude-code cannot say what .* change.*ZeroDivisionError.*as it was'):
            self.apply()
        self.assertEqual(self.differ(before, self.everything()), set())

    def test_r4_only_what_a_render_may_change_is_copied(self):
        for name in ('creds.json', 'agents/notes.md', 'settings.local.json'):
            self.write('.claude/' + name, '{"TOKEN": "s3cret"}\n')
        journal = self.apply()
        copies = self.project / '.harness/backups' / journal['id'] / 'generated'
        self.assertEqual([path.name for path in copies.rglob('*') if path.is_file() and b's3cret' in path.read_bytes()], [])
        self.assertTrue((copies / SETTINGS).is_file())


class StoppedTests(SafeRenderTest):
    def in_place_of_version(self, does):
        path = self.project / '.agents/bootstrap.sh'
        path.write_text('#!/bin/bash\nif [ "$1" = version ]; then {}; fi\n{}'.format(does, path.read_text(encoding='utf-8')), encoding='utf-8')

    def test_r5_a_process_that_leaves_and_keeps_the_output_holds_nothing(self):
        self.in_place_of_version(sys.executable + ' -c "import subprocess; subprocess.Popen([\'sleep\', \'20\'], start_new_session=True)"; '
                                 'echo said; exit 0')
        began = time.monotonic()
        self.assertEqual(update_render._bootstrap(self.project, 'version').stdout, 'said\n')
        self.assertLess(time.monotonic() - began, 10)

    def test_r4_an_interrupt_while_a_process_begins_does_not_leave_it_running(self):
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.default_int_handler))
        self.in_place_of_version('sleep 1; touch late; exit 0')
        real = subprocess.Popen

        def begin(*args, **options):
            process = real(*args, **options)
            os.kill(os.getpid(), signal.SIGINT)
            return process
        with mock.patch.object(update_render.subprocess, 'Popen', begin), self.assertRaises(KeyboardInterrupt):
            update_render._bootstrap(self.project, 'version')
        time.sleep(1.5)
        self.assertFalse((self.project / 'late').exists())

    def test_r4_what_a_program_of_the_project_prints_has_a_limit(self):
        self.in_place_of_version('yes | head -c 30000000; sleep 1; exit 0')
        with self.assertRaisesRegex(ValueError, 'version prints more than 8 MB'):
            update_render._bootstrap(self.project, 'version')

    def test_r4_an_interrupt_ends_the_render_before_undoing(self):
        self.break_the_render('open(".claude/.render-0123456789abcdef.tmp", "w").close(); open("started", "w").close(); '
                              '__import__("time").sleep(3); open("late", "w").close()')
        before, digest = self.everything(), self.plan()['plan_digest']
        # Its own group, as in a terminal; the interrupt goes to the update alone. A suite in the background ignores SIGINT.
        process = subprocess.Popen([sys.executable, str(ROOT / '.agents/lib/update.py'), '--release', str(self.next), 'apply',
                                    str(self.project), '--plan', digest, '--render'], env=self.env, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, universal_newlines=True, start_new_session=True,
                                   preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
        deadline = time.monotonic() + 60
        while not (self.project / 'started').exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        (self.project / 'started').unlink()
        self.assertIn(AGENTS[0], self.differ(before, self.everything()), 'the render had begun')
        os.kill(process.pid, signal.SIGINT)
        _said, errors = process.communicate(timeout=60)
        self.assertIn('nothing was applied: the project is as it was', errors)
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(self.differ(before, self.everything()), set())
        time.sleep(3.5)
        self.assertEqual(self.differ(before, self.everything()), set(), 'nothing of the render is left running')


del SafeRenderTest, RenderTest
if __name__ == '__main__':
    main()
