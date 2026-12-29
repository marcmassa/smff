#!/usr/bin/env python3
import json
from pathlib import Path
import subprocess
import sys
import unittest

from m1_support import ROOT, RepositoryTest

sys.path.insert(0, str(ROOT / '.agents' / 'lib'))

import trace  # noqa: E402

REQUIREMENTS = ''.join('### R{0} — Rule {0}\n- The tool SHALL do {0}.\n\n'.format(n) for n in range(1, 7))


class TraceTest(RepositoryTest):
    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def git(self, *args):
        subprocess.run(['git', *args], cwd=str(self.root), check=True, capture_output=True, env=self.env)

    def setUp(self):
        super().setUp()
        self.env.update({'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.invalid',
                         'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.invalid'})
        self.write('feature_list.json', json.dumps({'features': [{'id': 'F-1', 'name': 'sample',
                                                                  'status': 'in_progress'}]}))
        self.write('specs/sample/requirements.md', REQUIREMENTS)
        self.write('specs/sample/tasks.md', '## Phase 1 — All\n\n- [x] **T1** — Build _(R1)_\n')
        self.write('src/old_test.rs', '#[test]\nfn r5_was_there_before() {}\n')
        self.git('init', '-q', '-b', 'main')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'start')
        self.git('checkout', '-q', '-b', 'feature')
        self.write('tests/rules.rs', '#[test]\nfn r1_r2_reads_the_rule() {}\nfn helper_r3_is_not_a_test() {}\n')
        self.write('tests/test_more.py', 'def test_r3_writes():\n    pass\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'feature')
        self.git('checkout', '-q', 'main')
        self.write('src/later_test.rs', '#[test]\nfn r6_arrived_on_main() {}\n')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'main moves')
        self.git('checkout', '-q', 'feature')
        self.git('merge', '-q', '--no-edit', 'main')
        self.write('web/view.test.ts', 'it("R4, R5: shows it", () => {})\n')

    def test_only_tests_named_in_the_feature_s_own_commits_and_work_count(self):
        report, missing = trace.trace(self.root)
        self.assertEqual(missing, [6])
        self.assertIn('tests/rules.rs::r1_r2_reads_the_rule', report)
        self.assertIn('tests/test_more.py::test_r3_writes', report)
        self.assertIn('web/view.test.ts::R4, R5: shows it', report)
        self.assertNotIn('helper_r3', report)
        self.assertNotIn('r6_arrived_on_main', report)
        self.assertNotIn('r5_was_there_before', report)

    def test_writing_keeps_a_row_written_by_hand_and_replaces_the_rest(self):
        self.write('progress/impl_sample.md', '# Log\n\n' + trace.SECTION + '\n\n| R | Tests |\n|---|---|\n'
                   '| R1 | `stale::name` |\n| R6 | `tests/e2e.rs::h1_hostile_shape` |\n\n## Deviations\n\nNone.\n')
        report, missing = trace.trace(self.root, write=True)
        self.assertEqual(missing, [])
        notes = (self.root / 'progress/impl_sample.md').read_text()
        self.assertIn('| R6 | `tests/e2e.rs::h1_hostile_shape` |', notes)
        self.assertNotIn('stale::name', notes)
        self.assertIn('## Deviations\n\nNone.', notes)
        self.assertEqual(notes.count(trace.SECTION), 1)

    def test_a_branch_already_merged_asks_for_its_base(self):
        self.git('checkout', '-q', 'main')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'view')
        with self.assertRaises(ValueError):
            trace.trace(self.root)

    def test_a_branch_without_commits_of_its_own_is_not_called_merged(self):
        self.git('checkout', '-q', '-f', 'main')
        self.git('checkout', '-q', '-b', 'fresh')
        (self.root / 'web/view.test.ts').write_text('')
        self.write('tests/test_new.py', 'def test_r6_new():\n    pass\n')
        report, missing = trace.trace(self.root)
        self.assertEqual(missing, [1, 2, 3, 4, 5])
        self.assertIn('tests/test_new.py::test_r6_new', report, 'the work that is not committed counts')
        (self.root / 'tests/test_new.py').unlink()
        (self.root / 'web/view.test.ts').unlink()
        self.write('progress/notes.md', 'a record is not the work\n')
        with self.assertRaisesRegex(ValueError, 'HEAD has no commit that main lacks'):
            trace.trace(self.root)

    def head(self):
        return subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=str(self.root), check=True, capture_output=True,
                              text=True, env=self.env).stdout.strip()

    def test_after_the_merge_into_main_the_merge_brings_in_the_feature_s_tests(self):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'view')
        self.git('checkout', '-q', 'main')
        before = self.head()
        self.git('merge', '-q', '--no-ff', '--no-edit', 'feature')
        report, missing = trace.trace(self.root, base=before)
        self.assertEqual(missing, [6])
        for test in ('tests/rules.rs::r1_r2_reads_the_rule', 'tests/test_more.py::test_r3_writes',
                     'web/view.test.ts::R4, R5: shows it'):
            self.assertIn(test, report)
        self.assertNotIn('r6_arrived_on_main', report, 'what main already held is not the feature')
        self.assertNotIn('r5_was_there_before', report)
        self.git('checkout', '-q', 'feature')
        self.assertNotIn('r6_arrived_on_main', trace.trace(self.root, base=before)[0],
                         'main merged into the feature branch still brings nothing of the feature')

    def test_writing_refuses_to_replace_a_table_with_one_that_names_far_fewer_tests(self):
        rows = ''.join('| **R{0}** | `a.rs::r{0}_one`<br>`b.rs::r{0}_two` |\n'.format(n) for n in range(1, 7))
        table = '# Log\n\n' + trace.SECTION + '\n\n| R | Tests |\n|---|---|\n' + rows + '\n## Deviations\n\nNone.\n'
        self.write('progress/impl_sample.md', table)
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'view')
        with self.assertRaisesRegex(trace.Refused, 'names 12 tests and the new one only 0'):
            trace.trace(self.root, base=self.head(), write=True)
        result = self.command(ROOT / '.agents/bootstrap.sh', 'trace', '--base', self.head(), '--write', ok=False,
                              env=dict(self.env, ROOT_DIR=str(self.root)))
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('not written', result.stderr)
        self.assertIn('--force', result.stderr)
        self.assertEqual((self.root / 'progress/impl_sample.md').read_text(), table, 'the table is left as it was')
        trace.trace(self.root, base=self.head(), write=True, force=True)
        notes = (self.root / 'progress/impl_sample.md').read_text()
        self.assertNotIn('**R1**', notes)
        self.assertIn('| R1 | — |', notes)
        self.assertIn('## Deviations\n\nNone.', notes)

    def test_titles_run_to_their_own_quote_and_each_forms_count(self):
        self.write('web/more.test.ts', 'it("R1 can\'t lose the row", () => {})\n'
                   'test.each([["a", 1], ["b", (2)]])("R2 %p keeps it", (x) => {})\n'
                   "it.only('R3 says \\'quoted\\' words', () => {})\n"
                   'test.each`\n  a | b\n`("R6 from a table", () => {})\n'
                   'test("not a requirement", () => {})\n')
        report, missing = trace.trace(self.root)
        self.assertEqual(missing, [])
        self.assertIn("web/more.test.ts::R1 can't lose the row", report)
        self.assertIn('web/more.test.ts::R2 %p keeps it', report)
        self.assertIn("web/more.test.ts::R3 says 'quoted' words", report)
        self.assertIn('web/more.test.ts::R6 from a table', report)

    def test_another_features_tests_in_a_file_this_one_touched_do_not_count(self):
        self.write('src/old_test.rs', '#[test]\nfn r5_was_there_before() {}\nfn changed_by_this_feature() {}\n')
        self.write('web/view.test.ts', 'it("R4: shows it", () => {})\n')
        report, missing = trace.trace(self.root)
        self.assertNotIn('r5_was_there_before', report, 'only its body changed here')
        self.assertIn('without a test: R5, R6', report)
        self.assertEqual(missing, [5, 6])
        report, _ = trace.trace(self.root, everything=True)
        self.assertIn('src/old_test.rs::r5_was_there_before', report)

    def test_writing_refuses_to_add_a_table_beside_one_written_by_hand(self):
        log = '# Log\n\n## R \u2194 test\n\n| R | Tests |\n|---|---|\n| R1 | `tests/rules.rs::r1_r2_reads_the_rule` |\n' \
              '| R6 | checked by hand on the device |\n\n## Deviations\n\nNone.\n'
        self.write('progress/impl_sample.md', log)
        with self.assertRaisesRegex(trace.Refused, 'under "R \u2194 test" \\(2 tests named\\)'):
            trace.trace(self.root, write=True)
        self.assertEqual((self.root / 'progress/impl_sample.md').read_text(), log)
        trace.trace(self.root, write=True, force=True)
        notes = (self.root / 'progress/impl_sample.md').read_text()
        self.assertEqual(notes.count(trace.SECTION), 1)
        self.assertIn('checked by hand on the device', notes)

    def test_the_command_fails_while_a_requirement_has_no_test(self):
        result = self.command(ROOT / '.agents/bootstrap.sh', 'trace', ok=False,
                              env=dict(self.env, ROOT_DIR=str(self.root)))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('without a test: R6', result.stdout)


if __name__ == '__main__':
    unittest.main()
