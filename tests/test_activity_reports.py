"""The results of the tests in the activity log (.agents/lib/test_reports.py): what the report of each tool leaves in it."""
import contextlib
import io
import json
import os
import shutil
import sys
import time
from unittest import main, mock

from m1_support import ROOT, RepositoryTest

sys.path.insert(0, str(ROOT / '.agents/lib'))

import events  # noqa: E402
import telemetry  # noqa: E402
import test_reports  # noqa: E402

LOG, SECOND = '.git/smff/tests.jsonl', 10 ** 9
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n'
CASE = '<testsuite name="{}"><testcase name="{}" time="{}"/></testsuite>'
# The first three were written by the tool itself (pytest 8.4.0, node 26.15.0, bun 1.4.5) and then shortened; the rest
# have the form in the documents of each one. {root} is the project; `secret` is only where nothing may be kept.
SAMPLES = {
    # The test whose teardown fails too has a second entry: it is one test.
    'pytest': '''<testsuites name="pytest tests"><testsuite name="pytest" errors="1" failures="2" skipped="1" tests="5"
time="0.074" timestamp="2026-12-21T20:09:37.985915+01:00" hostname="secret.local"><testcase classname="tests.test_a"
name="test_param[a b]" time="0.023" /><testcase classname="tests.test_a" name="test_bad" time="0.000"><failure
message="AssertionError: secret&#10;assert 1 == 2">&gt; assert 1 == 2, 'secret'</failure></testcase><testcase
classname="tests.test_a" name="test_skip" time="0.000"><skipped type="pytest.skip" message="secret">{root}/tests/test_a.py:5:
secret</skipped></testcase><testcase classname="tests.test_a" name="test_teardown" time="0.001"><failure message="secret">s
</failure></testcase><testcase classname="tests.test_a" name="test_teardown" time="0.000"><error message="secret">s</error>
</testcase><testcase classname="tests.test_a.TestC" name="test_in" time="0.001" /></testsuite></testsuites>''',
    # The tests outside a `describe` are in no suite: they get the name of the file.
    'node': '''<testsuites>
<testcase name="alone" time="0.001612" classname="test" file="/secret/a.test.mjs"/>
<testcase name="bad alone" time="0.000736" classname="test" file="/secret/a.test.mjs" failure="secret"><failure
type="testCodeFailure" message="secret">secret</failure></testcase>
<testsuite name="math" time="0.000530" disabled="0" errors="0" tests="2" failures="0" skipped="0" hostname="secret.local">
<testcase name="adds" time="0.000052" classname="math" file="/secret/a.test.mjs"/>
<testsuite name="deep" time="0.000085" tests="1" hostname="secret.local"><testcase name="inner" time="0.000034"
classname="math.deep" file="/secret/a.test.mjs"/></testsuite></testsuite><!-- tests 4 --></testsuites>''',
    'bun': '''<testsuites name="bun test" tests="3" assertions="1" failures="1" skipped="1" time="0.112887">
<testsuite name="b.test.ts" file="b.test.ts" tests="3" failures="1" skipped="1" time="0.061726" hostname="secret.local">
<testcase name="bad" classname="" time="0.004824" file="b.test.ts" line="2"><failure type="AssertionError"
message="secret">secret</failure></testcase><testcase name="todo" classname="" time="0"><skipped
message="secret"/></testcase><testsuite name="math" tests="1" time="0"><testcase name="inner" classname="deep &gt; math"
time="0.02012"/></testsuite></testsuite></testsuites>''',
    # A suite without a time; a test that passed at the second try passed.
    'nextest': '''<testsuites name="nextest-run" tests="3" failures="1" errors="0" uuid="x" time="0.500">
<testsuite name="shop::orders" tests="3" disabled="0" errors="0" failures="1"><testcase name="totals::adds"
classname="shop::orders" time="0.250"><flakyFailure time="0.2" type="secret">secret</flakyFailure></testcase>
<testcase name="totals::rounds" classname="shop::orders" time="0.125"><failure type="test failure with exit code 101"
message="secret">secret</failure><rerunFailure>secret</rerunFailure><system-out>secret</system-out></testcase>
<testcase name="stock::empty" classname="shop::orders" time="0.375"/></testsuite></testsuites>''',
    'surefire': '''<testsuite xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="3.0.2"
name="com.example.OrderTest" time="1,234.5" tests="2" errors="1" skipped="0" failures="0"><properties><property
name="user.home" value="/home/secret"/></properties>
<testcase name="total" classname="com.example.OrderTest" time="1,200.25"/><testcase name="rate"
classname="com.example.OrderTest" time="0.5"><error type="secret"><![CDATA[<!DOCTYPE html>secret]]></error>
<system-err>secret</system-err></testcase></testsuite>''',
    'googletest': '''<testsuites tests="2" failures="0" disabled="1" errors="0" time="0.02" name="AllTests"><testsuite
name="Orders" tests="2" failures="0" disabled="1" time="0.02"><testcase name="Adds" file="/secret/a.cc" status="run"
result="completed" time="0.01" classname="Orders" /><testcase name="DISABLED_Later" status="notrun" result="suppressed"
time="0." classname="Orders" /></testsuite></testsuites>''',
    # Its suites hold others, and their names are paths.
    'phpunit': '''<testsuites><testsuite name="{root}/phpunit.xml" tests="2" time="0.75"><testsuite name="Unit" tests="2"
time="0.75"><testsuite name="App\\OrderTest" file="{root}/tests/OrderTest.php" tests="2" time="0.75"><testcase
name="testTotal" class="App\\OrderTest" classname="App.OrderTest" file="{root}/tests/OrderTest.php" time="0.5"/><testcase
name="testRate" classname="App.OrderTest" time="0.25"><warning>secret</warning></testcase></testsuite></testsuite>
</testsuite></testsuites>'''}
FIELDS = ('suite', 'tests', 'failed', 'skipped', 'seconds', 'slowest', 'failures')
FOUND = {
    'pytest': [('pytest', 5, 2, 1, 0.074, [['tests.test_a::test_param[a b]', 0.023], ['tests.test_a.TestC::test_in', 0.001],
                                           ['tests.test_a::test_teardown', 0.001], ['tests.test_a::test_bad', 0]],
                ['tests.test_a::test_bad', 'tests.test_a::test_teardown'])],
    'node': [('node', 2, 1, 0, 0.002, [['test::alone', 0.002], ['test::bad alone', 0.001]], ['test::bad alone']),
             ('math', 2, 0, 0, 0.001, [['adds', 0], ['math.deep::inner', 0]], [])],
    'bun': [('b.test.ts', 3, 1, 1, 0.062, [['deep > math::inner', 0.02], ['bad', 0.005]], ['bad'])],
    'nextest': [('shop::orders', 3, 1, 0, 0.75, [['stock::empty', 0.375], ['totals::adds', 0.25], ['totals::rounds', 0.125]],
                 ['totals::rounds'])],
    'surefire': [('com.example.OrderTest', 2, 1, 0, 1234.5, [['total', 1200.25], ['rate', 0.5]], ['rate'])],
    'googletest': [('Orders', 2, 0, 1, 0.02, [['Adds', 0.01]], [])],
    'phpunit': [('phpunit.xml', 2, 0, 0, 0.75, [['App.OrderTest::testTotal', 0.5], ['App.OrderTest::testRate', 0.25]], [])]}


class ReportTest(RepositoryTest):
    """A small repository whose reports are in `out/`, which git ignores, and a run that has just started."""

    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.env.update(GIT_CONFIG_GLOBAL='/dev/null', **{
            'GIT_{}_{}'.format(who, what): 't@example.invalid'
            for who in ('AUTHOR', 'COMMITTER') for what in ('NAME', 'EMAIL')})
        self.since = time.time_ns() - 5 * SECOND
        self.env['GIT_COMMITTER_DATE'] = '@{} +0000'.format(self.since // SECOND - 60)
        self.write('src/a.txt', 'a\n')
        self.write('.gitignore', 'out/\n')
        self.declare('out/*.xml')
        self.git('init', '-q', '-b', 'main')
        self.commit('start')

    def git(self, *args):
        return self.command('git', *args).stdout.strip()

    def commit(self, message):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', message)

    def write(self, name, content, at=None):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        if at is not None:
            os.utime(str(path), ns=(at, at))
        return path

    def declare(self, *patterns, **more):
        self.write('.agents/agentic.json', json.dumps(dict(more, checks={'test_reports': list(patterns)})))

    def run_ends(self, root=None):
        """What the program says when the run ends, without its first words, and the lines that it adds to the log."""
        path, said = self.root / LOG, io.StringIO()
        path.unlink() if path.exists() else None
        with contextlib.redirect_stdout(said):
            self.assertEqual(test_reports.main(['--root', str(root or self.root), '--since', str(self.since)]), 0)
        said = said.getvalue()
        if said:
            self.assertRegex(said, r'\Atest reports: [^\n]+\n\Z')
        added = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return said[len('test reports: '):-1], added

    def suites(self):
        return [line['suite'] for line in self.run_ends()[1]]


class ContentTests(ReportTest):
    def test_r17_the_report_of_each_tool_gives_a_line_for_each_suite_with_its_counts_times_and_names(self):
        self.assertEqual(set(SAMPLES), set(FOUND))
        for tool, text in SAMPLES.items():
            path = self.write('out/{}.xml'.format(tool), HEAD + text.replace('{root}', str(self.root)))
            said, added = self.run_ends()
            self.assertEqual([tuple(line[field] for field in FIELDS) for line in added], FOUND[tool], tool)
            self.assertEqual(said, 'suites recorded: {}'.format(len(FOUND[tool])))
            for line in added:
                self.assertEqual(set(line), {'v', 'at', 'event', 'feature', 'agent', 'worktree', 'tree'} | set(FIELDS))
                self.assertEqual((line['event'], line['feature']), ('tests finished', None))
            path.unlink()

    def test_r12_r17_nothing_of_a_report_is_kept_but_the_names_and_no_name_says_where_the_project_or_the_person_is(self):
        home = os.path.expanduser('~')
        for number, text in enumerate(SAMPLES.values()):
            self.write('out/{}.xml'.format(number), HEAD + text.replace('{root}', str(self.root)))
        self.write('out/places.xml', '<testsuites><testsuite name="/opt/builder/app/a.test.js"><testcase classname="'
                   '/opt/builder/app/a.test.js" name="GET /api/users/1"/></testsuite><testsuite name="{0}/web/b.test.js">'
                   '<testcase name="reads {1}/clients/secret/c.txt twice"><failure/></testcase></testsuite></testsuites>'
                   .format(self.root, home))
        link = self.root.parent / (self.root.name + '-link')  # the project by another way, as a shell can name it
        link.symlink_to(self.root)
        self.addCleanup(link.unlink)
        self.write('out/link.xml', '<testsuite name="{0}"><testcase name="{0}/x.js in {1}"/></testsuite>'.format(link, home))
        lines = {line['suite']: line for line in self.run_ends(link)[1]}
        text = json.dumps(list(lines.values()))
        for private in ('secret', str(self.root), home, '/opt/builder', 'assert 1'):
            self.assertNotIn(private, text)
        self.assertEqual(lines['web/b.test.js']['failures'], ['reads c.txt twice'])
        self.assertEqual(lines['link']['tests'], 1)
        self.assertIn('a.test.js', lines)
        with mock.patch.dict(os.environ, {'HOME': '/'}):
            self.assertEqual(test_reports.Names('/p/a').test('/p/a/b.js, /p/ab.js of /p/a'), 'b.js, /p/ab.js of')

    def test_r12_r17_nothing_of_the_tests_is_sent(self):
        self.write('out/a.xml', CASE.format('a', 'b', 1))
        manifest = json.loads((self.root / '.agents/agentic.json').read_text())
        self.write('.agents/agentic.json', json.dumps(dict(manifest, telemetry={'posthog': {'host': 'http://127.0.0.1:9'}})))
        with mock.patch.dict(os.environ, {'POSTHOG_API_KEY': 'k', 'HARNESS_TELEMETRY_SYNC': '1', 'HARNESS_TELEMETRY': ''}), \
                mock.patch.object(telemetry, '_post') as post:
            self.assertEqual(self.suites(), ['a'])
            post.assert_not_called()
            events.emit(self.root, 'spec checked', {}, {})
            post.assert_called_once()

    def test_r17_the_lists_and_the_names_are_cut_to_what_the_log_accepts(self):
        long = ['x' * 300 + str(number) for number in range(2)]
        names = ['t{:02}'.format(number) for number in range(60)] + long + ['two&#10;lines and &#x202e;more', '']
        cases = ''.join('<testcase name="{}" time="{}"><failure/></testcase>'.format(name, number / 10)
                        for number, name in enumerate(names))
        self.write('out/a.xml', '<testsuite name="{}">{}</testsuite>'.format('s' * 5000, cases))
        (line,) = self.run_ends()[1]
        self.assertEqual((line['tests'], line['failed'], len(line['failures'])), (64, 64, 50))
        self.assertEqual([seconds for _, seconds in line['slowest']], [number / 10 for number in range(63, 53, -1)])
        slowest = [name for name, _ in line['slowest']]
        self.assertEqual(slowest[:2] + slowest[4:6], ['unnamed', 'two lines and more', 't59', 't58'])
        self.assertEqual([len(name) for name in slowest[2:4]], [200, 200])
        self.assertNotEqual(slowest[2], slowest[3], 'two names that only differ after the cut are two tests')
        self.assertEqual(line['failures'], sorted(line['failures']))
        self.assertTrue(all(map(events.KINDS['name'], slowest + line['failures'] + [line['suite']])))

    def test_r17_a_time_that_is_no_time_is_not_counted(self):
        times = ('nan', '-1', 'inf', '1e999', '9' * 5000, '0,5', '1_0', 'soon', '', '1e3', '2.5')
        cases = ''.join('<testcase name="{}" time="{}"/>'.format(number, text) for number, text in enumerate(times))
        self.write('out/a.xml', '<testsuite name="a" time="nan" tests="-3">{}</testsuite>'.format(cases))
        self.write('out/b.xml', '<testsuite name="b" time="-7" tests="1e99"><testcase name="none"/></testsuite>')
        found = {line['suite']: (line['tests'], line['seconds'], line['slowest']) for line in self.run_ends()[1]}
        self.assertEqual(found, {'a': (11, 1002.5, [['9', 1000], ['10', 2.5]]), 'b': (1, 0, [])})

    def test_r17_a_suite_is_one_line_though_it_is_in_several_reports_and_a_copy_of_a_report_adds_nothing(self):
        self.declare('out/**/*.xml', 'out/one/*.xml')
        one = self.write('out/one/junit.xml', CASE.format('pytest', 'a', 1))
        self.write('out/two/junit.xml', CASE.format('pytest', 'b', 2).replace('/></', '><failure/></testcase></'))
        shutil.copy2(str(one), str(self.root / 'out/copy.xml'))
        said, (line,) = self.run_ends()
        self.assertEqual((line['tests'], line['failed'], line['seconds'], line['slowest'], line['failures']),
                         (2, 1, 3, [['b', 2], ['a', 1]], ['b']))
        self.assertEqual(said, 'suites recorded: 1; left out: 1 the same as another')


if __name__ == '__main__':
    main()
