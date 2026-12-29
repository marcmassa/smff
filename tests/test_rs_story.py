"""FEAT-024 phase 24. Follow the same feature through the shell entries, its records and Git."""
from pathlib import Path
import json
import runpy
import sys
import unittest

from program_support import BOOT

HERE = Path(__file__).resolve()
support = runpy.run_path(str(HERE.with_suffix('.project.py')))
Project, read, spec, ID, NAME, SPEC, LIST, PROOF = (
    support[k] for k in ('Project', 'read', 'spec', 'ID', 'NAME', 'SPEC', 'LIST', 'PROOF'))
KEY = ['--feature-id', ID]
BRANCH = 'feat/' + NAME
DONE = ['--target', 'done']


Factory = runpy.run_path(str(HERE.with_suffix('.factory.py')))['Factory']


class Story(Factory, Project):
    def step(self, name, *args, **options):
        # The mixed tests use the documented 'program' entry with the true Python beside it.
        # Neither the poisoned copy nor its candidate ever needs an explicit program prefix here.
        rust = self.mode == 'rust'
        cmd = [BOOT, name, *args]
        if name == 'check.sh':
            cmd = ['./check.sh', *args]
            rust = self.checked_by_rust
        elif self.mode.endswith('-first'):
            rust = (len(self.codes) % 2 == 0) == (self.mode == 'rust-first')
            if rust:
                if name == 'spec-digest':
                    args = ['--spec-dir', *args]
                action = 'spec-digest' if name == 'workflow-digest' else name
                cmd = [BOOT, 'program', action, '--root', self.project, *args]
        result = self.call(*cmd, **options)
        self.languages.append(rust)
        self.codes.append((name, result.returncode))
        self.states.append(read(self.project / LIST))
        return result

    def workflow(self, op, *args, **options):
        return self.step('workflow-' + op, *KEY, *args, **options)

    def state(self):
        return read(self.project / LIST)['features'][0]

    def proof(self):
        return read(self.project / PROOF)

    def start_feature(self):
        self.codes, self.states, self.languages = [], [], []
        root = self.project
        self.assertEqual(self.state()['status'], 'pending')
        spec(root)
        if not self.mode.endswith('-first'):
            self.assertIn('# Spec check', self.step('spec-check', *KEY).stdout)
        self.workflow('transition', '--target', 'spec_ready')
        self.assertEqual(self.state()['status'], 'spec_ready')
        digest = self.step('spec-digest', SPEC).stdout.strip()
        self.assertRegex(digest, r'^[0-9a-f]{64}$')
        self.assertEqual(self.step('workflow-digest', '--spec-dir', SPEC).stdout.strip(), digest)
        self.workflow('approve', '--reviewer', 'Ada', '--evidence-ref', 'meeting', '--spec-digest', digest)
        self.assertEqual(self.state()['spec_approval']['spec_digest'], digest)
        self.save_records('approved')
        self.workflow('validate', '--target', 'in_progress')
        self.workflow('transition', '--target', 'in_progress')
        self.assertEqual(self.state()['status'], 'in_progress')
        self.assertEqual(self.proof()['since'], self.g('rev-parse', 'main'))
        self.workflow('run-hook', '--event', 'on_implementation_start')
        self.save_records('start')
        self.g('switch', '-qc', BRANCH)

    def build(self):
        root = self.project
        tasks = root / SPEC / 'tasks.md'
        self.step('suggest-checks')
        for n, value in enumerate(('rig', 'wind'), 1):
            (root / 'sail.txt').write_text(value + '\n')
            event = json.dumps(dict(tool_input=dict(file_path=str(root / 'sail.txt'))))
            before = len(self.calls())
            self.assertEqual(self.step('on-edit', '--hook-input', '--reply-json', stdin=event).stdout, '{}\n')
            self.assertEqual([s.split()[0] for s in self.calls()[before:]], ['edit', 'on_code_edit'])
            tasks.write_text(tasks.read_text().replace('[ ]', '[x]', 1))
            edit = self.step('on-edit', '--file', SPEC + '/tasks.md')
            self.assertIn('Phase ' + str(n), edit.stderr)
            self.assertEqual(read(root / '.harness/phase-state.json')[NAME], ['Phase 1', 'Phase 2'][:n])
            self.step('phase-checks', '--feature-name', NAME)
            if not self.mode.endswith('-first'):
                next_step = self.step('next-phase', *KEY, '--json', '--no-brief')
                self.assertEqual(json.loads(next_step.stdout)['state'], 'build' if n == 1 else 'done')
            commit = self.save('phase ' + str(n))
            check = self.step('check.sh', '--no-color', '--full', code=1 if n == 1 else 0)
            self.assertIn('Workflow state, approvals, and evidence are consistent', check.stdout)
            self.assertIn('delivery ' + commit, self.calls())
            if n == 1:
                self.assertIn('[FAIL] sail-delivery', check.stdout)
                self.assertFalse((self.records / 'checks.json').exists() and read(self.records / 'checks.json'))
            else:
                self.assertIn('All checks passed', check.stdout)
                [row] = read(self.records / 'checks.json').values()
                self.assertEqual(row['commit'], commit)
                self.check_judge(row, self.checked_by_rust)
        self.assertEqual(self.calls().count('on_phase_complete'), 4 if self.mode.endswith('-first') else 6)
        self.assertEqual(sum(row.startswith('phase ') for row in self.calls()), self.calls().count('on_phase_complete'))

    def receive(self):
        event = ['--event', 'on_review_start']
        self.workflow('run-hook', *event, code=1)
        self.assertIn('reviewer unavailable', self.state()['pending_hook']['error'])
        self.workflow('recover', *event, '--authorized-by', 'Ada', '--evidence-ref', 'resolved')
        self.assertNotIn('pending_hook', self.state())
        self.assertEqual(self.calls().count('on_review_start'), 1)
        review = ['--decision', 'approved', '--reviewer', 'Kim', '--evidence-ref', 'notes']
        refused = self.workflow('review', *review, '--only-records', code=1)
        self.assertIn('sail.txt', refused.stderr)
        self.assertNotIn('review', self.proof())
        self.workflow('review', *review)
        self.assertEqual(self.proof()['review']['revision'], self.g('rev-parse', BRANCH))
        if self.mode.endswith('-first'):
            refused = self.workflow('validate', *DONE, code=1)
            self.assertIn('has not received', refused.stderr)
        self.save_records('review')
        self.g('switch', '-q', 'main')
        self.g('merge', '--no-ff', '-qm', 'receive work', BRANCH)
        self.assertIn('full ' + self.proof()['review']['revision'], self.calls())

    def review(self):
        self.receive()
        if self.mode.endswith('-first'):
            # Hand the queue to the other language, then have the first
            # read its verdict. The closing steps consume the full run.
            self.received = self.g('rev-parse', 'main')
            self.step('verify', '--status', code=3)
            self.step('verify', '--queue')
            self.assertEqual(read(self.place / 'queue.json'), [dict(commit=self.received, root=str(self.project))])
            self.step('verify', '--drain')
            self.check_run(self.received, self.languages[-1])
            self.assertEqual(read(self.place / 'queue.json'), [])
            self.assertIn('[PASS] ' + self.received[:12], self.step('verify', '--status').stdout)
        self.workflow('validate', *DONE)
        self.workflow('transition', *DONE)
        self.assertEqual(self.state()['status'], 'done')
        self.assertTrue(self.proof()['closed']['checks']['full'])
        self.assertEqual(self.proof()['closed']['checks']['commit'], self.g('rev-parse', 'main'))
        self.assertEqual(self.calls().count('on_feature_done'), 1)
        self.save_records('done')
        self.step('workflow-check')

    def story(self, mode, clone=False, installation=False):
        self.make(mode, clone, installation)
        self.start_feature()
        self.build()
        self.review()
        names = {self.received: 'received'} if mode.endswith('-first') else self.factory()
        return self.audit(names, self.proof())

    def compare(self, mode, clone, installation=False):
        # Cold Rust builds and Python controls share a transcript across suites.
        actual = self.story(mode, clone, installation)
        expected = read(HERE.with_suffix('.json'))
        if installation:
            expected['main'] = ['A\troute.txt', 'M\tsail.txt']
        self.assertEqual(actual, expected)
        if mode == 'rust':
            # Already switched in FEAT-023, so not part of the Python control.
            message = dict(session_id='boat', hook_event_name='SessionStart')
            said = self.call(BOOT, 'on-agent', '--hook-input', stdin=json.dumps(message))
            self.assertEqual((said.stdout, said.stderr), ('', ''))
            self.assertEqual(self.events()[-1]['event'], 'session started')
            self.untouched()

    def test_r2_r6_python(self):
        for clone in (False, True):
            with self.subTest(clone=clone):
                self.compare('python', clone)

    def test_r2_r6_project(self):
        self.compare('rust', False)

    def test_r2_r6_clone(self):
        self.compare('rust', True)

    def test_r2_r6_installation(self):
        self.compare('rust', False, installation=True)

    def test_r2_r6_python_installation(self):
        self.compare('python', False, installation=True)

    def test_r2_r11_remaining_callers(self):
        self.make('rust', False)
        self.call(BOOT, 'brief')  # nothing in progress yet
        self.start_feature()
        tasks = self.project / SPEC / 'tasks.md'
        tasks.write_text(tasks.read_text().replace('[ ]', '[x]'))
        self.assertEqual(tasks.read_text().count('[x]'), 2)
        self.save('all tasks checked')
        self.assertEqual(self.state()['status'], 'in_progress')
        self.call(BOOT, 'init')  # the plan has a separate reader
        survey = runpy.run_path(str(HERE.with_suffix('.entries.py')))['survey']
        survey(self, KEY, SPEC)

    def interrupted(self, fallback):
        self.make('rust', False)
        if not fallback:
            kit = support['kit']
            kit.replace(self.project, kit.SECTIONS / 'options.sh', kit.REVOKE, '')
        # Fail *inside* the delivery check after proof-run begin. No tracked
        # input changes between a successful validation and the failed run.
        path = self.project / support['MANIFEST']
        manifest = read(path)
        [delivery] = [c for c in manifest['quality_checks'] if c['id'] == 'sail-delivery']
        delivery['command'][-1] += '''
case "${STORY_FAILURE:-}" in
    missing) mv "$SMFF_PROGRAMS" "$SMFF_PROGRAMS.away" && exit 17 ;;
    ordinary) exit 17 ;;
esac'''
        path.write_text(json.dumps(manifest, indent=2) + '\n')
        self.save('add interruption to the delivery check')
        self.start_feature()
        self.build()
        self.receive()
        # The review and merge commits legitimately inherit the whole pass.
        main = self.g('rev-parse', 'main')
        checks = self.records / 'checks.json'
        before = read(checks)
        [old] = before.values()
        self.assertNotEqual(old['commit'], main)
        self.assertTrue(old['full'])
        self.workflow('validate', *DONE)
        away = self.store.with_name(self.store.name + '.away')
        self.env['STORY_FAILURE'] = 'missing'
        try:
            failed = self.step('check.sh', '--no-color', '--full', code=1)
            self.assertIn('[FAIL] sail-delivery', failed.stdout)
            self.assertIn('this run does not count as a proof:', failed.stdout)
            self.assertIn('No program was run', failed.stdout)
            self.assertFalse(self.store.exists())
            self.assertTrue(away.is_dir())
        finally:
            del self.env['STORY_FAILURE']
            if away.is_dir():
                away.rename(self.store)
        self.assertEqual(self.g('rev-parse', 'HEAD'), main)
        self.assertIn('delivery ' + main, self.calls())
        return before

    def test_r2_r5_without_shell_removal(self):
        # Negative control. The previous proof lets the failed commit through.
        before = self.interrupted(fallback=False)
        self.assertEqual(read(self.records / 'checks.json'), before)
        self.workflow('validate', *DONE)

    def no_pass(self):
        refused = self.workflow('validate', *DONE, code=1)
        self.assertIn('no whole run of the checks passed on main', refused.stderr)

    def test_r2_r5_revocation(self):
        self.interrupted(fallback=True)
        checks = self.records / 'checks.json'
        self.assertFalse(checks.exists())
        self.no_pass()

        # Now fail an identical rerun with proof-run available. Rust must
        # remove the matching record itself. The shell must not erase the file.
        main = self.g('rev-parse', 'main')
        args = ('check.sh', '--no-color', '--full')
        self.step(*args)
        [passed] = read(checks).values()
        self.assertEqual((passed['commit'], passed['full']), (main, True))
        self.workflow('validate', *DONE)
        self.env['STORY_FAILURE'] = 'ordinary'
        failed = self.step(*args, code=1)
        del self.env['STORY_FAILURE']
        self.assertIn('[FAIL] sail-delivery', failed.stdout)
        self.assertNotIn('No program was run', failed.stdout)
        self.no_pass()
        self.assertEqual(read(checks), {})

    def test_r7_mixed(self):
        both = []
        for mode in ('rust-first', 'python-first'):
            with self.subTest(mode=mode):
                both.append(self.story(mode))
                self.assertEqual(self.languages, [mode == 'rust-first', mode == 'python-first'] * 14)
        if len(both) == 2:
            self.assertEqual(*both)


if __name__ == '__main__':
    chosen = sys.argv.pop(1) if sys.argv[1:2] and sys.argv[1].startswith('--') else ''
    case = {'': 'Story.test_r2_r6_project', '--clone': 'Story.test_r2_r6_clone', '--mixed': 'Story.test_r7_mixed'}
    case['--python'] = 'Story.test_r2_r6_python'
    case['--installation'] = 'Story.test_r2_r6_installation'
    case['--python-installation'] = 'Story.test_r2_r6_python_installation'
    case['--entries'] = 'Story.test_r2_r11_remaining_callers'
    case['--revoke'] = ['Story.test_r2_r5_revocation', 'Story.test_r2_r5_without_shell_removal']
    if chosen == '--faults':
        Faults = runpy.run_path(str(HERE.with_suffix('.faults.py')))['Faults']
        case[chosen] = 'Faults'
    if chosen == '--today':
        Today = runpy.run_path(str(HERE.with_suffix('.today.py')))['Today']
        case[chosen] = 'Today'
    unittest.main(defaultTest=case[chosen], verbosity=2)
