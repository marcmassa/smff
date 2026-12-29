"""What comes next of a change, with the commands that `changes` prints run as they are, up to the main line (R5, R10, R11, R13)."""
import json
from unittest import main

from changes_steps import PROOF, StepsTest
from test_changes_support import FEATURES, ROOT
import workflow_support


class NextTest(StepsTest):
    def test_r11_from_files_that_nobody_saved_to_the_main_line(self):
        """With a worktree, asked in the folder of the main line and in that of the work: the same commands, in the same folders."""
        self.work = self.tree('it is work', 'feat/total')
        self.write('a.txt', 'mine\n', self.work)
        self.write('picture.bin', b'\0\1', self.work)
        self.write('.env', 'KEY=1\n', self.work)
        self.write('build/x', 'x\n', self.work)
        for root in (self.shop, self.work):
            said = self.changes('total', root=root)
            self.assertIn('NEXT, to save it: ./.agents/bootstrap.sh changes feat/total --diff', said)
            self.assertNotIn('integrate ', said)
            self.assertNotIn('workflow-review', said)
        self.saves(root=self.work)
        commit = self.commit(cwd=self.work)
        said = self.changes('total', root=self.work)
        steps = said[said.index('NEXT: '):]
        self.assertEqual(steps, self.changes('total')[-len(steps):])
        self.assertTrue(self.changes('total', '--diff').endswith(steps))
        self.assertNotIn('NEXT', self.changes('total', '--diff', '--file=a.txt'))
        self.assertIn('nobody has approved this version of the feature F-1. It can enter all the same.', steps)
        self.assertIn('NOT TEXT, and it enters with the others: picture.bin (2 bytes).', steps)
        self.assertIn(f"  {self.shop}/.agents/bootstrap.sh workflow-review --feature-id=F-1 ", steps)
        self.do(said, '--decision=approved')
        review = json.loads((self.shop / PROOF).read_text())['review']
        self.assertEqual((review['decision'], review['reviewer'], review['revision'], review['branch']), ('approved', 'Eva', commit, 'feat/total'))
        said = self.changes('total')
        self.assertIn('NEXT: the review of the feature F-1 lets this version in.', said)
        self.assertNotIn('workflow-review', said)
        self.assertNotIn('IN THE WAY', said)
        self.saves(name='main')
        self.lets_in(self.changes('total'), commit)
        for root in (self.shop, self.work):
            said = self.changes('total', root=root)
            self.assertIn(f'It is in main, since the commit {self.commit("main")[:12]}.', said)
            self.assertIn('they go with it: .env, build/.', said)
            self.assertNotIn(' integrate ', said)
        self.assertEqual((self.work / '.env').read_text(), 'KEY=1\n')
        self.write('later.txt', 'x\n')
        since = self.commit('main')[:12]
        self.save()
        self.assertIn(f'since the commit {since}.', self.changes('total'))
        [last] = [line for line in said.splitlines() if 'worktree remove' in line]
        self.assertTrue(last.startswith('When nobody needs its folder: '))
        self.command('sh', '-c', last.partition(': ')[2], cwd=self.root)
        self.assertFalse(self.work.exists())
        said = self.changes('total')
        self.assertIn('It is in main, since', said)
        self.assertNotIn('worktree remove', said)

    def test_r11_with_one_folder(self):
        """The records go in the branch, with the code."""
        self.git('switch', '-q', '-c', 'feat/total')
        self.write('a.txt', 'mine\n')
        self.work = self.shop
        self.saves()
        said = self.changes('total')
        self.do(said, '--decision=approved')
        self.assertIn('NEXT, to save it', self.changes('total'))
        self.saves()
        said = self.changes('total')
        self.assertIn('lets this version in', said)
        self.assertIn('This record came in the change itself', said)
        self.lets_in(said, self.commit())
        said = self.changes('total')
        self.assertNotIn('worktree remove', said)
        [line] = [line for line in said.splitlines() if line.startswith('To go on in the main line: ')]
        self.command('sh', '-c', line.partition(': ')[2], cwd=self.root)
        self.assertEqual(self.git('branch', '--show-current').strip(), 'main')

    def test_r11_without_a_review_and_with_one_that_is_of_no_use(self):
        commit = self.branch('feat/total', {'a.txt': 'mine\n'})
        self.review(commit, decision='changes_requested')
        self.save()
        self.assertIn('nobody has approved this version', self.changes('total'))
        self.review(self.first)
        self.save()
        said = self.changes('total')
        self.assertIn('nobody has approved this version', said)
        # What the change says of itself is not what the main line says.
        self.git('switch', '-q', 'feat/total')
        self.git('merge', '-q', 'main')
        self.review(commit)
        itself = self.save()
        self.git('switch', '-q', 'main')
        self.assertIn('lets this version in', self.changes('total'))
        self.review(itself, decision='changes_requested')
        said = self.changes('total')
        self.assertIn('This record came in the change itself', said)
        self.assertIn('nobody has approved this version', said)
        self.git('restore', PROOF)
        self.git('branch', '-q', '-f', 'feat/total', commit)
        said = self.changes('total')
        self.lets_in(said, commit)

    def test_r11_waived_and_only_records(self):
        commit = self.branch('feat/total', {'progress/note.md': 'mine\n'})
        said = self.changes('total')
        self.assertIn('Only the owner can do without a review:', said)
        self.assertIn(' --only-records --decision=waived', said)
        self.do(said, '--decision=waived')
        self.assertIn('lets this version in', self.changes('total'))
        self.assertIn('waived by "Eva"', self.changes('total'))
        self.lets_in(self.changes('total'), commit)

    def test_r11_what_is_not_saved_in_the_main_line_and_is_in_the_change(self):
        """The list of features, the record of the review and a file that Git ignores there, which a merge writes over."""
        self.write('build/x', 'of the person\n')
        self.git('switch', '-q', '-c', 'feat/total')
        self.write('a.txt', 'mine\n')
        self.write('new/file.txt', 'mine\n')
        self.write('feature_list.json', json.dumps(FEATURES, indent=1))
        self.write('build/x', 'of the change\n')
        self.write('.env/x', 'of the change\n')
        self.git('add', '-f', 'build/x', '.env/x')
        self.save()
        self.git('switch', '-q', 'main')
        self.assertNotIn('IN THE WAY', self.changes('total'))
        self.write('build/x', 'of the person\n')
        self.write('.env', 'of the person\n')
        self.write('new', 'a file in the place of the folder\n')
        self.write('b.txt', 'not in the change\n')
        self.write('feature_list.json', json.dumps(FEATURES) + '\n')
        said = self.changes('total')
        self.assertIn(f'IN THE WAY, not saved in {self.shop} and also in the merge: .env, build/x, feature_list.json, new.\n', said)
        self.assertLess(said.index('IN THE WAY'), said.index(' integrate '))
        self.assertIn('changes what is not saved in', self.do(said, ' integrate ', ok=False))

    def test_r11_the_branch_touched_the_record(self):
        """The review is recorded in the main line, and the branch changed the same file: it is named, and it enters once it is saved."""
        self.work = self.tree('work', 'feat/total')
        self.write('a.txt', 'mine\n', self.work)
        proof = json.loads((self.work / PROOF).read_text())
        self.write(PROOF, json.dumps(proof) + '\n', self.work)
        commit = self.save(cwd=self.work)
        self.do(self.changes('total'), '--decision=approved')
        said = self.changes('total')
        self.assertIn(f'IN THE WAY, not saved in {self.shop} and also in the merge: {PROOF}.', said)
        self.saves(name='main')
        said = self.changes('total')
        self.assertIn(f'NEXT: it cannot enter main with its conflict in {PROOF}.', said)
        self.assertNotIn(' integrate ', said)
        self.do(said, ' merge ', ok=False)
        self.git('checkout', '-q', '--theirs', PROOF, cwd=self.work)
        self.save(cwd=self.work)
        said = self.changes('total')
        self.assertIn('lets this version in', said)
        self.assertNotIn('IN THE WAY', said)
        self.assertNotEqual(self.commit(cwd=self.work), commit)
        self.lets_in(said, self.commit(cwd=self.work))

    def test_r11_a_conflict_of_a_branch_without_a_folder(self):
        self.branch('feat/total', {'a.txt': 'mine\n'})
        self.write('a.txt', 'theirs\n')
        self.save()
        self.git('tag', 'main', self.first)
        said = self.changes('total')
        self.assertIn('it cannot enter main with its conflict in a.txt', said)
        self.do(said, ' merge ', ok=False)
        self.assertEqual(self.status(self.shop), ['UU a.txt'])
        self.assertEqual(self.git('branch', '--show-current').strip(), 'feat/total')

    def test_r11_a_tag_with_the_name_of_the_branch(self):
        self.git('tag', 'feat/total', self.first)
        commit = self.branch('feat/total', {'a.txt': 'mine\n'})
        said = self.changes('total')
        self.do(said, '--decision=approved')
        self.assertEqual(json.loads((self.shop / PROOF).read_text())['review']['revision'], commit)
        self.lets_in(said, commit)

    def test_r11_without_the_module_factory(self):
        self.git('rm', '-q', 'docs/factory.md')
        self.save()
        for folder in (True, False):
            commit = self.branch('feat/total', {'a.txt': f'mine {folder}\n'})
            if not folder:
                self.git('switch', '-q', 'feat/total')
            said = self.changes('total')
            self.assertIn('Without the module `factory` nothing checks the merge', said)
            self.assertNotIn('integrate', said)
            self.do(said, 'merge --no-ff')
            self.assertEqual((self.commit('main^2'), self.git('branch', '--show-current').strip()), (commit, 'main'))
            self.git('branch', '-q', '-D', 'feat/total')

    def test_r11_a_name_that_is_a_command(self):
        name = "feat/x;touch$(id)'s"
        commit = self.branch(name, {'a.txt': 'mine\n'})
        said = self.changes(name)
        self.assertIn('no feature has the name of its branch', said)
        self.do(said, ' integrate ')
        self.assertEqual((self.commit('main^2'), self.git('log', '-1', '--format=%s').strip()), (commit, f'Merge branch {name}'))

    def test_r11_of_the_server_and_without_a_branch(self):
        commit = self.branch('feat/total', {'a.txt': 'mine\n'})
        self.git('update-ref', 'refs/remotes/origin/feat/total', commit)
        self.git('branch', '-q', '-D', 'feat/total')
        said = self.changes('total')
        self.do(said, '--decision=approved')
        self.assertIn('lets this version in', self.changes('total'))
        self.git('worktree', 'add', '-q', '--detach', str(self.root / 'loose'), commit)
        said = self.changes(str(self.root / 'loose'))
        self.assertIn('no feature has the name of its branch', said)
        self.do(said, ' integrate ')
        self.assertEqual(self.commit('main^2'), commit)

    def test_r13_what_a_server_squashed_is_in(self):
        """Only that it is in is known. A folder where a file is left out has nothing to be taken away."""
        self.work = self.tree('work', 'feat/total')
        self.write('a.txt', 'mine\n', self.work)
        self.save(cwd=self.work)
        self.git('merge', '-q', '--squash', 'feat/total')
        self.save('squashed')
        said = self.changes('total')
        self.assertIn('What it has is in main, with other commits.', said)
        self.assertNotIn('since the commit', said)
        self.assertIn(f'git -C {self.shop} -c status.showUntrackedFiles=normal worktree remove {self.work}', said)
        self.write('.gitignore', '', self.work)
        self.save(cwd=self.work)
        self.git('merge', '-q', '--ff-only', 'feat/total', ok=False)
        self.git('merge', '-q', '-X', 'theirs', '-m', 'all', 'feat/total')
        self.write('.env', 'KEY=1\n', self.work)
        said = self.changes('total')
        self.assertIn('its last commit is in main, and only what was not looked at or is left out stays here', said)
        self.assertNotIn('worktree remove', said)

    def test_r13_no_folder_goes_while_an_order_works_there(self):
        """Nor from inside it, when no folder has the main line."""
        import order_record
        self.work = self.tree('work', 'feat/total')
        orders = order_record.place(self.shop / '.git', make=True)
        turn = order_record.lock(orders, self.work, 'o-0000000000001-abcdef', 'write', [])
        said = self.changes('total')
        self.assertIn('The order o-0000000000001-abcdef works in its folder: wait for it.', said)
        self.assertNotIn('worktree remove', said)
        order_record.free(turn)
        self.git('switch', '-q', '-c', 'feat/other')
        [last] = [line for line in self.changes('total', root=self.work).splitlines() if 'worktree remove' in line]
        self.command('sh', '-c', last.partition(': ')[2], cwd=self.root)
        self.assertFalse(self.work.exists())

    def test_r11_the_main_line_that_was_shown(self):
        """`integrate` would hear a setting that nobody saved."""
        commit = self.branch('feat/total', {'a.txt': 'mine\n'})
        self.git('branch', 'develop')
        self.settings(proofs={'main_line': 'main'})
        self.save()
        self.settings(proofs={'main_line': 'develop'})
        self.lets_in(self.changes('total'), commit)

    def test_r11_a_team_policy(self):
        """Its own command, for the folder of the work: the policy refuses the one of the others. The code is that of the main line."""
        fixture = workflow_support.WorkflowTest()
        fixture.root, fixture.policy = self.shop, json.loads((ROOT / 'docs/team-policy/example.json').read_text())
        fixture.build()
        fixture.ready()
        self.save()
        work = self.tree('work', 'feat/feat-a')
        self.write('a.txt', 'mine\n', work)
        self.write('.agents/bootstrap.sh', 'exit 7\n', work)
        commit = self.save(cwd=work)
        said = self.changes('feat-a')
        self.assertIn('who reviews it is one of: human-reviewer.', said)
        self.assertNotIn('--revision', said)
        self.assertNotIn('waived', said)
        self.do(said, '--decision=approved')
        found = json.loads((work / 'progress/work/feat-a.json').read_text())['closing_review']
        self.assertEqual((found['role'], found['revision']), ('human-reviewer', commit))
        self.assertIn(f'integrate {commit}', said)


if __name__ == '__main__':
    main()
