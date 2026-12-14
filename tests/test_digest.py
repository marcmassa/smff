"""Context digests of progress logs: keep/drop rules, the section map, freshness and the summariser.

The briefs and the on_run_end hook: test_digest_flow.py."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from m1_support import ROOT, RepositoryTest

sys.path.insert(0, str(ROOT / '.agents/lib'))

import digest  # noqa: E402

LOG = '''# FEAT-1 sample — implementation log

Worktree: `/work/feat-1` (branch `feat/sample`).

## Phase 1 — Store

Paths are relative to `modules/store/`.

| R | Tests |
|---|---|
| R1 | `tests/store.rs::r1_stores_a_file`, `tests/store.rs::r1_keeps_the_bytes` |
| R2 | `tests/store.rs::r2_refuses_a_large_file` |

We started by reading the old code and spent a while on the loop. It was a long afternoon.

```text
$ cargo test
running 3 tests
test r1_stores_a_file ... ok
test r2_refuses_a_large_file ... ok
```

### Deviations and notes

- `Store::put` returns `Result<Id, Refused>` instead of the design's `Id`, because a refusal must carry its reason.
- `Store::put` returns `Result<Id, Refused>` instead of the design's `Id`, because a refusal must carry its reason.
- Decision: the index is kept in memory since the store holds at most 1,000 entries.
- `Store::put` streams the body to disk instead of buffering it, because a large upload must not exhaust the memory of the service. The limit is `MAX_BODY` = 64 KiB and the timeout is 120 s, read from `STORE_TIMEOUT`. A great deal of further prose follows here to make sure this item is cut.

### For the next phase

- Phase 2 must wire `Queue::push` into `Store::put`.
- Q3 is still open: whether a retry counts as a new file.

## Phase 2 — Queue

| R | Tests |
|---|---|
| R3 | not named: covered by the end-to-end run |

The queue lives in `modules/queue/src/lib.rs`. Nothing else about it was surprising today.

- The `open_files` counter lives in `Queue` and is reset on restart.

### Desviaciones

- La cola descarta mensajes duplicados porque el broker entrega al menos una vez.

### Next phase

- Closure: write the ADR for the queue.

## Open questions

- Q3: does a retry count as a new file? Answer: no, the owner answered that it is the same file.

## Review fixes (round 1)

Verdict: CHANGES REQUIRED.

1. B1 (R2): the size check ran after reading the whole body. It now stops at the limit. The test reads only 64 KiB of a larger body. Before the fix it read all of it and the memory grew without bound. The reviewer found it by mutation and the test failed before the fix.
2. m1: renamed `put_all` to `put_many`. Nothing else changed in the module.
3. m2: not changed, because the contract allows an empty body.

Reviewed and left as is: the retry loop has no jitter; deferred to the backlog.

## Traceability R<n> ↔ test

| R | Tests |
|---|---|
| R1 | `modules/store/tests/store.rs::r1_stores_a_file` |
| R2 | `modules/store/tests/store.rs::r2_refuses_a_large_file`; `modules/store/tests/limit.rs::r2_stops_at_the_limit` |
| R3 | — (end-to-end run) |
| R4 | `modules/store/tests/many.rs::r4_case_one`, `::r4_case_two`, `::r4_case_three`, `::r4_case_four`, `::r4_case_five`, `::r4_case_six`, `::r4_case_seven` |
| R5–R6 | `modules/store/tests/pair.rs::r5_own_test`, `::r6_own_test`, `::shared_case` |
'''
NARRATIVE = 'Then we ran the whole suite again and looked at the numbers for a while, which took most of the day.\n\n'
CONFIG = {'enabled': True, 'files': ['progress/impl_*.md'], 'budget': {'ratio': 0.15, 'bytes': 12000},
          'min_source_bytes': 0, 'summariser': {'kind': 'deterministic'}}


def body(text, cfg=None):
    cfg = dict(digest.DEFAULTS, **(cfg or {}))
    return digest.render('progress/impl_sample.md', text.encode(), cfg)


class KeepDropTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text, cls.notes = body(LOG)

    def test_the_header_names_the_source_its_hash_and_where_the_detail_is(self):
        first = self.text.splitlines()[0]
        self.assertEqual(digest.HEADER.match(first).group(3), digest.sha256(LOG.encode()))
        self.assertIn('A map of `progress/impl_sample.md`', self.text)
        self.assertIn("line range\n> in `progress/impl_sample.md`", self.text)

    def test_every_heading_carries_the_line_range_of_its_section(self):
        lines = LOG.splitlines()
        heads = [(n, len(l) - len(l.lstrip('#'))) for n, l in enumerate(lines, 1) if l.startswith('#')]
        for position, (start, level) in enumerate(heads):
            end = next((n - 1 for n, other in heads[position + 1:] if other <= level), len(lines))
            while not lines[end - 1].strip():
                end -= 1
            self.assertIn('{} [L{}-{}]\n'.format(lines[start - 1], start, end), self.text)
        self.assertIn('## Phase 1 — Store [L5-', self.text)
        self.assertIn('### For the next phase [L', self.text, 'a superseded section is still on the map')

    def test_the_header_says_to_answer_from_the_map_then_read_only_a_section(self):
        for words in ('Answer from it first', 'read only', "that section's line range", 'whole log only if no section'):
            self.assertIn(words, ' '.join(self.text.split('\n> ')))

    def test_decisions_deviations_and_their_reasons_are_kept(self):
        self.assertIn('because a refusal must carry its reason', self.text)
        self.assertIn('since the store holds at most 1,000 entries', self.text)
        self.assertIn('porque el broker entrega al menos una vez', self.text, 'Spanish markers')

    def test_open_items_questions_and_answers_are_kept(self):
        self.assertIn('the owner answered that it is the same file', self.text)
        self.assertIn('3. m2: not changed, because the contract allows an empty body.', self.text)
        self.assertIn('deferred to the backlog', self.text)
        self.assertIn('Verdict: CHANGES REQUIRED.', self.text)

    def test_only_the_last_next_step_survives_unless_an_earlier_one_is_still_open(self):
        self.assertIn('Closure: write the ADR for the queue.', self.text)
        self.assertNotIn('Phase 2 must wire', self.text)
        self.assertIn('Q3 is still open', self.text)

    def test_traceability_names_each_requirements_tests_verbatim(self):
        self.assertIn('- R1: `modules/store/tests/store.rs`: `r1_stores_a_file`, `r1_keeps_the_bytes`\n', self.text)
        self.assertIn('- R2: `modules/store/tests/store.rs`: `r2_refuses_a_large_file`; '
                      '`modules/store/tests/limit.rs`: `r2_stops_at_the_limit`\n', self.text)
        self.assertIn('R3: no test name — (end-to-end run) (L', self.text)
        self.assertNotIn('`tests/store.rs`', self.text, 'a short path written in full elsewhere goes')
        self.assertNotIn('| R1 |', self.text)

    def test_a_test_of_a_shared_row_goes_to_the_requirement_its_name_starts_with(self):
        self.assertIn('- R5: `modules/store/tests/pair.rs`: `r5_own_test`, `shared_case`\n', self.text)
        self.assertIn('- R6: `modules/store/tests/pair.rs`: `r6_own_test`, `shared_case`\n', self.text)

    def test_a_long_list_of_tests_ends_with_a_count_and_where_it_is_whole(self):
        row = next(n for n, line in enumerate(LOG.splitlines(), 1) if line.startswith('| R4 |'))
        line = next(line for line in self.text.splitlines() if line.startswith('- R4: '))
        self.assertTrue(line.startswith('- R4: `modules/store/tests/many.rs`: `r4_case_one`, `r4_case_two`'), line)
        self.assertTrue(line.endswith('`r4_case_six` … +1 more, all at L{}'.format(row)), line)
        small, _ = body(LOG, {'budget': {'ratio': 0.01, 'bytes': 100}})
        line = next(line for line in small.splitlines() if line.startswith('- R4: '))
        self.assertTrue(line.endswith('… +5 more, all at L{}'.format(row)), line)

    def test_values_survive_when_the_prose_around_them_is_cut(self):
        small, _ = body(LOG, {'budget': {'ratio': 0.01, 'bytes': 100}})
        line = next(line for line in small.splitlines() if 'streams the body' in line)
        for value in ('`MAX_BODY`', '64 KiB', '120 s', '`STORE_TIMEOUT`'):
            self.assertIn(value, line)
        self.assertNotIn('great deal of further prose', line)
        self.assertIn(' … ', line)

    def test_fixed_findings_collapse_to_one_line_each(self):
        line = next(line for line in self.text.splitlines() if line.startswith('1. B1 (R2)'))
        self.assertTrue(line.startswith('1. B1 (R2): the size check ran after reading the whole body.'))
        self.assertLessEqual(len(line), 240)
        self.assertTrue(line.endswith('…'))
        self.assertIn('2. m1: renamed `put_all` to `put_many`.', self.text)

    def test_paths_and_identifiers_survive_narrative(self):
        self.assertIn('Worktree: `/work/feat-1`', self.text)
        self.assertIn('The queue lives in `modules/queue/src/lib.rs`.', self.text)
        self.assertNotIn('surprising', self.text)

    def test_narrative_repetition_command_output_and_long_code_are_dropped(self):
        self.assertNotIn('long afternoon', self.text)
        self.assertNotIn('running 3 tests', self.text)
        self.assertNotIn('```', self.text)
        self.assertEqual(self.text.count('because a refusal must carry its reason'), 1)

    def test_a_marker_inside_a_code_name_is_no_marker(self):
        self.assertNotIn('open_files', self.text)

    def test_markers_from_the_configuration_extend_the_defaults(self):
        extra, _ = body(LOG, {'markers': {'decision': [r'\bcounter\b']}})
        self.assertIn('open_files', extra)
        with self.assertRaises(ValueError):
            self.configure({'markers': {'decision': ['(']}})

    def configure(self, value):
        with tempfile.TemporaryDirectory(prefix='harness-digest-') as temp:
            (Path(temp) / '.agents').mkdir()
            (Path(temp) / '.agents/agentic.json').write_text(json.dumps({'context_digest': value}))
            return digest.config(temp)

    def test_the_configuration_is_validated_and_off_when_absent(self):
        self.assertFalse(digest.config(Path('/nonexistent'))['enabled'])
        self.assertTrue(self.configure({})['enabled'])
        for wrong in ({'unknown': 1}, {'budget': {'ratio': 2}}, {'files': []}, {'enabled': 'yes'},
                      {'summariser': {'kind': 'command'}}, {'summariser': {'kind': 'llm'}}):
            with self.assertRaises(ValueError, msg=wrong):
                self.configure(wrong)

    def test_a_long_log_fits_its_budget(self):
        text = LOG.replace('## Phase 2', NARRATIVE * 600 + '## Phase 2')
        document, notes = body(text)
        self.assertEqual(notes, [])
        self.assertLessEqual(len(document.encode()), digest.budget_of(len(text.encode()), CONFIG['budget']))
        self.assertLess(len(document.encode()) * 6, len(text.encode()))

    def test_no_kept_line_is_dropped_to_meet_a_budget_it_goes_over_and_says_so(self):
        document, notes = body(LOG, {'budget': {'ratio': 0.01, 'bytes': 100}})
        self.assertIn('Over budget: every line left matches a keep rule.', document)
        self.assertTrue(any(note.startswith('over budget') for note in notes))
        self.assertIn('because a refusal must carry its reason', document)

    def test_rendering_is_deterministic(self):
        self.assertEqual(body(LOG)[0], body(LOG)[0])


class Project(RepositoryTest):
    def setUp(self):
        super().setUp()
        self.write('.agents/agentic.json', json.dumps({'context_digest': CONFIG}))
        self.write('progress/impl_sample.md', LOG)

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')


class FreshnessTests(Project):
    def test_a_refresh_rewrites_only_what_changed_and_is_byte_identical(self):
        cfg = digest.config(self.root)
        self.assertEqual(digest.refresh(self.root, cfg)[0][1], 'written')
        target = self.root / 'progress/digest/impl_sample.md'
        first = target.read_bytes()
        self.assertEqual(digest.refresh(self.root, cfg)[0][1], 'fresh')
        target.unlink()
        digest.refresh(self.root, cfg)
        self.assertEqual(target.read_bytes(), first)

    def test_a_changed_source_or_configuration_makes_the_digest_stale(self):
        cfg = digest.config(self.root)
        digest.refresh(self.root, cfg)
        self.assertEqual(digest.fresh(self.root, 'progress/impl_sample.md'), 'progress/digest/impl_sample.md')
        self.write('progress/impl_sample.md', LOG + '\n- One more note.\n')
        self.assertEqual(digest.state(self.root, 'progress/impl_sample.md')[0], 'stale')
        self.assertIsNone(digest.fresh(self.root, 'progress/impl_sample.md'))
        self.assertEqual(digest.refresh(self.root, cfg, check=True)[0][1], 'stale')
        self.assertEqual(digest.refresh(self.root, cfg)[0][1], 'written')
        cfg['budget'] = {'ratio': 0.2, 'bytes': 9000}
        self.assertEqual(digest.refresh(self.root, cfg)[0][1], 'written')

    def test_a_failing_or_slow_summariser_command_falls_back_to_the_deterministic_digest(self):
        shutil.copytree(str(ROOT / '.agents/prompts'), str(self.root / '.agents/prompts'))
        echo = ("import sys; text = sys.stdin.read(); prompt = open(sys.argv[1]).read();"
                "print('# From the command', len(text) > 0, '## Keep' in prompt)")
        cases = [([sys.executable, '-c', 'import sys; sys.exit(3)'], 'exit 3', 'deterministic'),
                 ([sys.executable, '-c', 'import time; time.sleep(5)'], 'timed out', 'deterministic'),
                 ([sys.executable, '-c', echo, '{prompt_file}'], None, 'command')]
        for command, problem, generator in cases:
            cfg = dict(CONFIG, summariser={'kind': 'command', 'command': command, 'timeout_seconds': 0.5})
            document, notes = digest.render('progress/impl_sample.md', LOG.encode(), cfg, self.root)
            self.assertIn('generator={} '.format(generator), document.splitlines()[0])
            if problem:
                self.assertIn(problem, notes[0])
                self.assertIn('used the deterministic digest', notes[0])
                self.assertIn('because a refusal must carry its reason', document)
            else:
                self.assertIn('# From the command True True', document)

    def test_the_command_line_digests_any_file(self):
        out = self.root / 'out.md'
        result = self.command(sys.executable, ROOT / '.agents/lib/digest.py', '--source', self.root / 'progress/impl_sample.md',
                              '--out', out)
        self.assertIn('bytes', result.stderr)
        self.assertIn('because a refusal must carry its reason', out.read_text())
        self.assertEqual(self.command(sys.executable, ROOT / '.agents/lib/digest.py', 'refresh', '--root', self.root,
                                      '--all', '--check', ok=False).returncode, 1)
        self.command(sys.executable, ROOT / '.agents/lib/digest.py', 'refresh', '--root', self.root, '--all')
        self.command(sys.executable, ROOT / '.agents/lib/digest.py', 'refresh', '--root', self.root, '--all', '--check')

    def test_the_end_of_a_run_never_fails_and_speaks_only_when_needed(self):
        self.assertEqual(digest.run_end(self.root), 0)
        self.assertTrue((self.root / 'progress/digest/impl_sample.md').is_file())
        quiet = self.command(sys.executable, ROOT / '.agents/lib/digest.py', 'run-end', '--root', self.root)
        self.assertEqual((quiet.stdout, quiet.stderr), ('', ''))
        self.write('.agents/agentic.json', '{broken')
        broken = self.command(sys.executable, ROOT / '.agents/lib/digest.py', 'run-end', '--root', self.root)
        self.assertEqual(broken.stdout, '')
        self.assertEqual(len(broken.stderr.strip().splitlines()), 1)


if __name__ == '__main__':
    unittest.main()
