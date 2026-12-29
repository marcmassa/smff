"""Phase and review briefs for fresh-context workers, and ready-to-edit steering files."""
import contextlib
import io
import json
from pathlib import Path
import sys
import unittest

from m1_support import ROOT, RepositoryTest

sys.path.insert(0, str(ROOT / '.agents/lib'))

import build_loop  # noqa: E402
import spec_check  # noqa: E402
import work_brief  # noqa: E402

REQUIREMENTS = '''# Requirements — sample

## Requirements

### R1 — Accept
- **Pattern:** Event
- WHEN a file arrives, the service SHALL store it.

### R2 — Refuse
- **Pattern:** Unwanted
- IF the file is too large, THEN the service SHALL answer 413.

**Worker**

### R3 — Analyse
- **Pattern:** Event
- WHEN a file is stored, the worker SHALL analyse it.

### R4 — Unused here
- **Pattern:** Ubiquitous
- The service SHALL log nothing secret.

## Traceability

| Criterion | Covered by |
|---|---|
| Works | R1, R2 |
'''
DESIGN = '''# Design

## Affected Files

| File | Change |
|---|---|
| `src/intake.py` | create |

## Interfaces

Not part of a phase brief.
'''
TASKS = '''# Tasks

## Phase 1 — Intake

- [x] **T1** — Store the file _(R1)_
- [x] **T2** — Refuse large files _(R2)_

## Phase 2 — Worker

- [x] **T3** — Wire the queue _(R1)_
- [ ] **T4** — Analyse stored files _(R3)_

## Closure

- [ ] **T5** — Document traceability _(R1–R3)_
'''


class WorkBriefTest(RepositoryTest):
    def setUp(self):
        super().setUp()
        features = [{'id': 'F-1', 'name': 'sample', 'status': 'in_progress', 'title': 'Sample'},
                    {'id': 'F-2', 'name': 'other', 'status': 'pending'}]
        self.write('feature_list.json', json.dumps({'features': features}))
        self.write('specs/sample/requirements.md', REQUIREMENTS)
        self.write('specs/sample/design.md', DESIGN)
        self.write('specs/sample/tasks.md', TASKS)
        self.write('.agents/agentic.json', json.dumps({'steering': [{'name': 'c', 'file': 'steering/c.md'}]}))

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def test_the_default_phase_is_the_first_with_open_tasks_and_carries_only_what_it_cites(self):
        brief = work_brief.phase_brief(self.root)
        self.assertIn('phase 2/3: Phase 2 — Worker', brief)
        self.assertIn('- [x] T3', brief)
        self.assertIn('- [ ] T4 — Analyse stored files', brief)
        self.assertIn('### R3 — Analyse', brief)
        self.assertIn('the worker SHALL analyse it', brief)
        for absent in ('### R1', '### R2', '### R4', '**Worker**', 'Traceability', 'Not part of a phase brief'):
            self.assertNotIn(absent, brief)
        self.assertIn('`src/intake.py`', brief)
        self.assertIn('steering/c.md', brief)
        self.assertIn('not `./check.sh`', brief)
        self.assertIn('to `progress/impl_sample.md`', brief)

    def test_a_phase_is_chosen_by_number_or_title_and_ranges_of_requirements_expand(self):
        self.assertIn('phase 1/3', work_brief.phase_brief(self.root, 'F-1', '1'))
        closure = work_brief.phase_brief(self.root, 'sample', 'closure')
        for number in (1, 2, 3):
            self.assertIn('### R{} —'.format(number), closure)
        self.assertNotIn('### R4', closure)
        with self.assertRaisesRegex(ValueError, 'matches 2 phases'):
            work_brief.phase_brief(self.root, 'F-1', 'phase')

    def test_a_cited_requirement_that_does_not_exist_is_reported_not_skipped(self):
        self.write('specs/sample/tasks.md', TASKS.replace('_(R3)_', '_(R9)_'))
        self.assertIn('R9 — not found in requirements.md', work_brief.phase_brief(self.root))

    def test_a_phase_brief_is_much_smaller_than_the_spec_it_replaces(self):
        filler = ''.join('### R{0} — Filler\n- The service SHALL do thing {0}.\n\n'.format(n) for n in range(10, 80))
        self.write('specs/sample/requirements.md', REQUIREMENTS.replace('## Traceability', filler + '## Traceability'))
        self.write('specs/sample/design.md', DESIGN + 'x' * 20000)
        spec = sum((self.root / 'specs/sample' / name).stat().st_size for name in
                   ('requirements.md', 'design.md', 'tasks.md'))
        self.assertLess(len(work_brief.phase_brief(self.root)) * 8, spec)

    def test_nothing_is_built_of_a_blocked_feature_and_it_can_still_be_read(self):
        self.write('feature_list.json', json.dumps({'features': [{'id': 'F-1', 'name': 'sample', 'status': 'blocked'}]}))
        for ask in (lambda: work_brief.phase_brief(self.root, 'F-1', '1'), lambda: build_loop.next_phase(self.root, 'sample', brief=False)):
            self.assertRaisesRegex(ValueError, '^F-1 is blocked: ', ask)
        self.assertIn('R3', work_brief.review_brief(self.root, 'F-1'))
        self.assertIn('# Specs (1)', spec_check.approvals(self.root, ['F-1']))

    def test_nothing_to_brief_and_ambiguous_features_fail_clearly(self):
        self.write('specs/sample/tasks.md', TASKS.replace('[ ]', '[x]'))
        with self.assertRaisesRegex(ValueError, 'every task is checked'):
            work_brief.phase_brief(self.root)
        with self.assertRaisesRegex(ValueError, 'no feature F-9'):
            work_brief.phase_brief(self.root, 'F-9')
        with self.assertRaisesRegex(ValueError, 'has no tasks.md'):
            work_brief.phase_brief(self.root, 'F-2')

    def test_the_review_brief_lists_every_requirement_and_keeps_the_reviewer_in_its_copy(self):
        self.write('progress/impl_sample.md', '# notes\n')
        brief = work_brief.review_brief(self.root, 'F-1', '/scratch/copy')
        for expected in ('R1 — Accept', 'R4 — Unused here', 'Requirements (4)', 'Work only inside `/scratch/copy`',
                         'progress/impl_sample.md', 'by mutation', 'APPROVE or CHANGES REQUIRED', 'steering/c.md',
                         'smallest correction', 'did not examine'):
            self.assertIn(expected, brief)
        self.assertNotIn('SHALL', brief, 'titles only: the reviewer reads the requirements in the file')
        self.assertNotIn('Work only inside', work_brief.review_brief(self.root, 'F-1'))

    def test_the_commands_are_wired_and_read_only(self):
        before = sorted(str(path) for path in self.root.rglob('*'))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(work_brief.main(['phase', '--root', str(self.root), '--phase', '2']), 0)
            self.assertEqual(work_brief.main(['review', '--root', str(self.root)]), 0)
            self.assertEqual(work_brief.main(['phase', '--root', str(self.root), '--feature-id', 'F-9']), 1)
        log = self.root / '.harness'  # where the activity log is in a project without git: the review started
        self.assertEqual(sorted(before + [str(log), str(log / 'activity.jsonl')]),
                         sorted(str(path) for path in self.root.rglob('*')))
        shown = self.command(ROOT / '.agents/bootstrap.sh', 'phase-brief', '--help', cwd=ROOT).stdout
        self.assertIn('--phase', shown)


def exits(code, says='', needs=None):
    body = 'import pathlib, sys; print({!r}); '.format(says)
    if needs:
        body += 'sys.exit(0 if pathlib.Path({!r}).exists() else {})'.format(needs, code)
    else:
        body += 'pathlib.Path("ran.log").write_text("ran"); sys.exit({})'.format(code)
    return ['python3', '-c', body]


class NextPhaseTest(WorkBriefTest):
    def declare(self, command):
        self.write('.agents/agentic.json', json.dumps({
            'steering': [{'name': 'c', 'file': 'steering/c.md'}],
            'quality_checks': [{'id': 'unit', 'command': command, 'when': ['phase']}]}))

    def test_before_any_phase_is_complete_it_hands_out_the_first_without_running_checks(self):
        self.write('specs/sample/tasks.md', TASKS.replace('[x]', '[ ]'))
        self.declare(exits(1))
        step = build_loop.next_phase(self.root)
        self.assertEqual((step['state'], step['phase'], step['phases']), ('build', 1, 3))
        self.assertEqual(step['open_tasks'], ['T1', 'T2'])
        self.assertIn('phase 1/3: Phase 1 — Intake', step['brief'])
        self.assertFalse((self.root / 'ran.log').exists())

    def test_a_failing_phase_check_turns_the_next_step_into_a_fix_of_the_phase_just_finished(self):
        self.declare(exits(3, 'assertion failed in intake'))
        step = build_loop.next_phase(self.root, 'F-1')
        self.assertEqual((step['state'], step['phase'], step['title']), ('fix', 1, 'Phase 1 — Intake'))
        self.assertTrue(any('assertion failed in intake' in line for line in step['findings']))
        for expected in ('Fix brief — F-1 sample — after phase 1/3', 'assertion failed in intake',
                         'do not start the next phase', 'steering/c.md'):
            self.assertIn(expected, step['brief'])

    def test_green_checks_hand_out_the_next_open_phase_and_at_the_end_say_done(self):
        self.declare(exits(0))
        step = build_loop.next_phase(self.root)
        self.assertEqual((step['state'], step['phase'], step['open_tasks'], step['light']), ('build', 2, ['T4'], False))
        self.assertIn('phase 2/3: Phase 2 — Worker', step['brief'])
        self.write('specs/sample/tasks.md', TASKS.replace('[ ]', '[x]'))
        self.assertEqual(build_loop.next_phase(self.root)['state'], 'done')
        self.declare(exits(2))
        self.assertEqual(build_loop.next_phase(self.root)['state'], 'fix', 'done only while the checks pass')

    def test_the_closure_phase_is_left_to_the_delivery_and_not_handed_to_a_worker(self):
        self.declare(exits(0))
        built = TASKS.replace('- [ ] **T4**', '- [x] **T4**')
        self.write('specs/sample/tasks.md', built)
        step = build_loop.next_phase(self.root)
        self.assertEqual((step['state'], step['closure']), ('done', ['T5']))
        self.assertIn('closure tasks for /done: T5', build_loop.say(step))
        self.write('specs/sample/tasks.md', built.replace('## Closure', '## Phase 3 — Cierre'))
        self.assertEqual(build_loop.next_phase(self.root)['closure'], ['T5'])
        words = built.replace('## Closure', '## Phase 3 — Closing words').replace('Document traceability', 'Write the page')
        self.write('specs/sample/tasks.md', words)
        self.assertEqual(build_loop.next_phase(self.root)['state'], 'build', 'only a closure heading is skipped')

    def test_delivery_can_be_work_or_a_real_close(self):
        built = TASKS.replace('- [ ] **T4**', '- [x] **T4**').replace('Document traceability', 'Write the page')
        for title in ('Delivery', 'Entrega', 'Delivery and recovery', 'Entrega y recuperación'):
            with self.subTest(title=title):
                self.write('specs/sample/tasks.md', built.replace('## Closure', '## Phase 3 — ' + title))
                step = build_loop.next_phase(self.root, checks=False)
                if title in ('Delivery', 'Entrega'):
                    self.assertEqual((step['state'], step['closure']), ('done', ['T5']))
                else:
                    self.assertEqual(step['state'], 'build')
                    self.assertEqual((step['phase'], step['open_tasks']), (3, ['T5']))

    def test_delivery_tasks_inside_a_work_phase_are_left_to_the_delivery(self):
        self.declare(exits(0))
        mixed = TASKS.replace('## Closure', '## Phase 3 — Decisions and closure').replace(
            '- [ ] **T5** — Document traceability _(R1–R3)_',
            '- [ ] **T5** — Write the ADR _(R3)_\n- [ ] **T6** — Run `./check.sh` and verify all tests pass\n'
            '- [ ] **T7** — Set status to done through `workflow-transition`')
        self.write('specs/sample/tasks.md', mixed.replace('- [ ] **T4**', '- [x] **T4**'))
        step = build_loop.next_phase(self.root)
        self.assertEqual((step['state'], step['phase'], step['open_tasks']), ('build', 3, ['T5']))
        self.assertIn('T6 — Run `./check.sh` and verify all tests pass (for `/done`: leave it)', step['brief'])
        self.assertNotIn('T5 — Write the ADR _(R3)_ (for', step['brief'])
        self.write('specs/sample/tasks.md', mixed.replace('- [ ] **T4**', '- [x] **T4**').replace('- [ ] **T5**', '- [x] **T5**'))
        step = build_loop.next_phase(self.root)
        self.assertEqual((step['state'], step['closure']), ('done', ['T6', 'T7']))

    def test_a_task_that_changes_what_the_check_does_is_built_in_its_phase(self):
        for text in ('`./check.sh` and `brief` show what is left', 'The message of `./check.sh` when it runs twice'):
            self.assertFalse(work_brief.closing('Phase 3 — Complete or not', text), text)
        for text in ('Run M1 tests and ./check.sh', 'Re-render adapters and run `./check.sh`', 'Ejecutar `./check.sh`',
                     'Pasar todas las pruebas y después `./check.sh`'):
            self.assertTrue(work_brief.closing('Phase 3 — Complete or not', text), text)

    def test_the_checks_run_where_the_code_is_and_the_brief_points_back_to_the_spec(self):
        import tempfile
        worktree = tempfile.mkdtemp(prefix='worktree-')
        self.addCleanup(__import__('shutil').rmtree, worktree, True)
        (Path(worktree) / 'built-here').write_text('yes')
        self.declare(exits(5, 'not built', needs='built-here'))
        self.assertEqual(build_loop.next_phase(self.root)['state'], 'fix')
        step = build_loop.next_phase(self.root, workdir=worktree)
        self.assertEqual(step['state'], 'build')
        self.assertEqual(step['workdir'], str(Path(worktree).resolve()))
        for expected in ('Work in `{}`'.format(Path(worktree).resolve()), str(self.root.resolve() / 'specs/sample'),
                         str(self.root.resolve() / 'steering/c.md')):
            self.assertIn(expected, step['brief'])

    def test_a_light_phase_is_flagged_and_the_command_prints_json_without_the_brief(self):
        self.write('specs/sample/tasks.md', TASKS.replace('## Phase 2 — Worker', '## Phase 2 — Worker (light)'))
        self.declare(exits(0))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(work_brief.main(['next', '--root', str(self.root), '--json', '--no-brief']), 0)
        step = json.loads(out.getvalue())
        self.assertEqual((step['state'], step['light']), ('build', True))
        self.assertNotIn('brief', step)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            work_brief.main(['next', '--root', str(self.root), '--no-checks'])
        self.assertTrue(out.getvalue().startswith('next: build phase 2/3: Phase 2 — Worker (light) (open: T4)'))
        shown = self.command(ROOT / '.agents/bootstrap.sh', 'next-phase', '--help', cwd=ROOT).stdout
        for option in ('--workdir', '--json', '--no-brief', '--no-checks'):
            self.assertIn(option, shown)


class SpecCheckTest(RepositoryTest):
    write = WorkBriefTest.write

    def setUp(self):
        super().setUp()
        self.write('.agents/agentic.json', json.dumps({'steering': [{'name': 'c', 'file': 'steering/c.md'}]}))
        self.write('specs/sample/tasks.md', TASKS)
        features = [{'id': 'F-1', 'name': 'sample', 'status': 'spec_ready'},
                    {'id': 'F-2', 'name': 'other', 'status': 'spec_ready'},
                    {'id': 'F-20', 'name': 'later', 'status': 'pending'}]
        self.write('feature_list.json', json.dumps({'features': features}))
        self.write('specs/sample/requirements.md', REQUIREMENTS + '\n| Id | Question | Default |\n|---|---|---|\n'
                   '| Q1 | Which size limit? | 10 MB |\n')
        self.write('specs/sample/design.md', DESIGN + '\nF-1 reads the queue F-2 publishes.\n')
        self.write('specs/other/requirements.md', '### R1 — One\n- The tool SHALL work.\n')
        self.write('specs/other/design.md', '# Design\n')
        self.write('specs/other/tasks.md', '## Phase 1 — All (light)\n\n' +
                   ''.join('- [ ] **T{0}** — Step {0} _(R1)_\n'.format(n) for n in range(1, 8)) +
                   '- [ ] **T8** — Stray _(R9)_\n')

    def test_the_approval_digest_counts_each_spec_awaiting_a_human(self):
        digest = spec_check.approvals(self.root)
        self.assertIn('# Specs awaiting approval (2)', digest)
        self.assertIn('| F-1 | sample | 4 | 5 | 3 (0, 2) | 1 | 0 | F-2 |', digest)
        self.assertIn('| F-2 | other | 1 | 8 | 1 (1, 8) | 0 | 0 | — |', digest)
        self.assertIn('- F-1: R4 has no task', digest)
        self.assertIn('- F-2: R9 is cited by a task but not defined', digest)
        self.assertIn('- F-2: phase "Phase 1 — All (light)" holds 8 tasks (more than 6)', digest)
        self.assertNotIn('F-20', digest)
        self.assertNotIn('Q1', digest)

    def test_the_digest_lists_open_questions_with_their_defaults_on_request(self):
        digest = spec_check.approvals(self.root, ['F-1'], questions=True)
        self.assertIn('approval (1)', digest)
        self.assertIn('- Q1 Which size limit? → default: 10 MB', digest)
        self.assertNotIn('| F-2 | other', digest)

    def test_the_spec_check_brief_points_at_the_specs_it_shares_contracts_with(self):
        brief = spec_check.spec_check_brief(self.root, 'F-1')
        self.assertIn('# Spec check — F-1 sample', brief)
        self.assertIn('  - F-2 `specs/other/`', brief)
        self.assertIn('- R4 has no task', brief)
        self.assertIn('Verdict: READY or FIX FIRST', brief)
        self.assertIn('steering/c.md', brief)

    def test_the_command_fails_plainly_for_an_unknown_feature(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = spec_check.main(['check', '--root', str(self.root), '--feature-id', 'F-404'])
        self.assertEqual(code, 1)
        self.assertIn('[FAIL] spec-check: no feature F-404', err.getvalue())
        self.write('feature_list.json', json.dumps({'features': []}))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(spec_check.main(['approvals', '--root', str(self.root)]), 0)
        self.assertEqual(out.getvalue().strip(), 'No spec awaits approval.')


class SteeringScaffoldTest(RepositoryTest):
    def test_add_steering_writes_a_file_that_needs_no_cleaning_before_its_rules(self):
        consumer = self.export()
        self.command('./.agents/bootstrap.sh', 'add-steering', 'no-shortcuts', '--description',
                     'Agents take no "shortcuts"', '--applies-to', 'implementer,reviewer', cwd=consumer)
        text = (consumer / 'steering/no-shortcuts.md').read_text()
        self.assertTrue(text.startswith('---\nname: no-shortcuts\ndescription: "Agents take no \'shortcuts\'"\n'
                                        'applies_to:\n  - "implementer"\n  - "reviewer"\n---\n'), text)
        self.assertIn('# no-shortcuts', text)
        for leftover in ('Template', 'Copia', '<unique-name>', '{name}', '{description}', '<!-- TODO'):
            self.assertNotIn(leftover, text)
        entry = [item for item in json.loads((consumer / '.agents/agentic.json').read_text())['steering']
                 if item['name'] == 'no-shortcuts'][0]
        self.assertEqual(entry['applies_to'], ['implementer', 'reviewer'])


if __name__ == '__main__':
    unittest.main()
