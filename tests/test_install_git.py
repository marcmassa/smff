"""What Git brings to a project, and the record of this machine, which Git does not carry (R9, R11)."""
import json
import subprocess
from unittest import main

from install_support import complete
from test_install_complete import BOOTSTRAP
from test_install_existing import state
from test_install_settings import HEADER, RECORD, SettingsTest
from test_modules_install import ROOT

import pending  # noqa: E402

RULE = '.cursor/rules/harness-sdd.mdc'


class GitTest(SettingsTest):
    def git(self, *args):
        subprocess.run(['git', '-C', str(self.project), '-c', 'user.name=t', '-c', 'user.email=t@t', *args], check=True,
                       capture_output=True, env=self.env)

    def commit(self):
        self.git('add', '-A')
        if (self.project / '.cursor').exists():  # a team that versions them, against the .gitignore
            self.git('add', '-f', '.cursor')
        self.git('commit', '-qm', 'x')

    def with_cursor_on_main(self, new=True):
        """`main` renders Cursor, whose files are versioned; another branch does not, and `clean` ran on it."""
        self.shape('cursor', 'claude-code')
        if not new:
            self.before_the_briefs()
        if not (self.project / '.git').exists():
            self.git('init', '-q')
        self.git('checkout', '-qB', 'main')
        self.commit()
        self.git('checkout', '-qb', 'only-claude')
        self.manifest(target_clis=['claude-code'])
        self.say('clean')
        self.assertFalse((self.project / RULE).exists())
        self.assertEqual(self.record()['cursor'], {})
        self.commit()
        self.git('checkout', '-q', 'main')

    def new_command(self, name):
        self.write('.agents/commands/{}.md'.format(name), 'Do it.\n')
        listed = json.loads((self.project / '.agents/agentic.json').read_text(encoding='utf-8'))['commands']
        self.manifest(commands=listed + [{'name': name, 'description': 'x', 'body_file': '.agents/commands/{}.md'.format(name)}])


class FromGitTests(GitTest):
    def test_r9_a_generated_file_that_another_machine_rendered_is_no_file_of_the_team(self):
        self.shape('cursor')
        record = (self.project / RECORD).read_bytes()
        self.new_command('ship')
        self.say('cursor')
        (self.project / RECORD).write_bytes(record)  # as after a pull: the file is here and this machine did not write it
        path = self.project / '.cursor/commands/harness-ship.md'
        self.assertNotIn('moved:', self.say('cursor'), 'it is what the render writes')
        (self.project / RECORD).write_bytes(record)
        before = path.read_bytes()
        self.write('.agents/commands/ship.md', 'Do it well.\n')
        self.assertIn('moved: .cursor/commands/harness-ship.md to .harness/cleaned/', self.say('--all', '--yes'))
        self.assertEqual((self.project / '.harness/cleaned/.cursor/commands/harness-ship.md').read_bytes(), before)
        self.assertIn('Do it well.', path.read_text(encoding='utf-8'))
        self.assertNotIn('moved:', self.say('--all', '--yes'), 'once')

    def test_r9_r11_after_clean_on_a_branch_the_drift_of_another_is_still_found(self):
        for new in (True, False):
            with self.subTest(new=new):
                if not new:
                    self.tearDown()
                    self.setUp()
                self.with_cursor_on_main(new)
                self.assertEqual(self.run_in('./.agents/bootstrap.sh', '--check')[0], 0)
                with (self.project / '.agents/commands/status.md').open('a', encoding='utf-8') as file:
                    file.write('More.\n')
                self.say('claude-code')
                self.assertEqual(self.checked()[0], 1)
                self.say('--all', '--yes')
                self.assertEqual(self.checked(), (0, None))
                self.manifest(target_clis=['claude-code'])
                (self.project / RECORD).write_text(json.dumps(dict(
                    json.loads((self.project / RECORD).read_text(encoding='utf-8')), clis={'cursor': {}})), encoding='utf-8')
                said = self.say('clean')  # the files came back with Git, and this machine has no record of them
                self.assertIn('removed: ' + RULE, said)
                self.assertNotIn('kept: .cursor', said)
                self.assertFalse((self.project / RULE).exists())
                self.assertEqual(self.checked(), (0, None))

    def test_r9_what_clean_leaves_to_the_team_is_theirs_with_our_header_too(self):
        self.shape('cursor')
        self.say('claude-code')
        name = '.claude/settings.json'
        text = (self.project / name).read_text(encoding='utf-8').replace('"deny": []', '"deny": ["ours"]')
        self.write(name, text)
        said = self.say('clean')
        self.assertIn('kept: {} (changed since it was generated)'.format(name), said)
        self.assertEqual(self.checked(), (0, None), 'no drift in a place that is of the team')
        self.assertNotIn("belongs to 'claude-code'", self.run_in('./check.sh')[1])
        self.refused((name,), 'claude-code')
        self.write(name, text.replace('ours', 'ours again'))
        self.refused((name,), 'claude-code')
        self.assertIn('kept: ' + name, self.say('clean'))
        (self.project / name).unlink()
        self.say('claude-code')
        self.assertIn('removed: .claude\n', self.say('clean'), 'once they take it away the place is ours again')

    def test_r11_in_an_installed_project_a_render_writes_over_its_files_and_init_says_nothing_new(self):
        self.shape('claude-code')
        self.before_the_briefs()
        self.write('.claude/commands/spec.md', HEADER.format('spec') + 'edited\n')
        self.forget()
        self.assertNotIn('moved:', self.say('claude-code'))
        self.assertFalse((self.project / '.harness/cleaned').exists())

    def test_r11_init_apply_says_no_new_line_in_an_installed_project(self):
        self.write('CLAUDE.md')
        complete(self.project)
        self.before_the_briefs()
        self.assertNotIn('WARN', self.say('init', '--apply', '--clis', 'claude-code'))

    def test_r11_a_place_that_clean_left_to_the_team_has_no_drift_in_an_installed_project(self):
        self.shape('cursor')
        self.before_the_briefs()
        self.say('claude-code')
        self.say('clean')
        self.write('.claude/commands/ours.md')
        self.say('--check')
        self.forget()
        self.say('--check', code=1)  # without a record it is as it always was


class AroundTests(GitTest):
    def test_r1_the_way_back_of_the_page_leaves_the_branch_of_the_team_as_it_was(self):
        section = (ROOT / '.agents/INSTALL.md').read_text(encoding='utf-8').split('\n## The person says no\n')[1].split('\n## ')[0]
        remove, back = section.split('```\n')[1::2]
        clean, plan, apply = remove.replace('<smff>', str(ROOT)).replace('<project>', '.').splitlines()
        self.project = team = self.root / 'team'
        for name, text in {'AGENTS.md': 'Ours.\n', '.gitignore': '/.claude/\n/.agents/local/\n', 'src/app.py': 'x = 1\n',
                           '.claude/settings.json': '{}\n', '.agents/skills/deploy/SKILL.md': 'Ours.\n', '.agents/local/notes.md': 'Ours.\n'}.items():
            self.write(name, text)

        def everything():
            return {name: entry for name, entry in state(team).items() if entry[1] is not None and
                    name.split('/')[0] not in ('.git', '.harness')}
        self.git('init', '-q')
        for key, value in (('user.name', 't'), ('user.email', 't'), ('maintenance.auto', 'false'), ('gc.auto', '0')):
            self.git('config', key, value)  # nothing of Git works behind while the test lists the files
        self.git('checkout', '-qB', 'main')
        self.commit()
        before = everything()
        self.git('checkout', '-qb', 'smff-install')
        (team / 'docs/previous/.claude').mkdir(parents=True)
        self.git('mv', 'AGENTS.md', 'docs/previous/AGENTS.md')
        (team / '.claude/settings.json').rename(team / 'docs/previous/.claude/settings.json')  # Git ignores it: `mv`
        said = self.command(str(ROOT / BOOTSTRAP), 'export', str(team), '--modules', 'none', ok=False)
        self.assertEqual(said.returncode, 0, said.stderr)
        self.shape('claude-code')

        def run(line, code=0):
            said = subprocess.run(['bash', '-c', line], cwd=str(team), capture_output=True, text=True)
            self.assertEqual(said.returncode, code, said.stdout + said.stderr)
            return said.stdout
        run(clean)
        digest = run(plan).split('plan digest: ')[1].strip()
        run(apply.replace('<code>', digest))
        (team / '.claude').mkdir(exist_ok=True)
        (team / 'docs/previous/.claude/settings.json').rename(team / '.claude/settings.json')
        hook = self.write('.git/hooks/pre-commit', '#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)
        first, last = back.splitlines()
        run(first, code=1)
        self.assertEqual(run('git branch --show-current').strip(), 'smff-install', 'a commit that fails stops it')
        hook.unlink()
        run(first)
        self.assertIn('.harness/', run(last))
        self.assertEqual(everything(), before)

    def test_r9_add_agent_changes_nothing_when_a_render_would_refuse_and_works_after(self):
        self.shape('claude-code')
        path = self.project / '.agents/agentic.json'
        document = json.loads(path.read_text(encoding='utf-8'))
        example = dict(next(role for role in document['subagents'] if role['name'] != 'architect-qa'), name='writer',
                       role_file='.agents/subagents/writer/SUBAGENT.md', soul='.agents/subagents/writer/SOUL.md',
                       applies_when={'file_exists': ['check.sh']})
        first = dict(example, name='first', role_file='.agents/subagents/first/SUBAGENT.md', soul='.agents/subagents/first/SOUL.md')
        self.manifest(_template_subagents_examples=[first, example])
        self.write('.claude/agents/writer.md')
        before = path.read_bytes()
        for which in ('writer', '--all-matched'):
            said = self.say('add-agent', which, '--yes', code=1)
            self.assertIn('.claude/agents/writer.md', said)
            self.assertEqual(path.read_bytes(), before)
        self.assertEqual((path.read_bytes(), (self.project / '.agents/subagents/writer').exists()), (before, False))
        (self.project / '.claude/agents/writer.md').unlink()
        self.say('add-agent', '--all-matched', '--yes')
        names = [role['name'] for role in json.loads(path.read_text(encoding='utf-8'))['subagents']]
        self.assertEqual(names[-2:], ['first', 'writer'])
        self.assertTrue((self.project / '.claude/agents/first.md').is_file())

    def test_r9_init_apply_says_what_was_moved_or_left_and_what_it_warns_of(self):
        self.write('.gemini/commands/spec.toml', HEADER.format('spec') + 'ours\n')
        self.write('CLAUDE.md')
        self.assertIn('moved: .gemini/commands/spec.toml to .harness/cleaned/', self.shaped('claude-code'))

    def shaped(self, cli):
        complete(self.project)
        said = self.say('init', '--apply', '--clis', cli)
        self.assertIn('WARN: CLAUDE.md exists without', said)
        self.assertNotIn('not generated', said)
        return said

    def test_r11_a_strange_or_unregistered_file_in_steering_fails_no_check(self):
        self.shape('claude-code')
        (self.project / 'steering').mkdir(exist_ok=True)
        (self.project / 'steering/gone.md').symlink_to('nowhere')
        (self.project / 'steering/folder.md').mkdir()
        self.write('steering/global-conventions.md', 'Four spaces.\n')
        said = "file 'steering/global-conventions.md' in steering/ not declared"
        code, out, _errors = self.run_in('./check.sh')
        self.assertEqual((code, said in out), (0, True), out)
        self.assertIn("file 'steering/gone.md' in steering/ not declared", out)
        self.before_the_briefs()
        code, out, _errors = self.run_in('./check.sh')
        self.assertEqual((code, said in out), (0, False), 'an installed project gets no new warning')

    def test_r6_a_long_line_of_spaces_takes_no_time(self):
        self.assertIsNone(pending.MARKER.match('<!-- smff:write' + ' ' * 200000))
        self.assertEqual(pending.MARKER.match('  <!-- smff:write  Say it  -->  ').group(1).strip(), 'Say it')
        self.assertIsNone(pending.MARKER.match('<!-- smff:writer x -->'))


if __name__ == '__main__':
    main()
