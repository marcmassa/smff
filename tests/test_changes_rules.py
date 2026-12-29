"""The rules of today that `rs/changes` reads again, asked to the Python of this checkout and to the Rust (R5). One that changes only in one
of the two fails here."""
import json
from pathlib import Path
from unittest import main

from test_changes_support import ChangesTest
import order_record
import proof_code
import proof_places
import proof_runs
import proofs


class RulesTest(ChangesTest):
    def rule(self, rule, of='', **more):
        return self.ask(rule=rule, of=str(of), **more)

    def test_r5_which_files_are_code_and_their_digest(self):
        names = ('feature_list.json', 'in/feature_list.json', 'progress/x.md', 'progress', 'in/progress/x', '.harness/x', 'specs/F-1/design.md',
                 'specs/F-1/tasks.md', 'specs/F-1/requirements.md', '.kiro/specs/F-1/design.md', 'specs/templates/design.md', 'specs/F-1/more.md',
                 'specs/design.md', 'specs/F-1/in/design.md', 'in/specs/F-1/design.md', 'specs/F-1/design.md2', 'acción.txt', 'a\nb\tc.txt',
                 '.kiro/specs/templates/tasks.md', 'x.txt')
        seen = set()
        for name in names:
            with self.subTest(name):
                self.git('switch', '-q', '--detach', self.first)
                self.write(name, 'x\n')
                commit = self.save()
                mine = proof_code.code(self.shop, commit)
                self.assertEqual(self.rule('code', commit=commit), mine)
                seen.add(mine)
        self.assertGreater(len(seen), 8)

    def test_r5_the_runs_of_the_checks(self):
        self.assertIsNone(self.rule('run', 'a' * 64))
        old = proof_code.code(self.shop, self.first)
        proof_runs.end(self.shop, proof_runs.begin(self.shop), True, True)
        self.write('a.txt', 'another\n')
        new = proof_code.code(self.shop, self.save())
        proof_runs.end(self.shop, proof_runs.begin(self.shop), True)
        found = proof_runs.runs(self.shop)
        self.assertEqual({*found}, {old, new})
        for digest in (old, new, 'b' * 64):
            self.assertEqual(self.rule('run', digest), found.get(digest))
        self.write('.git/smff/checks.json', json.dumps({old: 'no run', new: {'at': 1}}))
        found = proof_runs.runs(self.shop)
        for digest in (old, new):
            self.assertEqual(self.rule('run', digest), found.get(digest))
        for text in ('[]', '{'):  # the Python takes it as no run; here it is said that it is not known
            self.write('.git/smff/checks.json', text)
            self.assertEqual(proof_runs.runs(self.shop), {})
            with self.assertRaises(ValueError):
                self.rule('run', old)

    def test_r1_the_folders_of_the_project(self):
        self.tree('one', 'feat/one')
        self.git('worktree', 'add', '-q', '--detach', str(self.root / 'line\nbreak'))
        self.write('.harness/verification-tree', '', self.tree('verify', 'checks'))
        self.tree('gone', 'gone').rename(self.root / 'moved')
        stolen = self.tree('stolen', 'stolen')
        (stolen / '.git').unlink()
        self.command('git', 'init', '-q', stolen)
        self.git('worktree', 'add', '-q', '--orphan', '-b', 'new', str(self.root / 'orphan'))
        for root in (self.shop, self.root / 'one'):
            mine = {(str(folder.resolve()), head, branch) for _, folder, head, branch in proof_places._worktrees(root)}
            self.assertEqual(len(mine), 3)
            self.assertEqual({tuple(one) for one in self.ask(root=str(root), rule='places')}, mine)

    def test_r1_the_folders_when_the_git_folder_is_in_another_place(self):
        self.command('git', 'init', '-q', '--separate-git-dir', self.root / 'apart.git', self.shop)
        self.tree('one', 'feat/one')
        mine = {(str(folder.resolve()), head, branch) for _, folder, head, branch in proof_places._worktrees(self.shop)}
        self.assertEqual({tuple(one) for one in self.rule('places')}, mine)
        self.assertEqual(len(mine), 2)

    def test_r5_the_review_that_a_feature_has(self):
        one = {'id': 'F-1', 'name': 'total', 'status': 'in_progress', 'proofs': 1}
        whole = {'format_version': 1, 'feature_id': 'F-1', 'review': {'decision': 'approved', 'reviewer': 'Eva'}}
        cases = [(one, whole), (one, dict(whole, review={'decision': 'waived'})), (dict(one, proofs=None), whole), (one, None),
                 (one, {'format_version': 1, 'feature_id': 'F-1'}), (one, dict(whole, feature_id='F-2')), (one, dict(whole, format_version=2)), (one, dict(whole, review='approved')),
                 (one, dict(whole, review=None)), (one, dict(whole, review=[])), (one, dict(whole, format_version=1.0)), (one, dict(whole, format_version=True)),
                 (one, dict(whole, format_version='1')), (one, dict(whole, feature_id=None)), (one, dict(whole, feature_id='')), (one, dict(whole, feature_id=7)),
                 (one, []), (dict(one, id=7), whole)]
        for at, (feature, proof) in enumerate(cases):
            with self.subTest(at):
                self.write('feature_list.json', json.dumps({'features': [{'name': 'other', 'id': 'F-0'}, feature]}))
                place = self.write('progress/proofs/total.json', json.dumps(proof))
                if proof is None:
                    place.unlink()
                commit = self.save()
                try:
                    mine = proofs.decision(self.shop, feature)
                except ValueError:
                    for where in ('', commit):
                        with self.assertRaises(ValueError):
                            self.rule('review', 'total', commit=where)
                    continue
                for where in ('', commit):
                    self.assertEqual((self.rule('review', 'total', commit=where) or {}).get('decision'), mine)
        self.assertEqual(self.rule('review', 'none'), 'no feature')

    def test_r5_two_features_with_one_name(self):
        """The Python is given one of them. Here only the name of the branch is known, so it is not known whose review it is."""
        one = {'id': 'F-1', 'name': 'total', 'status': 'in_progress', 'proofs': 1}
        self.write('feature_list.json', json.dumps({'features': [one, dict(one, id='F-2')]}))
        self.write('progress/proofs/total.json', json.dumps({'format_version': 1, 'feature_id': 'F-1', 'review': {'decision': 'approved'}}))
        self.assertEqual(proofs.decision(self.shop, one), 'approved')
        with self.assertRaisesRegex(ValueError, 'more than one feature is called total'):
            self.rule('review', 'total')

    def test_r5_the_order_that_works_in_a_folder(self):
        common = self.shop / '.git'
        self.assertIsNone(self.rule('order', self.shop))
        orders = order_record.place(common, make=True)
        turn = order_record.turn(orders, self.shop)
        self.assertIsNone(self.rule('order', self.shop))
        name = 'o-1700000000000-abcdef'
        handle = order_record.lock(orders, self.shop, name, 'write', [])
        self.assertEqual((order_record.holder(turn)[0], self.rule('order', self.shop)), (name, name))
        self.assertIsNone(self.rule('order', self.root))
        self.write('new.txt', 'x\n')
        self.assertIn(f'order: {name} works in this folder', self.listed()['main'])
        order_record.free(handle)
        self.assertEqual((order_record.holder(turn)[0], self.rule('order', self.shop)), ('', None))
        order_record.free(order_record.lock(orders, self.shop, name, 'write', []))  # to ask leaves it free

    def test_r1_the_main_line(self):
        def mine():
            try:
                return proof_code.main_line(self.shop)
            except ValueError:
                return None

        def theirs():
            try:
                return self.rule('main_line')
            except ValueError:
                return None
        self.assertEqual((mine(), theirs()), ('main', 'main'))
        self.git('update-ref', 'refs/remotes/origin/develop', self.first)
        self.assertEqual((mine(), theirs()), (None, None))
        for said in ('develop', 'origin/develop', 'none', '', 3):
            with self.subTest(said):
                self.write('.agents/agentic.json', json.dumps({'proofs': {'main_line': said}}))
                self.assertEqual(theirs(), mine())
        line, full = {'main_line': 'main'}, {'verification': {'require_full_before_done': True}}
        for said, more in (([], {}), ({'checks': 1, **line}, {}), ({'checks': None, **line}, {}), ({'unknown': 'x', **line}, {}),
                           ({'checks': False, **line}, full), ({'main_line': ' '}, {}), ({'main_line': None}, {}), (None, {})):
            with self.subTest(said):
                self.write('.agents/agentic.json', json.dumps(dict(more, proofs=said)))
                self.assertEqual((mine(), theirs()), (None, None))
        for said, more in (({'checks': False, **line}, {}), ({'merged': True, **line}, full)):
            self.write('.agents/agentic.json', json.dumps(dict(more, proofs=said)))
            self.assertEqual((mine(), theirs()), ('main', 'main'))

    def test_r1_a_branch_of_here_that_is_called_as_one_of_the_server_is_not_the_main_line(self):
        """The Python takes it as that of the server. Here, whoever makes it would say what was received."""
        self.git('branch', '-q', 'origin/trunk')
        with self.assertRaisesRegex(ValueError, 'more than one branch'):
            proof_code.main_line(self.shop)
        self.assertEqual(self.rule('main_line'), 'main')
        self.assertIn('Nothing is seen that waits to enter main.', self.changes())

    def test_r5_a_project_in_a_folder_of_a_larger_repository_is_refused(self):
        """The Python takes it; here it is out of scope, and it is said."""
        self.write('inner/x.txt', 'x\n')
        self.save()
        self.assertIn('is not the top folder of a Git repository', self.changes(root=self.shop / 'inner', code=1))


if __name__ == '__main__':
    main()
