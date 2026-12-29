"""Edits in git worktrees: the checks follow the edited file to its worktree, if it is of the same repository."""
import json
import subprocess
import sys
import unittest

from m1_support import ROOT, RepositoryTest
from test_staged_checks import counting
import test_staged_checks  # a module, so that its tests do not run twice

sys.path.insert(0, str(ROOT / '.agents/lib'))

import continuous  # noqa: E402
from check_run import Result  # noqa: E402


class WorktreeEditTest(RepositoryTest):
    """Features are built in git worktrees outside the main tree; the checks follow the edited file there."""
    write = test_staged_checks.StagedChecksTest.write

    def git(self, cwd, *args):
        subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid'] + list(args),
                       cwd=str(cwd), check=True, capture_output=True, env=self.env)

    def setUp(self):
        super().setUp()
        self.main, self.tree = self.root / 'project', (self.root / 'project-wt/feat-x')
        self.main.mkdir()
        self.git(self.main, 'init', '-q', '-b', 'main')
        self.write('project/.gitignore', 'runs.log\n')
        self.write('project/web/src/a.ts', 'let a = 1\n')
        self.git(self.main, 'add', '-A')
        self.git(self.main, 'commit', '-q', '-m', 'start')
        self.git(self.main, 'worktree', 'add', '-q', '-b', 'feat/x', str(self.tree))
        self.main, self.tree = self.main.resolve(), self.tree.resolve()

    def declare(self, *checks):
        self.write('project/.agents/agentic.json', json.dumps({'quality_checks': list(checks)}))

    def runs(self, where):
        log = where / 'runs.log'
        return log.read_text().split() if log.exists() else []

    def test_an_edit_in_a_worktree_runs_the_edit_checks_there_with_its_own_paths(self):
        self.declare({'id': 'lint', 'command': counting('lint:{file}'), 'when': ['edit'], 'paths': ['web/**/*.ts']})
        (self.tree / 'web/src/a.ts').write_text('let a = 2\n')
        passed, report = continuous.on_edit(self.main, [str(self.tree / 'web/src/a.ts')])
        self.assertEqual((passed, report), (True, []))
        self.assertEqual(self.runs(self.tree), ['lint:web/src/a.ts'])
        self.assertEqual(self.runs(self.main), [])
        self.declare({'id': 'lint', 'command': ['python3', '-c', 'import sys; print("bad", sys.argv[1]); sys.exit(1)',
                                                '{file}'], 'when': ['edit'], 'paths': ['web/**/*.ts']})
        event = json.dumps({'tool_name': 'Edit', 'tool_input': {'file_path': str(self.tree / 'web/src/a.ts')}})
        result = subprocess.run([sys.executable, str(ROOT / '.agents/lib/continuous.py'), 'on-edit', '--root',
                                 str(self.main), '--hook-input'], input=event, text=True, capture_output=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('in {}:'.format(self.tree), result.stderr)
        self.assertIn('bad web/src/a.ts', result.stderr)
        pending = json.loads((self.main / continuous.PENDING).read_text())['files']
        self.assertEqual(pending, [(self.tree / 'web/src/a.ts').as_posix()], 'kept until fixed, by its full path')

    def test_a_check_kept_out_of_worktrees_runs_on_main_tree_edits_only(self):
        self.declare({'id': 'whole', 'command': counting('whole'), 'when': ['edit'], 'paths': ['web/**/*.ts'],
                      'worktrees': False},
                     {'id': 'lint', 'command': counting('lint:{file}'), 'when': ['edit'], 'paths': ['web/**/*.ts']})
        (self.tree / 'web/src/a.ts').write_text('let a = 2\n')
        self.assertEqual(continuous.on_edit(self.main, [str(self.tree / 'web/src/a.ts')]), (True, []))
        self.assertEqual(self.runs(self.tree), ['lint:web/src/a.ts'], 'a cold whole-project build is not started there')
        (self.main / 'web/src/a.ts').write_text('let a = 3\n')
        self.assertEqual(continuous.on_edit(self.main, [str(self.main / 'web/src/a.ts')]), (True, []))
        self.assertEqual(sorted(self.runs(self.main)), ['lint:web/src/a.ts', 'whole'])

    def test_an_edit_in_another_repository_is_ignored(self):
        self.declare({'id': 'lint', 'command': counting('lint:{file}'), 'when': ['edit'], 'paths': ['**/*.ts']})
        other = self.root / 'other'
        (other / 'web/src').mkdir(parents=True)
        self.git(other, 'init', '-q')
        (other / 'web/src/b.ts').write_text('let b = 1\n')
        nested = self.main / 'vendor/lib'
        (nested / 'src').mkdir(parents=True)
        self.git(nested, 'init', '-q')
        (nested / 'src/c.ts').write_text('let c = 1\n')
        passed, report = continuous.on_edit(self.main, [str(other / 'web/src/b.ts'), str(nested / 'src/c.ts')])
        self.assertEqual((passed, report), (True, []))
        self.assertEqual(self.runs(other) + self.runs(nested) + self.runs(self.main), [])

    def test_a_phase_finished_for_a_feature_built_in_a_worktree_is_checked_in_that_worktree(self):
        self.declare({'id': 'unit', 'command': counting('unit'), 'when': ['phase']})
        tasks = '# Tasks\n\n## Phase 1 — One\n\n- [x] **T1** — a\n\n## Phase 2 — Two\n\n- [ ] **T2** — b\n'
        self.write('project-wt/feat-x/specs/y/tasks.md', tasks)
        passed, report = continuous.on_edit(self.main, [str(self.tree / 'specs/y/tasks.md')])
        self.assertEqual(report, ['phase complete in y: Phase 1 — One (checks run in {})'.format(self.tree)])
        self.assertEqual((self.runs(self.tree), self.runs(self.main)), (['unit'], []))
        self.write('project/specs/x/tasks.md', tasks)  # the spec stays in the main tree
        seen = []
        original = continuous.phase
        continuous.phase = lambda root, feature, report, workdir=None, *rest: seen.append((feature, workdir)) or True
        try:
            continuous.on_edit(self.main, [str(self.main / 'specs/x/tasks.md')])
        finally:
            continuous.phase = original
        self.assertEqual(seen, [('x', self.tree)], 'the worktree with the branch feat/x checked out')
        self.write('project/specs/z/tasks.md', tasks)
        continuous.on_edit(self.main, [str(self.main / 'specs/z/tasks.md')])
        self.assertEqual(self.runs(self.main), ['unit'], 'no worktree for z: its checks run in the main tree')



class MissingToolTest(unittest.TestCase):
    def test_a_check_whose_tool_is_not_installed_reports_one_line(self):
        result = Result(False, ['[FAIL] web-format (required): exit 127', '$ biome check --write .',
                                '/bin/bash: biome: command not found',
                                'error: script "format" exited with code 127'], 0.1, False)
        report = []
        self.assertFalse(continuous._keep_findings(result, report))
        self.assertEqual(len(report), 1)
        self.assertIn('web-format not run', report[0])
        self.assertIn('not installed', report[0])

    def test_an_ordinary_failure_keeps_its_output(self):
        result = Result(False, ['[FAIL] web-lint (required): exit 1', 'src/a.ts:1 unused variable'], 0.1, False)
        report = []
        continuous._keep_findings(result, report)
        self.assertEqual(report[0], '[FAIL] web-lint (required): exit 1')
        self.assertIn('src/a.ts:1 unused variable', report)

if __name__ == '__main__':
    unittest.main()
