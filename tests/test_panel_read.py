"""One project as the panel reads it (.agents/lib/panel_read.py): the features of every worktree with their specs, in any
installed version, and what is said of what cannot be read."""
import json
import os
from unittest import main, mock

from panel_support import TASKS, PanelTest, feature, panel_read


class VersionTests(PanelTest):
    """Every installed version is shown, with the records it has."""

    def test_r5_a_project_without_git_specs_or_log_has_its_features(self):
        self.features(feature(1, 'login', 'spec_ready'), feature(2, 'logout'))
        raw = self.read()
        self.assertEqual((raw['git'], raw['main'], raw['commits'], raw['branches'], raw['merges'], raw['problems']),
                         (False, None, [], [], [], []))
        self.assertEqual([(f['key'], f['name'], f['status'], f['spec'], f['phases']) for f in raw['features']],
                         [('F-1', 'login', 'spec_ready', None, None), ('F-2', 'logout', 'pending', None, None)])
        self.assertEqual([(w['path'], w['branch'], w['uncommitted']) for w in raw['worktrees']],
                         [(str(self.project), None, None)])
        self.assertEqual((raw['events'], raw['verifications']['results'], self.one(raw, 'F-1')['tested']), ([], [], None))

    def test_r5_a_repository_without_a_commit_is_shown(self):
        self.features(feature(1, 'login'))
        self.git('init', '-q', '-b', 'main')
        raw = self.read()
        self.assertEqual((raw['git'], raw['commits'], raw['problems']), (True, [], []))
        self.assertEqual((raw['worktrees'][0]['branch'], raw['worktrees'][0]['uncommitted']), ('main', 2))
        self.assertEqual(self.one(raw, 'F-1')['status'], 'pending')

    def test_r5_identifiers_of_any_form(self):
        items = [{'id': 'AUTH-7b', 'name': 'a'}, {'id': 12, 'name': 'b'}, {'name': 'only-a-name'}, {'id': 'only-an-id'},
                 {'id': 'ñandú 1', 'name': 'c'}, {'id': 'X-1', 'name': 'first'}, {'id': 'X-1', 'name': 'second'}]
        self.features(*items)
        self.spec('X-1-second')
        self.spec('only-a-name')
        self.spec('12-b')
        raw = self.read()
        self.assertEqual([f['key'] for f in raw['features']],
                         ['AUTH-7b', '12', 'only-a-name', 'only-an-id', 'ñandú 1', 'X-1-first', 'X-1-second'])
        self.assertEqual([f['key'] for f in raw['features'] if f['spec']], ['12', 'only-a-name', 'X-1-second'])

    def test_r5_a_spec_folder_without_identifier_is_the_one_of_its_name(self):
        self.features(feature(1, 'login', 'in_progress'), feature(2, 'logout', 'in_progress'), feature(3, 'both'))
        for name in ('login', 'F-2-logout', 'both', 'F-3-both', 'loose', 'templates'):
            self.spec(name)
        self.spec('../.kiro/specs/F-9-kiro')
        raw = self.read()
        self.assertEqual([f['spec'] for f in raw['features']], ['specs/login', 'specs/F-2-logout', 'specs/F-3-both'])
        self.assertEqual(raw['specs'], ['F-9-kiro', 'both', 'loose'], 'a folder of no feature is said, never joined')

    def test_r5_the_tasks_are_counted_by_phase_and_apart_from_the_closing_ones(self):
        self.features(feature(1, 'a'), feature(2, 'b'), feature(3, 'c'))
        self.spec('F-1-a', 'x  ')
        self.spec('F-2-b', 'xX ')
        self.write('specs/F-3-c/tasks.md', 'No task here\n')
        raw = self.read()
        self.assertEqual(self.one(raw, 'F-1')['phases'], [
            {'title': 'Phase 1 — Build', 'tasks': 2, 'done': 1, 'open': 1, 'closing': 0},
            {'title': 'Closure', 'tasks': 1, 'done': 0, 'open': 0, 'closing': 1}])
        self.assertEqual([p['open'] for p in self.one(raw, 'F-2')['phases']], [0, 0])
        self.assertEqual(self.one(raw, 'F-3')['phases'], [])

    def test_r5_the_requirements_whose_log_names_a_test(self):
        self.features(feature(1, 'a', 'done'), feature(2, 'b', 'done'), feature(3, 'c', 'done'))
        self.write('specs/F-1-a/requirements.md', '# R\n' + ''.join('\n### R{} — X\n'.format(n) for n in range(1, 13)))
        self.write('progress/impl_a.md', '\n'.join((
            '- R1 → `test_it_stores`; R2 (in part) → `tests/test_a.py`', '- R3 (the page) → what the first test above',
            '  protects, and `web/a.test.ts::shows it`', '| R4 | `src/a.rs::r4_reads` |', '| R5 | — |',
            '| R6–R7 | T5 | test_m1: a quoted path | PASS |', '| **R8** | shell | tests/test_a.sh |', 'R9 has no test yet',
            '- R10 → a check by hand', '- R99 → `test_of_another`')))
        self.write('specs/F-2-b/requirements.md', '### R1 — X\n')
        self.write('progress/impl_b.md', 'Nothing\n')
        self.write('specs/F-3-c/requirements.md', '### R1 — X\n')
        raw = self.read()
        self.assertEqual(self.one(raw, 'F-1')['requirements'], list(range(1, 13)))
        self.assertEqual(self.one(raw, 'F-1')['tested'], [1, 2, 3, 4, 6, 7, 8])
        self.assertEqual((self.one(raw, 'F-2')['tested'], self.one(raw, 'F-3')['tested']), ([], None),
                         'a log that names none, and no log')


class WorktreeTests(PanelTest):
    def test_r5_a_feature_that_is_only_in_a_worktree_is_shown(self):
        self.features(feature(1, 'login', 'done'))
        self.start()
        path = self.worktree('work', 'feat/search')
        self.features(feature(1, 'login', 'done'), feature(2, 'search', 'in_progress'), folder=path)
        self.spec('F-2-search', 'x  ', folder=path)
        found = self.one(self.read(), 'F-2')
        self.assertEqual((found['worktree'], found['own'], found['status'], found['spec']),
                         (str(path), True, 'in_progress', 'specs/F-2-search'))
        self.assertEqual([p['done'] for p in found['phases']], [1, 0])

    def test_r5_the_worktree_on_the_branch_of_the_feature_wins_and_the_others_are_named(self):
        self.features(feature(1, 'search'), feature(2, 'search-by-date'), feature(3, 'export'))
        self.start()
        for name, branch, number in (('one', 'feat/search', 0), ('two', 'feat/F-2-search-by-date', 1), ('three', 'try', 2)):
            path = self.worktree(name, branch)
            items = [feature(1, 'search'), feature(2, 'search-by-date'), feature(3, 'export')]
            items[number]['status'] = 'in_progress'
            self.features(*items, folder=path)
            self.commit('work', folder=path)
        raw = self.read()
        found = [(f['status'], f['worktree'].rsplit('/', 1)[1], f['own'], [e['status'] for e in f['elsewhere']])
                 for f in raw['features']]
        self.assertEqual(found, [('in_progress', 'one', True, ['pending'] * 3), ('in_progress', 'two', True, ['pending'] * 3),
                                 ('pending', 'project', False, ['in_progress'])],
                         'no branch is the one of the third: the main line says how it is, and the other is named')

    def test_r5_a_branch_already_merged_leaves_the_word_to_the_main_line(self):
        self.features(feature(1, 'search', 'in_progress'))
        self.start()
        path = self.worktree('work', 'feat/search')
        self.commit('part (F-1)', folder=path)
        self.git('merge', '-q', '--no-ff', '-m', 'Merge: search (F-1)', 'feat/search')
        os.utime(str(path / 'feature_list.json'), (self.clock, self.clock))
        self.features(feature(1, 'search', 'done'))
        self.commit('close F-1')
        self.assertEqual((self.one(self.read(), 'F-1')['status'], self.one(self.read(), 'F-1')['own']), ('done', False))
        self.features(feature(1, 'search', 'in_progress', title='Again'), folder=path)
        self.assertEqual((self.one(self.read(), 'F-1')['title'], self.one(self.read(), 'F-1')['own']), ('Again', True),
                         'opened again there, without a commit yet')

    def test_r5_a_worktree_whose_folder_is_gone_or_is_a_verification_tree(self):
        self.features(feature(1, 'login'))
        self.start()
        gone, tree, loose = self.worktree('gone', 'gone'), self.root / 'tree', self.root / 'loose'
        for path in (gone, tree):
            if path == tree:
                self.git('worktree', 'add', '-q', '--detach', tree)
            self.features(feature(1, 'login'), feature(8, 'copy'), folder=path)
        self.git('worktree', 'add', '-q', '--detach', loose)
        self.write('.harness/verification-tree', 'x', tree)
        self.command('rm', '-rf', gone)
        raw = self.read()
        self.assertEqual([f['key'] for f in raw['features']], ['F-1'])
        self.assertEqual([(w['name'], w['branch'], w['there']) for w in raw['worktrees']],
                         [('project', 'main', True), ('gone', 'gone', False), ('loose', None, True)])
        self.assertEqual(raw['problems'], [])

    def test_r5_a_project_whose_framework_is_ignored_and_linked_in_its_worktrees(self):
        self.features(feature(1, 'login', 'in_progress'))
        self.spec('F-1-login', 'x  ')
        self.write('.gitignore', '/.agents\n/feature_list.json\n/specs\n')
        self.start()
        plain, linked = self.worktree('plain', 'feat/other'), self.worktree('linked', 'feat/login')
        for name in ('feature_list.json', 'specs'):
            (linked / name).symlink_to(self.project / name)
        raw = self.read()
        self.assertEqual(raw['problems'], [])
        self.assertEqual([(w['name'], w['features'], w['uncommitted']) for w in raw['worktrees']],
                         [('project', 1, 0), ('linked', 1, 0), ('plain', None, 0)])
        found = self.one(raw, 'F-1')
        self.assertEqual((found['worktree'], found['own'], [p['done'] for p in found['phases']]),
                         (str(linked), True, [1, 0]))
        (linked / 'specs').unlink()
        self.assertEqual([p['done'] for p in self.one(self.read(), 'F-1')['phases']], [1, 0], 'the spec is only in the main one')

    def test_r5_a_project_inside_another_repository_has_no_history_of_its_own(self):
        inside = self.project / 'tools/inside'
        self.manifest(inside)
        self.features(feature(1, 'outer'))
        self.features(feature(1, 'inner'), folder=inside)
        self.start()
        raw = self.read(inside)
        self.assertEqual(([f['name'] for f in raw['features']], raw['commits'], self.codes(raw)), (['inner'], [], ['nested']))


class ChangeTests(PanelTest):
    def test_r15_the_uncommitted_files_and_the_last_edit_are_looked_at_apart(self):
        self.features(feature(1, 'login'))
        self.write('src/a.txt', 'a')
        self.start()
        work = self.worktree('work', 'feat/login')
        raw = self.read()
        self.assertEqual([(w['uncommitted'], w['edited']) for w in raw['worktrees']], [(0, None), (0, None)])
        for number in range(300):
            os.utime(str(self.write('new/{}.txt'.format(number), 'x', work)), (1000 + number, 1000 + number))
        (self.project / 'src/a.txt').unlink()
        before = panel_read.stamp(self.project)
        now = panel_read.look(raw)
        self.assertEqual([(w['uncommitted'], w['edited']) for w in now['worktrees']], [(1, None), (300, 1299)])
        self.assertEqual([w['uncommitted'] for w in raw['worktrees']], [0, 0], 'what was read stays as it was')
        self.assertEqual(panel_read.stamp(self.project), before, 'an edit does not make the panel read all again')
        os.utime(str(work / 'new/0.txt'), (4 * 10 ** 9, 4 * 10 ** 9))
        self.assertEqual(panel_read.look(raw)['worktrees'][1]['edited'], 1299, 'no edit is of the future')

    def test_r15_the_stamp_changes_with_what_is_read_and_with_nothing_else(self):
        self.features(feature(1, 'login'))
        self.spec('F-1-login')
        self.write('progress/impl_login.md', 'x')
        self.start()
        work = self.worktree('work', 'feat/login')
        place = panel_read.git_state.verification_place(self.project)
        before = panel_read.stamp(self.project)
        self.assertEqual(panel_read.stamp(self.project), before)
        for change in (lambda: self.commit('another'), lambda: self.commit('there', folder=work),
                       lambda: self.features(feature(1, 'login', 'done'), folder=work),
                       lambda: self.spec('F-1-login', 'x  ', folder=work), lambda: self.spec('F-2-new'),
                       lambda: self.write('progress/impl_login.md', 'y'), lambda: self.git('branch', 'new'),
                       lambda: self.write('verified.json', '{}', place), lambda: self.write('queue.json', '[]', place),
                       lambda: self.write('integrate-queue.json', '[]', place),
                       lambda: self.write('.git/smff/activity.jsonl', '{}\n'), lambda: self.write('.git/smff/tests.jsonl', '{}\n'),
                       lambda: self.command('rm', '-rf', work)):
            change()
            after = panel_read.stamp(self.project)
            self.assertNotEqual(after, before)
            self.assertEqual(panel_read.stamp(self.project), after)
            before = after

    def test_r15_the_history_is_read_again_only_when_a_branch_moves(self):
        self.features(feature(1, 'login', spec_approval={'spec_digest': 'a' * 64}))
        self.start()
        self.read()
        real, told = panel_read.panel_git.run, []
        with mock.patch.object(panel_read.panel_git, 'run', lambda root, *args: told.append(args[0]) or real(root, *args)):
            self.features(feature(1, 'login', 'done', spec_approval={'spec_digest': 'a' * 64}))
            raw = self.read()
            self.assertEqual((raw['features'][0]['status'], len(raw['commits']), told.count('log')), ('done', 1, 0))
            self.commit('more')
            del told[:]
            self.assertEqual((len(self.read()['commits']), told.count('log')), (2, 1), 'the approval is known already')


if __name__ == '__main__':
    main()
