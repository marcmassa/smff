"""Repeat the earlier one-check, quality and phase cases with the real planner."""
import json
import runpy
import unittest
from unittest.mock import patch

import test_rs_checks_phase as phase
import test_rs_checks_quality as quality
import test_rs_checks_run as one
import test_rs_pace_run as suite
from test_rs_pace_run import check, write
from twins import scenarios


def setUpModule():
    rs, env = phase.checkout()
    # Build the three probes as pace examples, replacing the stand-ins.
    folder = rs / 'pace/examples'
    folder.mkdir(exist_ok=True)
    for probe, name, marker, end in [(one, 'one', 'struct StandIn', 'fn one('),
                                     (quality, 'quality', 'struct Plan;', 'fn ask('),
                                     (phase, 'with_phase', 'struct Plan(', 'fn answer(')]:
        src = probe.HERE.with_suffix('.rs').read_text()
        helper = src[src.index('fn texts('):src.index('impl Decides for Plan')] if probe is phase else ''
        src = src[:src.index(marker)]+'use pace::planner;\n'+helper+src[src.index(end):]
        if probe is phase:
            src = src.replace('turns::session(&args[2..])', 'pace::serve(&args[0], &args[1..], Some(&source)).unwrap()')
        (folder / (name+'.rs')).write_text(src)
    suite.build(rs, env, '-p', 'pace', '--example', 'one', '--example', 'quality', '--example', 'with_phase',
                '-p', 'checks', '--features', 'checks/probe', '--example', 'checks_probe')
    one.DRIVER = str(rs / 'target/debug/examples/one')
    quality.PROBE = [str(rs / 'target/debug/examples/quality')]
    phase.PROBE = str(rs / 'target/debug/examples/with_phase')


class One(one.One):
    review = runpy.run_path(str(one.HERE.with_suffix('.review.py')))['Review']

    def test_r2_r3_r4_selector_base(self):
        self.review('test_r2_r4_confirm_base_after_execution').debug()
        self.review('test_r3_r4_failed_untracked_list_forces_whole_and_discards_old_base').debug()

    def test_r4_verify_before_worker_at_hit_and_at_selector_skip(self):
        for where in ('worker', 'hit', 'skip'):
            with self.subTest(where=where):
                case = self.review()
                self.addCleanup(case.doCleanups)
                row = case.selector(['sh', '-ec', 'touch wrong'], paths=['a.txt'])
                if where == 'hit':
                    write(case.cache, {'select': '0' * 64})
                if where == 'skip':
                    write(case.cache, {'select#base': one.check_inputs.base_of(case.root, row)})
                out = case.call('stale', 'argv', code=1).stdout
                self.assertEqual(b'--workspace' in out, where == 'worker')
                self.assertIn(b'changed before the check', out)
                self.assertFalse((case.root / 'wrong').exists())
                self.assertEqual(json.loads(case.cache.read_bytes()), {})

    def test_r2_each_selector_gets_changes_and_uses_the_original_command(self):
        for selector, expected in [('{affected:cargo}', '2 affected package(s): a, b'),
                                   ('{owners:cargo}', '1 affected package(s): a')]:
            self.make('normal')
            check_ = check('x', 'true', selector, '--lib')
            write(self.root / one.MANIFEST, dict(quality_checks=[check_]))
            missing = self.call('seed', 'argv', code=1, prefix=[*one.SIDE, one.DRIVER])
            self.assertIn(b"needs the module 'pace'", missing.stdout)
            write(self.root / '.agents/lib/affected.py')
            write(self.root / '.harness/.gitignore', '*\n')
            write(self.root / 'crates/a/lib.rs')
            write(self.world / 'cargo', suite.FAKE_CARGO.replace('    def package', '''
    if (root.parent/'change').exists():
        (root/'a.txt').write_text('changed')
    def package'''), 0o755)
            self.env['PATH'] = str(self.world)+':'+self.env['PATH']
            self.assertIn(b'--workspace', self.call('argv').stdout)
            base = json.loads(self.cache.read_bytes())['x#base']
            self.assertEqual(base['command'], check_['command'])
            self.assertEqual(one.check_inputs.changed_since(self.root, check_, base), [])
            self.assertIn(b'no package', self.call('argv').stdout)
            write(self.root / 'crates/a/lib.rs', 'new')
            self.assertIn(expected.encode(), self.call('argv').stdout)
            self.assertIn(b'--workspace', self.call('full', 'argv').stdout)
            self.assertNotIn(b'[PASS]', self.call('quiet').stdout)
            write(self.world / 'change')
            write(self.root / 'crates/c/main.rs', 'new')
            self.assertIn(b'a.txt', self.call('run', code=1).stdout)


class Prior(suite.Case):
    phase_more = runpy.run_path(str(phase.HERE.with_suffix('.more.py')))['More']
    test_r2_r6_installation = phase_more.test_r2_r6_the_installation_judges_a_worktree_without_it
    phase_review = runpy.run_path(str(phase.HERE.with_suffix('.review.py')))['Review']
    test_r6_two_installations_in_one_process = phase_review.test_r6_two_installations_in_one_process
    test_r2_r8_a_check_without_id = phase_review.test_r2_r8_a_check_without_id

    def test_r7_r8_two_phases_at_once(self):
        def planned(root, *rows):
            quality.setup(root, *rows, **suite.PLAN)
        with patch.dict(self.phase_more.ends.__globals__, setup=planned):
            self.phase_more('test_r8_two_phases_at_once').debug()

    def test_r2_repeated_id_from_real_parts(self):
        self.make()
        self.plan(check('a', 'false', '{part}', parts=2, when=['phase']), check('b', 'false', when=['phase']))
        said = self.json(prefix=[phase.PROBE, 'phase-checks', '--root', '.'], code=2, HARNESS_CHECK_SERIAL='1')
        self.assertEqual(said['failed_checks'], ['a', 'b'])
        self.assertEqual(sum('[FAIL]' in s for s in said['findings']), 3)

    def test_r2_r7_full_with_same_optional_pass(self):
        self.make()
        row = suite.shell('optional', 'test ! -e bad', required=False, **suite.SCOPED)
        quality.setup(self.root, row)
        self.project()
        write(self.root/'bad')
        self.assertIn('unchanged', self.project('--full'))
        self.plan(row)
        self.assertIn('unchanged', self.project())
        self.assertIn('[FAIL] optional (optional)', self.project('--full'))
        self.assertEqual(self.kept(self.root), {})

    def test_r2_r7_overlap(self):
        for name in ('test_r8_stack_up_allows_another_run', 'test_r8_done_cannot_restore_an_eviction', 'test_r8_merge_in_flight',
                     'test_r8_overlapping_checks', 'test_r6_r8_eviction_and_publication_locked'):
            quality.Quality(name).debug()

    def test_r2_plan_receives_split_declarations_and_group(self):
        self.make()
        self.plan(*scenarios.checks('parts')['quality_checks'], check('other'))
        out = self.call('plan', '--root', '.', '--group', 'suite', '--full', '--fresh', '--log-dir', 'log',
                        prefix=quality.PROBE).stdout
        self.assertIn('[PASS] setup', out)
        self.assertNotIn('[PASS] other', out)
        self.assertEqual(set(self.times()), {'setup', 'split 1/2', 'split 2/2'})


if __name__ == '__main__':
    unittest.main()
