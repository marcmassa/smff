"""The implementation log in the briefs: the sections a task needs, with their line ranges, and the
write budget of a phase."""
import contextlib
import io
import json
import sys
import unittest

from m1_support import ROOT, RepositoryTest
from test_work_brief import DESIGN, REQUIREMENTS, TASKS, exits
import test_work_brief  # a module, so that its tests do not run twice

sys.path.insert(0, str(ROOT / '.agents/lib'))

import build_loop  # noqa: E402
import continuous  # noqa: E402
import impl_log  # noqa: E402
import work_brief  # noqa: E402

LOG = '''# Implementation notes — F-1 sample

## Phase 1 — Intake

- R1 → `tests/test_intake.py::test_r1_stores`
- Next phase: the queue is `uploads`.

### Deviations

- Files go to a temp dir first, because the store is not atomic.

## Phase 2 — Worker

```sh
# a comment, not a heading
```

## Open questions for the owner

- Q1: which size limit? Default 10 MB.

## Traceability R<n> ↔ test

| R | Tests |
|---|---|
| R1 | `tests/test_intake.py::test_r1_stores` |

## Review round 1

- F1 fixed.

# Review round 2 — pasted report

- F2 left open.
'''


class LogFixture(RepositoryTest):
    write = test_work_brief.WorkBriefTest.write

    def setUp(self):
        super().setUp()
        self.write('feature_list.json', json.dumps({'features': [{'id': 'F-1', 'name': 'sample', 'status': 'in_progress'}]}))
        self.write('specs/sample/requirements.md', REQUIREMENTS)
        self.write('specs/sample/design.md', DESIGN)
        self.write('specs/sample/tasks.md', TASKS)
        self.write('.agents/agentic.json', json.dumps({'steering': []}))


class LogSectionsTest(LogFixture):
    """Briefs name the sections of the implementation log a task needs, with their line ranges."""

    def test_the_index_follows_the_headings_outside_code_and_counts_a_pasted_title_as_a_section(self):
        found = [(start, end, title) for start, end, title in impl_log.index(LOG)]
        self.assertEqual(found, [(1, 1, 'Implementation notes — F-1 sample'), (3, 10, 'Phase 1 — Intake'),
                                 (8, 10, 'Deviations'), (12, 16, 'Phase 2 — Worker'),
                                 (18, 20, 'Open questions for the owner'), (22, 26, 'Traceability R<n> ↔ test'),
                                 (28, 30, 'Review round 1'), (32, 34, 'Review round 2 — pasted report')])

    def test_the_phase_brief_points_to_the_previous_phase_the_deviations_open_items_and_the_last_review(self):
        self.write('progress/impl_sample.md', LOG)
        brief = work_brief.phase_brief(self.root)
        for expected in ('- `progress/impl_sample.md`: read only these sections, each a ranged read of the lines given:',
                         '  - [L3-10] Phase 1 — Intake (the previous phase: what this phase must know)',
                         '  - [L18-20] Open questions for the owner (open items, owner questions)',
                         '  - [L32-34] Review round 2 — pasted report (the latest review round)',
                         'search the full log; do not read it whole'):
            self.assertIn(expected, brief)
        for absent in ('[L8-10]', '[L12-', '[L22-', '[L28-', 'a comment'):
            self.assertNotIn(absent, brief, 'inside a section already named, the current phase, or not needed')
        first = work_brief.phase_brief(self.root, 'F-1', '1')
        self.assertIn('  - [L8-10] Deviations (deviations)', first)
        self.assertNotIn('previous phase', first)

    def test_the_review_brief_points_to_the_deviations_and_the_traceability(self):
        self.write('progress/impl_sample.md', LOG)
        brief = work_brief.review_brief(self.root, 'F-1')
        self.assertIn('  - [L8-10] Deviations (declared deviation)', brief)
        self.assertIn('  - [L22-26] Traceability R<n> ↔ test (R↔test traceability)', brief)
        for absent in ('[L3-', '[L18-', '[L32-'):
            self.assertNotIn(absent, brief)

    def test_without_a_log_or_its_headings_the_briefs_say_so_in_one_line(self):
        for brief in (work_brief.phase_brief(self.root), work_brief.review_brief(self.root, 'F-1')):
            self.assertEqual(brief.count('progress/impl_sample.md`'), 1 + brief.count('Append one section'), brief)
            self.assertIn('- No implementation log yet (`progress/impl_sample.md`): nothing recorded to read.', brief)
            self.assertNotIn('[L', brief)
        self.write('progress/impl_sample.md', 'Only prose, no headings.\n' * 50)
        for brief in (work_brief.phase_brief(self.root), work_brief.review_brief(self.root, 'F-1')):
            self.assertIn('`progress/impl_sample.md` has no headings to point into', brief)
            self.assertNotIn('[L', brief)
        self.write('progress/impl_sample.md', '# Notes\n\n## Setup\n\ntext\n')
        self.assertIn('no section of it is about what this phase needs', work_brief.phase_brief(self.root))

    def test_the_phase_brief_sets_the_heading_and_the_line_budget_of_the_phase_s_section(self):
        brief = work_brief.phase_brief(self.root)
        self.assertIn('- Append one section for this phase to `progress/impl_sample.md`, headed `## Phase 2 — Worker`, '
                      'of at most 40 lines:', brief)
        self.assertIn('No narrative, command output or code', brief)
        self.write('specs/sample/tasks.md', TASKS.replace('## Phase 2 — Worker', '## Worker'))
        self.write('.agents/agentic.json', json.dumps({'impl_log': {'phase_section_lines': 25}}))
        self.assertIn('headed `## Phase 2 — Worker`, of at most 25 lines', work_brief.phase_brief(self.root))


class LogBudgetTest(LogFixture):
    """One section per phase of at most N lines; over it, one advisory line that never blocks."""

    def long_log(self, lines):
        body = ''.join('- R1 → `t{}`\n'.format(n) for n in range(lines - 1))
        review = ''.join('- finding {}\n'.format(n) for n in range(100))
        self.write('progress/impl_sample.md', '# Notes\n\n## Phase 1 — Intake\n' + body + '\n## Review round 1\n' + review)

    def declare(self, command, **extra):
        self.write('.agents/agentic.json', json.dumps(dict({
            'steering': [], 'quality_checks': [{'id': 'unit', 'command': command, 'when': ['phase']}]}, **extra)))

    def test_a_phase_section_over_budget_is_one_line_and_a_review_round_is_not_a_phase(self):
        self.long_log(45)
        said = impl_log.over_budget(self.root)
        self.assertEqual(said, ['log budget: progress/impl_sample.md [L3-47] "Phase 1 — Intake" has 45 lines (budget 40): '
                                'keep R→test lines, deviations with their reason, decisions, open items, notes for '
                                'the next phase'])
        self.declare(exits(0), impl_log={'phase_section_lines': 45})
        self.assertEqual(impl_log.over_budget(self.root), [])
        self.declare(exits(0), impl_log={'phase_section_lines': 'many'})
        said = impl_log.over_budget(self.root)
        self.assertIn('impl_log.phase_section_lines must be a whole number above 0; using 40', said[0])
        self.assertEqual(len(said), 2, 'the default budget still applies')
        self.assertEqual(impl_log.over_budget(self.root, ['other'])[1:], [], 'only the logs asked for')

    def test_next_phase_and_the_phase_checks_report_it_without_changing_their_result(self):
        self.long_log(45)
        self.declare(exits(0))
        step = build_loop.next_phase(self.root)
        self.assertEqual(step['state'], 'build')
        self.assertEqual(len(step['advice']), 1)
        self.assertIn('\nlog budget: progress/impl_sample.md [L3-47]', build_loop.say(step))
        self.declare(exits(3, 'assertion failed'))
        step = build_loop.next_phase(self.root)
        self.assertEqual(step['state'], 'fix')
        self.assertNotIn('log budget', step['brief'], 'the fix brief carries only what fails')
        self.assertIn('log budget', build_loop.say(step))
        self.declare(exits(0))
        report = []
        self.assertTrue(continuous.phase(self.root, 'sample', report))
        self.assertEqual(len([line for line in report if line.startswith('log budget:')]), 1)
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            self.assertEqual(continuous.main(['phase', '--root', str(self.root)]), 0)
        self.assertIn('log budget: progress/impl_sample.md', errors.getvalue())


if __name__ == '__main__':
    unittest.main()
