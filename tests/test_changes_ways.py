"""Each command that `changes` prints for the next step, run where its words could be taken for something else (R5, R10, R11)."""
import json
from pathlib import Path
from unittest import main

from changes_steps import PROOF, StepsTest

import integrate
import proof_code
import workflow_support


class WaysTest(StepsTest):
    def conflict(self, name='feat/total'):
        """The commit of a branch that the main line changed too."""
        commit = self.branch(name, {'a.txt': 'mine\n'})
        self.write('a.txt', 'theirs\n')
        self.save()
        return commit

    def test_r11_a_conflict_of_a_branch_that_only_the_server_has(self):
        """With a setting of Git that looks for no branch there, and with another branch of here that has its name."""
        commit = self.conflict()
        self.git('update-ref', 'refs/remotes/origin/feat/total', commit)
        self.git('branch', '-q', '-D', 'feat/total')
        self.git('config', 'checkout.guess', 'false')
        self.do(self.changes('total'), ' merge ', ok=False)
        self.assertEqual((self.git('branch', '--show-current').strip(), self.commit()), ('feat/total', commit))
        self.assertEqual(self.status(self.shop), ['UU a.txt'])
        self.git('merge', '--abort')
        self.git('switch', '-q', 'main')
        self.git('branch', '-q', '-f', 'feat/total', self.first)
        said = self.changes('origin/feat/total')
        self.assertIn(f' -c feat/<name> {commit} && ', said)

    def test_r11_a_conflict_of_a_branch_that_looks_like_an_option(self):
        commit = self.conflict()
        self.git('update-ref', 'refs/heads/-f', commit)
        self.do(self.changes('--change=-f'), ' merge ', ok=False)
        self.assertEqual(self.git('symbolic-ref', 'HEAD').strip(), 'refs/heads/-f')

    def test_r11_a_branch_with_the_name_of_the_commit(self):
        commit = self.branch('feat/total', {'a.txt': 'mine\n'})
        other = self.branch('other', {'a.txt': 'nobody saw it\n'})
        self.git('update-ref', 'refs/heads/' + commit, other)
        self.do(self.changes('feat/total'), '--decision=approved')
        self.assertEqual(json.loads((self.shop / PROOF).read_text())['review']['code'], proof_code.code(self.shop, commit))

    def test_r11_the_folder_of_the_main_line_with_other_capitals(self):
        """`integrate` has to find it, or its files stay as they were."""
        if not (self.shop / 'A.TXT').exists():
            self.skipTest('here Main is another branch')
        commit = self.branch('feat/total', {'a.txt': 'mine\n'})
        self.git('switch', '-q', 'Main')
        said = self.changes('total')
        self.assertIn(f'integrate {commit} --into=Main ', said)
        self.do(said, ' integrate ')
        self.assertEqual(((self.shop / 'a.txt').read_text(), self.status(self.shop)), ('mine\n', []))

    def test_r11_the_name_of_the_main_line_is_quoted(self):
        name = "m;touch$(id)'s"
        self.git('switch', '-q', '-c', name)
        self.settings(proofs={'main_line': name})
        self.save()
        self.git('branch', '-q', '-D', 'main')
        self.git('switch', '-q', '-c', 'feat/total')
        self.write('a.txt', 'mine\n')
        commit = self.save()
        self.git('switch', '-q', name)
        self.do(self.changes('total'), ' integrate ')
        self.assertEqual(self.commit('HEAD^2'), commit)

    def test_r11_the_folder_of_the_main_line_with_a_line_break(self):
        place = self.root / 'line\nbreak'
        self.git('switch', '-q', '--detach')
        self.git('worktree', 'add', '-q', str(place), 'main')
        self.assertEqual(integrate.checked_out(self.shop, 'main'), place)
        self.assertIsNone(integrate.checked_out(self.shop, 'none'))

    def test_r11_a_project_whose_folder_ends_with_a_line_break(self):
        place = Path(f'{self.shop}\n')
        self.shop.rename(place)
        done = self.command('bash', place / '.agents/bootstrap.sh', 'workflow-check', cwd=self.root, ok=False)
        self.assertNotIn('No such file', done.stdout + done.stderr)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_r8_the_message_is_no_file_of_the_folder(self):
        self.write('a.txt', 'mine\n')
        self.git('switch', '-q', '-c', 'feat/total')
        said = self.changes('total', '--diff')
        self.assertNotIn('message.txt', said)
        [line] = [line for line in said.splitlines() if '--save=' in line]
        command = line.replace('./.agents/bootstrap.sh changes', f'"{self.probe.parents[1]}/smff" changes --root .').replace('<message>', 'Sums')
        self.command('sh', '-c', command, cwd=self.shop)
        self.assertEqual((self.files(folder=self.shop), self.git('log', '-1', '--format=%s').strip()), (['a.txt'], 'Sums'))

    def test_r9_a_secret_that_was_asked_for_stays_in_the_commands(self):
        self.git('switch', '-q', '-c', 'feat/total')
        self.write('credentials.json', '{}\n')
        said = self.changes('total', '--with=credentials.json')
        self.assertEqual(said.count('./.agents/bootstrap.sh changes feat/total --with=credentials.json --diff'), 2)
        self.assertIn('changes feat/total --with=credentials.json --save=', self.changes('total', '--with=credentials.json', '--diff'))

    def test_r11_a_feature_whose_start_is_not_noted(self):
        """Neither one without its mark, nor one whose record is lost."""
        for name, text in (('requirements', workflow_support.REQUIREMENTS), ('design', '# Design\n'), ('tasks', workflow_support.TASKS)):
            self.write(f'specs/total/{name}.md', text)
        for more in ({'feature_list.json': (self.shop / 'feature_list.json').read_text().replace(', "proofs": 1', '')}, {}):
            for name, text in more.items():
                self.write(name, text)
            (self.shop / PROOF).unlink(missing_ok=True)
            self.save()
            self.git('branch', '-q', '-f', 'feat/total', 'main')
            self.git('switch', '-q', 'feat/total')
            self.write('a.txt', 'mine\n')
            self.save()
            self.git('switch', '-q', 'main')
            said = self.changes('total')
            self.assertIn('Its start is not noted', said)
            self.assertNotIn('workflow-review', said)
            self.settings(proofs={'approval': False})
            self.do(said, ' workflow-transition ')
            self.do(self.changes('total'), '--decision=approved')
            self.git('checkout', '-q', '-f', 'main')

    def test_r11_what_was_left_out_is_said_before_the_review(self):
        self.work = self.tree('work', 'feat/total')
        self.write('a.txt', 'mine\n', self.work)
        self.save(cwd=self.work)
        warning = 'What was left out has to be saved, or ignored by Git, before its review is recorded.'
        self.assertNotIn(warning, self.changes('total'))
        self.write('secret.key', 'KEY\n', self.work)
        said = self.changes('total')
        self.assertIn(warning, said)
        self.assertIn('is not committed', self.do(said, '--decision=approved', ok=False))


if __name__ == '__main__':
    main()
