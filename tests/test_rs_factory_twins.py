"""FEAT-024 T39. The verification tree and what is kept, as the Python of today leaves them, in each project of the twins."""
import unittest
from unittest.mock import patch

import factory_support as fs
from factory_support import PYTHON, driver
import twins
from twins import projects


class Lists(unittest.TestCase):
    """The same project for both languages, and the whole folder after each one."""

    def compare(self, cases, how='commit', **more):
        compared = twins.compare

        def same(expected, actual, accepted=()):
            compared(fs.translate(fs.plain(expected), how), fs.plain(actual), accepted)

        def ready(world, kind, command=None):
            fs.prepare(world, kind, command, how=how, **more)
        with patch.object(projects, 'prepare', ready), patch.object(twins, 'compare', same):
            for case in cases:
                with self.subTest(case=case['name']):
                    # One at a time, so that each failure is seen: the list needs the three kinds.
                    whole = [dict(case, name=kind, kind=kind) for kind in ('normal', 'broken', 'hostile') if kind == case['kind']]
                    with patch.object(twins, 'KINDS', {case['kind']}):
                        twins.check(dict(command='verify', cases=whole, git=False), python=PYTHON, rust=[driver(), 'run'], timeout=20)

    def test_r2_r3_projects_that_git_follows(self):
        well = ('merged', 'moving-main', 'verified-only', 'lfs', 'crlf', 'runs', 'shallow', 'dirty-submodule', 'two-mains',
                'branch-worktree', 'skip-worktree')
        cases = [dict(name=name, kind='normal', project=name) for name in well]
        cases.append(dict(name='lfs-missing', kind='broken', project='lfs-missing', expected_exit=dict(code=2, reason='no filter')))
        cases.append(dict(name='tree-held', kind='hostile', project='tree-held', expected_exit=dict(code=2, reason='busy')))
        cases.append(dict(name='no-commit', kind='broken', project='merged', args=['nothing'], expected_exit=dict(code=2, reason='none')))
        self.compare(cases)

    def test_r2_r6_projects_where_git_ignores_smff(self):
        self.compare([dict(name=name, kind='normal', project=name) for name in ('merged', 'crlf', 'runs')], how='installation')

    def test_r2_a_check_that_fails(self):
        check = b'#!/bin/sh\nseq 1 60\nmkdir -p "$HARNESS_CHECK_LOG_DIR"\necho whole >"$HARNESS_CHECK_LOG_DIR/unit.log"\nexit 7\n'
        self.compare([dict(name='fails', kind='broken', project='merged', expected_exit=dict(code=7, reason='it fails'))], check=check)
        self.compare([dict(name='killed', kind='broken', project='merged', expected_exit=dict(code=247, reason='a signal'))],
                     check=b'#!/bin/sh\nkill -9 $$\n')


if __name__ == '__main__':
    unittest.main()
