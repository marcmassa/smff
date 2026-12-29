"""What an export gives to Git: its hook lets the first commit in, and its .gitignore hides what each CLI generates and no more."""
import json
import subprocess
from unittest import main

from install_support import complete
from test_modules import ExportTest


class ExportGitTest(ExportTest):
    def git(self, *args, cwd):
        return self.command('git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false', *args, cwd=cwd).stdout


class HookTests(ExportGitTest):
    def test_the_first_commit_of_a_project_passes_its_own_hook(self):
        project = self.copy('project')
        self.assertGreater((project / '.harness/installed.json').stat().st_size, 20000)
        self.git('init', '-q', cwd=project)
        self.git('config', 'core.hooksPath', '.githooks', cwd=project)
        self.git('add', '-A', cwd=project)
        self.git('commit', '-qm', 'SMFF', cwd=project)
        self.assertIn('.harness/installed.json', self.git('ls-files', cwd=project).splitlines())

    def test_only_the_record_as_smff_writes_it_is_let_in(self):
        project = self.copy('project')
        self.git('init', '-q', cwd=project)
        record = project / '.harness/installed.json'
        whole = json.loads(record.read_text())
        name = sorted(whole['files'])[0]
        long = 'x' * 20001

        def blocked(text, place='.harness/installed.json'):
            path = project / place
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            self.git('add', '-f', place, cwd=project)
            said = subprocess.run([str(project / '.githooks/pre-commit')], cwd=str(project), env=self.env, text=True,
                                  capture_output=True)
            self.git('rm', '-qf', '--cached', place, cwd=project)
            return said.returncode

        text = json.dumps(whole, indent=2, sort_keys=True) + '\n'
        self.assertEqual(blocked(text), 0)
        self.assertEqual(blocked(text, 'part/.harness/installed.json'), 0, 'a project in a folder of its repository')
        self.assertEqual(blocked(text, 'installed.json'), 1, 'only in its place')
        for wrong in (long, json.dumps([long]), json.dumps(dict(whole, notes=long)), json.dumps(dict(whole, files=long)),
                      json.dumps(dict(whole, files={name: dict(whole['files'][name], note=long)})),
                      json.dumps(dict(whole, files={name: dict(whole['files'][name], sha256=long)})),
                      json.dumps(dict(whole, files={long: whole['files'][name]})), '[' * 30000,
                      text + ' ' * 20001, text.replace('{', '{"files": "' + long + '",', 1)):
            self.assertEqual(blocked(wrong), 1, wrong[:60])


class IgnoredTests(ExportGitTest):
    CLIS = ('opencode', 'gemini-cli', 'claude-code', 'cursor', 'codex', 'antigravity')
    THEIRS = ('.cursor/rules/ours.mdc', '.cursor/commands/ours.md', '.cursor/hooks.json', '.codex/config.toml')

    def test_what_a_render_writes_is_ignored_for_every_cli_and_a_file_of_the_team_is_not(self):
        project = self.copy('project')
        self.git('init', '-q', cwd=project)
        complete(project)
        self.command('./.agents/bootstrap.sh', 'init', '--apply', '--clis', ','.join(self.CLIS), cwd=project)
        written = json.loads((project / '.harness/generated.json').read_text())['clis']
        self.assertEqual(set(written), set(self.CLIS))
        for name in self.THEIRS:
            (project / name).parent.mkdir(exist_ok=True)
            (project / name).write_text('ours')
        seen = set(self.git('ls-files', '-co', '--exclude-standard', cwd=project).splitlines())
        for cli in self.CLIS:
            self.assertTrue(written[cli], cli)
            self.assertEqual(sorted(set(written[cli]) & seen), [], cli)
        self.assertEqual(set(self.THEIRS) - seen, set())


if __name__ == '__main__':
    main()
