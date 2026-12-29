"""The page of the module `pace` (docs/check-plan.md), checked against the code: its example is a plan that works, its
members, commands, options, variables, limits and messages are those of the code, and no member of the code is missing."""
import json
import re
import unittest
import unittest.mock

from test_check_pace import LIB, PaceTest, ROOT, job
from test_install_texts import FENCE, calls, documented_options, flat, known_commands, section, source

import check_groups  # noqa: E402
import check_pace  # noqa: E402
import check_plan  # noqa: E402
import check_resources  # noqa: E402
import optional  # noqa: E402
import quality  # noqa: E402

PAGE = 'docs/check-plan.md'
READS = ('check_run.py', 'check_inputs.py', 'check_plan.py', 'check_pace.py', 'check_work.py', 'quality.py', 'continuous.py')
# What the page quotes, and how the code writes it when the words differ.
PRINTED = (('[FAIL] check plan: <check>: <reason>', '[FAIL] check plan: {}'),
           ('[SKIP] <check>: not run, the light stage failed', '[SKIP] {}: not run, the light stage failed'),
           ('not run, it needs <other>', 'not run, it needs {}'))
# Variables that the code writes in two pieces, or that belong to another tool.
SETTINGS = {'HARNESS_CHECK_CORES': "setting('CHECK_CORES'", 'HARNESS_CHECK_RSS_MIB': "setting('CHECK_RSS_MIB'"}


def read(name):
    return (ROOT / name).read_text(encoding='utf-8')


def rows(text):
    """[cells] of each row of the tables of a text, without their headings."""
    lines = [line for line in text.splitlines() if line.startswith('|')]
    cells = [[cell.strip() for cell in line.strip('|').split('|')] for line in lines]
    return [row for place, row in enumerate(cells)
            if not set(row[0]) <= set('-') and not (place + 1 < len(cells) and set(cells[place + 1][0]) == {'-'})]


def members_read():
    """Every member of a check that the code reads."""
    code = '\n'.join((LIB / name).read_text(encoding='utf-8') for name in READS)
    return set(re.findall(r"\bcheck(?:\.get\(|\[)'(\w+)'", code)) | {member for member, _valid, _kind in check_plan.KINDS}


class PageTest(PaceTest):
    def setUp(self):
        super().setUp()
        self.text = read(PAGE)
        self.flat = flat(self.text)
        blocks = re.findall(r'^```json\n(.*?)^```', self.text, re.M | re.S)
        self.assertEqual(len(blocks), 1, 'one complete example')
        self.example = json.loads(blocks[0])
        self.members = {row[0].strip('`'): row[1:] for row in rows(section(self.text, 'Turn it on'))}

    def says(self, words):
        """Fail with a short message, not the whole page."""
        self.assertTrue(words in self.flat, 'the page does not say {!r}'.format(words))


class ExampleTests(PageTest):
    def plan(self, run, checks=None, **options):
        found = check_plan.plan(checks or self.declared(), {}, 4, 3072, run, **options)
        return {item.name: item for item in found.items}

    def declared(self):
        self.save_manifest(self.root, self.example)
        return quality.declared_checks(self.root, split=True)

    def test_r1_the_example_turns_the_plan_on_and_is_one_that_works(self):
        self.declared()
        self.assertEqual(optional.settings_on(self.root, 'pace'), ['check_plan.enabled'])
        self.assertIsNone(quality.refused_plan(self.root))
        full = self.plan('full')
        self.assertEqual(sorted(name for name, item in full.items() if item.heavy),
                         ['api-tests', 'browser', 'web-tests 1/3', 'web-tests 2/3', 'web-tests 3/3'])
        self.assertIn('--shard=2/3', full['web-tests 2/3'].check['command'])
        self.assertEqual(set(self.plan('delivery')), set(full) - {'browser'})

    def test_r1_it_uses_each_member_that_the_plan_adds(self):
        used = {member for check in self.example['quality_checks'] for member in check}
        self.assertLessEqual({member for member, _valid, _kind in check_plan.KINDS}, used)
        self.assertLessEqual(used - {'id', 'command'}, set(self.members))

    def test_r1_the_end_of_a_phase_runs_what_the_page_says(self):
        said = re.search(r'In the example, the end of a phase runs ([^.]+)\.', self.flat).group(1)
        self.assertEqual(sorted(re.findall(r'`([^`]+)`', said)), sorted(self.plan('phase')))

    def test_r13_what_a_light_check_with_paths_needs_must_be_in_a_phase_too(self):
        self.says('must be in a phase too: give it `paths`, as `web-install` has, or add `phase` to its `when`')
        checks = self.declared()
        need = next(check for check in checks if check['id'] == 'web-install')
        del need['paths']
        with self.assertRaisesRegex(ValueError, 'web-types: it needs web-install, which is not part of the end of a phase'):
            self.plan('phase', checks)
        need['when'] = ['phase', 'delivery']
        self.assertIn('web-install', self.plan('phase', checks))

    def test_r1_the_group_that_it_runs_is_in_the_example(self):
        for name in re.findall(r'--group ([a-z]+)', self.text):
            self.assertTrue(self.plan('delivery', group=name), name)


class CodeTests(PageTest):
    def test_r1_the_page_belongs_to_the_module_and_is_short(self):
        self.assertEqual(optional.owner(PAGE), 'pace')
        self.assertLess(len(self.text.encode()), 8000)

    def test_r1_it_has_every_member_that_the_code_reads_and_no_other(self):
        self.assertEqual(set(self.members), members_read() - {'id', 'command'})
        self.says('Only `id` and `command` are obligatory')

    def test_r1_the_plan_adds_the_first_six_and_the_other_page_explains_the_rest(self):
        added = [member for member, _valid, _kind in check_plan.KINDS if member not in ('command', 'required', 'cache', 'timeout_seconds')]
        self.assertEqual(sorted(list(self.members)[:6]), sorted(added))
        self.says('adds the first six members')
        self.says('explains the last seven')
        rest, other = list(self.members)[6:], read('docs/quality-checks.md')
        self.assertEqual((len(added), len(rest)), (6, 7))
        self.assertEqual([member for member in rest if not re.search(r'`"?{}\b|"{}"'.format(member, member), other)], [])
        for member in added:
            self.assertIn('`{}`'.format(member), section(other.replace('\n### ', '\n## '), 'A plan for the checks'))

    def test_r13_the_values_it_gives_are_those_that_the_code_takes(self):
        def refused(member, value):
            check = {'id': 'a', 'command': ['tool', '{part}'], member: value}
            try:
                check_plan.validate([check])
            except ValueError as error:
                return str(error)
        for member in ('cores', 'parts'):
            least, most = map(int, re.search(r'from (\d+) to (\d+)', self.members[member][0]).groups())
            self.assertEqual([refused(member, value) for value in (least, most)], [None, None], member)
            for value in (least - 1, most + 1):
                self.assertIn('`{}` must be'.format(member), refused(member, value) or '', value)
        self.assertEqual(self.members['when'], [', '.join('`{}`'.format(stage) for stage in quality.STAGES), '`["delivery"]`'])
        self.assertEqual(quality.stages_of({}), ['delivery'])
        self.assertEqual([check_plan.is_heavy(check) for check in ({}, {'stack': 's'}, {'when': ['full']},
                                                                   {'when': ['delivery', 'full']})], [False, True, True, False])

    def test_r1_every_command_and_option_it_names_exists(self):
        commands, options = known_commands(), documented_options()
        named = calls(self.text)
        self.assertEqual({name for name, _given in named}, {'on-edit', 'phase-checks'})
        for name, given in named:
            self.assertIn(name, commands)
            self.assertLessEqual(set(given), options.get(name, set()), name)
        usage = re.search(r'Usage: \./check\.sh (.*)', read('check.sh')).group(1)
        given = set(re.findall(r'(?<![\w-])--[a-z]+(?=[` ])', FENCE.sub('', self.text)))
        self.assertTrue({'--group', '--full', '--fresh', '--quiet'} <= given, given)
        self.assertLessEqual(given - {'--changed'}, set(re.findall(r'--[a-z-]+', usage)))

    def test_r1_every_variable_and_message_it_names_is_in_the_code(self):
        code = source()
        named = set(re.findall(r'HARNESS_[A-Z_]+', self.text))
        self.assertTrue({'HARNESS_CHECK_SERIAL', check_pace.SHARE} | set(SETTINGS) <= named, named)
        for name in named:
            self.assertIn(SETTINGS.get(name, "'{}'".format(name)), code, name)
        for said, printed in PRINTED:
            self.says(said)
            self.assertIn(printed, code)
        self.assertIn(check_pace.TIMES, self.text)

    def test_r1_the_limits_it_gives_are_those_of_the_code(self):
        self.says('for {} seconds, it is stopped with exit 125'.format(check_resources.BUSY))
        self.says('the stacks, which have {} seconds'.format(check_groups.STACKS_GRACE))
        self.says('half the cores, four at most, and a quarter of the memory, 3072 MiB at most')
        with unittest.mock.patch.object(check_resources.os, 'cpu_count', return_value=64), \
                unittest.mock.patch.object(check_resources.os, 'sysconf', return_value=1024 * 1024), \
                unittest.mock.patch.dict(check_resources.os.environ):
            for name in SETTINGS:
                check_resources.os.environ.pop(name, None)
            self.assertEqual(check_resources.budgets(), (3072, 4))

    def test_r1_the_line_of_totals_is_the_one_that_a_run_prints(self):
        line = next(block for block in FENCE.findall(self.text) if block.startswith('[INFO]')).strip()
        pattern = re.sub(r'\b[A-E] s\b', lambda _match: r'\d+\.\d s', re.escape(line).replace(r'\ ', ' '))
        code, out = self.go(job('light'), job('heavy', heavy=True), HARNESS_CHECK_WAITED='0.0')
        self.assertEqual(code, 0, out)
        self.assertRegex(out, '(?m)^{}$'.format(pattern))


class OtherTextTests(unittest.TestCase):
    def test_r1_the_other_pages_send_to_this_one(self):
        for name in ('README.md', '.agents/INSTALL.md', 'docs/quality-checks.md', 'docs/framework-map.md'):
            self.assertRegex(flat(read(name)), r'declares `check_plan`[^.]*`{}`|`{}`[^.]*declares `check_plan`'.format(PAGE, PAGE), name)

    def test_r1_export_carries_the_page(self):
        script = read('.agents/bootstrap.sh')
        self.assertRegex(script, r'for rel in [^\n]* {} '.format(re.escape(PAGE)))


if __name__ == '__main__':
    unittest.main()
