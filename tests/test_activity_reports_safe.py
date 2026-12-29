"""Which test reports are of a run, what is left out of the activity log, and what a hostile report cannot do
(.agents/lib/test_reports.py)."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest import main, mock

from m1_support import ROOT
from test_activity_reports import CASE, HEAD, LOG, SECOND, ReportTest

import test_reports  # noqa: E402


class RunTests(ReportTest):
    def test_r17_only_the_reports_written_after_the_run_started_are_of_the_run(self):
        self.since = now = time.time_ns() // SECOND * SECOND - 5 * SECOND + 700000000  # it started at x.7 s
        whole = now // SECOND * SECOND
        for name, at in (('old', now - 60 * SECOND), ('just before', now - 1), ('at once', now), ('after', now + 1),
                         # A file system that keeps whole seconds cannot say if this one came before or after x.7.
                         ('same second', whole), ('next second', whole + SECOND),
                         ('from the future', now + 3600 * SECOND)):
            self.write('out/{}.xml'.format(name), CASE.format(name, 'a', 1), at)
        # The build copies an old one, with its time, once the run has started.
        shutil.copy2(str(self.root / 'out/old.xml'), str(self.root / 'out/copied.xml'))
        said, added = self.run_ends()
        self.assertEqual(sorted(line['suite'] for line in added), ['after', 'next second'])
        self.assertEqual(said, 'suites recorded: 2; left out: 6 not of this run')

    def test_r10_a_log_that_another_program_holds_delays_the_checks_once_and_is_said(self):
        for number in range(4):
            self.write('out/{}.xml'.format(number), CASE.format('s{}'.format(number), 't', 1))
        self.write(LOG, '')
        with open(str(self.root / LOG), 'rb') as held, mock.patch.object(test_reports.activity, 'WAIT', 0.3):
            fcntl.flock(held, fcntl.LOCK_EX)
            began = time.monotonic()
            said = test_reports.record(self.root, self.since)
            self.assertLess(time.monotonic() - began, 1)
        self.assertEqual(said, 'suites recorded: 0; left out: 4 suites not written: the log is held or cannot be written')

    def test_r17_the_tree_is_that_of_the_commit_only_when_it_is_what_was_tested(self):
        def tree():
            (line,) = self.run_ends()[1]
            return line['tree']
        self.declare('out/*.xml', 'junit.xml')
        self.commit('another place')
        now = self.git('rev-parse', 'HEAD^{tree}')
        self.write('junit.xml', CASE.format('a', 'b', 1))
        self.assertEqual(tree(), now, 'the report that the run writes is no change')
        self.write('src/a.txt', 'changed\n')
        self.assertIsNone(tree(), 'a change that is not committed')
        self.git('checkout', '-q', 'src/a.txt')
        self.write('src/new.txt', 'new\n')
        self.assertIsNone(tree(), 'a file that git does not know')
        (self.root / 'src/new.txt').unlink()
        self.assertEqual(tree(), now)
        self.env['GIT_COMMITTER_DATE'] = '@{} +0000'.format(self.since // SECOND + 2)
        self.git('commit', '-q', '--allow-empty', '-m', 'while the tests ran')
        self.assertIsNone(tree(), 'nobody knows which of the two was tested')
        shutil.rmtree(str(self.root / '.git'))
        self.run_ends()
        (line,) = [json.loads(line) for line in (self.root / '.harness/tests.jsonl').read_text().splitlines()]
        self.assertEqual((line['suite'], line['tree']), ('a', None), 'without git')

    def test_r17_nothing_is_read_without_the_setting_or_with_the_log_off_and_a_bad_setting_is_said(self):
        self.write('out/a.xml', CASE.format('a', 'b', 1))
        for manifest in ({}, {'checks': None}, {'checks': {}}, {'checks': {'test_reports': []}},
                         {'checks': {'test_reports': ['out/*.xml']}, 'activity': {'enabled': False}}):
            self.write('.agents/agentic.json', json.dumps(manifest))
            self.assertEqual(self.run_ends(), ('', []), manifest)
        for value in ('out/*.xml', [1], [''], ['/etc/*.xml'], ['../*.xml'], ['out/../../*.xml'], {'a': 1}):
            self.write('.agents/agentic.json', json.dumps({'checks': {'test_reports': value}}))
            self.assertEqual(self.run_ends(), (
                'nothing read: checks.test_reports must be a list of paths inside the project', []), value)
        self.write('.agents/agentic.json', '{"checks": "test_reports"}')
        self.assertIn('nothing read', self.run_ends()[0])
        self.write('.agents/agentic.json', '{broken "test_reports"')
        self.assertEqual(self.run_ends(), ('nothing read: JSONDecodeError', []))
        self.declare('./out//*.xml', 'none/*.xml')
        self.assertEqual(self.suites(), ['a'])


class LeftOutTests(ReportTest):
    def test_r17_what_is_not_a_junit_report_is_counted_and_the_rest_is_read(self):
        for number, content in enumerate((
                '', 'text', '{"tests": 1}', '<html><testsuite name="x"><testcase name="y"/></testsuite></html>',
                '<assemblies><assembly name="a.dll"/></assemblies>', HEAD + CASE.format('cut', 'a', 1)[:-5],
                CASE.format('bad', '\x01', 1), CASE.format('two', 'a', 1) * 2, b'\xff\xfe<\0t\0', b'\0' * 1000,
                '<?xml version="1.0" encoding="utf-7"?>' + CASE.format('x', 'a', 1),
                '<?xml version="1.0" encoding="no-such-code"?>' + CASE.format('x', 'a', 1),
                '<?xml version="1.0" encoding="bz2"?>' + CASE.format('x', 'a', 1),
                b'<testsuite name="\xe9"><testcase name="a"/></testsuite>')):
            self.write('out/{}.xml'.format(number), content)
        self.write('out/none.xml', '<testsuites><testsuite name="nothing" tests="0"/></testsuites>')
        for name, code in (('utf-16', 'utf-16'), ('latin-1', 'iso-8859-1'), ('cp1252', 'windows-1252')):
            self.write('out/{}.xml'.format(name), ('<?xml version="1.0" encoding="{}"?>'.format(code) + CASE.format(
                'ñ ' + name, 'día', 1)).encode(name))
        said, added = self.run_ends()
        self.assertEqual(sorted(line['suite'] for line in added), ['ñ cp1252', 'ñ latin-1', 'ñ utf-16'])
        self.assertEqual({line['slowest'][0][0] for line in added}, {'día'})
        self.assertEqual(said, 'suites recorded: 3; left out: 14 not readable as JUnit')

    def test_r17_a_report_over_20_mb_is_not_read(self):
        with self.write('out/large.xml', '<testsuite name="large">').open('r+b') as large:
            large.truncate(test_reports.SIZE + 1)
        self.write('out/a.xml', CASE.format('a', 'b', 1))
        with mock.patch.object(test_reports, '_bytes', side_effect=test_reports._bytes) as read:
            said, added = self.run_ends()
        self.assertEqual([Path(call[0][0]).name for call in read.call_args_list], ['a.xml'])
        self.assertEqual(said, 'suites recorded: 1; left out: 1 over 20 MB')
        text = '<testsuite name="fits"><testcase name="a"/><system-out>{}</system-out></testsuite>'
        self.write('out/large.xml', text.format('x' * (test_reports.SIZE - len(text) + 2)))
        self.assertEqual(self.suites(), ['a', 'fits'], 'one of exactly 20 MB is')

    def test_r17_no_link_is_followed_and_what_is_not_a_file_is_not_opened(self):
        outside = self.root / 'outside'
        self.write('outside/junit.xml', CASE.format('outside', 'a', 1))
        self.declare('out/*.xml', 'out/*/junit.xml', 'out/**/deep.xml')
        self.write('out/a.xml', CASE.format('a', 'b', 1))
        (self.root / 'out/link.xml').symlink_to(outside / 'junit.xml')
        (self.root / 'out/folder').symlink_to(outside)
        (self.root / 'out/loop').symlink_to(self.root / 'out')
        os.mkfifo(str(self.root / 'out/pipe.xml'))  # to open it would wait for a writer
        (self.root / 'out/folder.xml').mkdir()
        said, added = self.run_ends()
        self.assertEqual([line['suite'] for line in added], ['a'])
        self.assertEqual(said, 'suites recorded: 1; left out: 4 not a plain file')

    def test_r17_a_double_star_goes_down_without_the_hidden_folders_nor_the_installed_packages(self):
        for name in ('a.xml', 'x/b.xml', 'x/y/c.xml', '.git/d.xml', 'node_modules/p/e.xml', '.reports/f.xml', 'x/.g.xml'):
            self.write('out/' + name, CASE.format(Path(name).stem, 't', 1))
        for patterns, found in ((['out/**/*.xml'], 'abc'), (['**/*.xml'], 'abc'), (['out/**'], 'abc'), (['**'], 'abc'),
                                (['**/y/*'], 'c'), (['out/*/*.xml'], 'b'), (['out/.reports/*.xml', '**/.g.xml'], 'f.g')):
            self.declare(*patterns)
            self.assertEqual(''.join(sorted(self.suites(), key=lambda name: name.strip('.'))), found, patterns)

    def test_r17_past_the_limits_the_suites_that_failed_and_the_slowest_stay_and_the_rest_is_counted(self):
        for number in range(8):
            self.write('out/{}.xml'.format(number), CASE.format('s{}'.format(number), 't', number).replace(
                '/></', '><failure/></testcase></' if number in (2, 7) else '/></'))
        with mock.patch.object(test_reports, 'SUITES', 3), mock.patch.object(test_reports, 'FILES', 7):
            said, added = self.run_ends()
        self.assertEqual([line['suite'] for line in added], ['s2', 's6', 's5'], 'the eighth file is not read')
        self.assertEqual(said, 'suites recorded: 3; left out: 1 past the first 7 files, 4 suites past the first 3')
        with mock.patch.object(test_reports, 'MOST', 6):
            self.assertEqual(self.run_ends()[0], 'suites recorded: 7; left out: 1 past the first 6 suites')
        for name in ('_matches', '_bytes'):  # a search, and a reading, that never end
            with mock.patch.object(test_reports, 'SECONDS', 0.2), mock.patch.object(
                    test_reports, name, side_effect=self.slow(getattr(test_reports, name))):
                began = time.monotonic()
                said = self.run_ends()[0]
                self.assertLess(time.monotonic() - began, 3)
            self.assertIn('left out: ', said)
            self.assertIn('0.2 s', said)

    def slow(self, real):
        def slower(*args):
            time.sleep(0.15)
            return real(*args)
        return slower


BOMB = ''.join('<!ENTITY {} "{}">'.format(name, '&{};'.format(before) * 10)
               for before, name in zip('abcdefghi', 'bcdefghij'))
SUITE = '<testsuite name="x"><testcase name="y"/></testsuite>'
# Each one is 20 MB at most; {canary} is a file, and {url} a server, that nobody may read.
HOSTILE = {
    'bomb': lambda: '<!DOCTYPE t [<!ENTITY a "lol">' + BOMB + ']>' + SUITE.replace('x', '&j;').replace('y', '&j;'),
    'long entity': lambda: '<!DOCTYPE t [<!ENTITY a "{}">]>'.format('x' * 100000) + SUITE.replace('y', '&a;' * 100000, 1),
    'file': lambda: '<!DOCTYPE t [<!ENTITY a SYSTEM "{canary}">]>' + SUITE.replace('/></', '>&a;</testcase></'),
    'server': lambda: '<!DOCTYPE testsuite SYSTEM "{url}">' + SUITE,
    'parameter': lambda: '<!DOCTYPE t [<!ENTITY % a SYSTEM "{url}"> %a;]>' + SUITE,
    'after a comment': lambda: '<!-- <testsuite --><!DOCTYPE t [<!ENTITY a "x">' + BOMB + ']>' + SUITE.replace('x', '&j;'),
    'no entity': lambda: SUITE.replace('y', '&nobody;'),
    'deep': lambda: '<testsuite name="x">' * 990000,
    'deep case': lambda: '<testsuite name="x"><testcase name="y">' + '<a>' * 6000000,
    'attributes': lambda: '<testsuite ' + ' '.join('a{}=""'.format(number) for number in range(1700000)) + '/>',
    'long attribute': lambda: SUITE.replace('x"', 'x' * 19000000 + '"'),
    'elements': lambda: '<testsuite>' + ''.join('<a{}/>'.format(number) for number in range(1800000)) + '</testsuite>',
    'suites': lambda: '<testsuites>' + ''.join(SUITE.replace('x', str(n)) for n in range(330000)) + '</testsuites>'}
# In Linux `ru_maxrss` begins with what the parent had, this test with the largest reports in its hands: `VmHWM` is of the child alone.
CHILD = '''import resource, sys, time
sys.path.insert(0, sys.argv[1])
import test_reports
began = time.monotonic()
test_reports.main(["--root", sys.argv[2], "--since", sys.argv[3]])
if sys.platform == "darwin":
    largest = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
else:
    largest = next(int(line.split()[1]) for line in open("/proc/self/status") if line.startswith("VmHWM:"))
print(time.monotonic() - began, largest)
'''


class HostileTests(ReportTest):
    def test_r17_no_report_expands_fetches_or_grows(self):
        import http.server
        import threading
        asked = []

        class Server(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append(self.path)

            def log_message(self, *args):
                pass
        server = http.server.HTTPServer(('127.0.0.1', 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        canary = self.write('canary.txt', 'canary')
        for name, make in HOSTILE.items():
            text = make().replace('{canary}', canary.as_uri()).replace(
                '{url}', 'http://127.0.0.1:{}/x.dtd'.format(server.server_address[1]))
            self.assertLessEqual(len(text), test_reports.SIZE, name)
            path = self.write('out/{}.xml'.format(name), text)
            command = [sys.executable, '-c', CHILD, str(ROOT / '.agents/lib'), str(self.root), str(self.since)]
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            said, measured = result.stdout.splitlines()
            seconds, kib = float(measured.split()[0]), int(measured.split()[1])
            self.assertEqual((said, result.stderr), (
                'test reports: suites recorded: 0; left out: 1 not readable as JUnit', ''), name)
            self.assertLess(seconds, 10, name)
            self.assertLess(kib, 200 * 1024, name)
            path.unlink()
        self.assertEqual(asked, [])
        self.assertFalse((self.root / LOG).exists())

    def test_r17_a_long_report_of_many_tests_is_read_whole(self):
        count, output = 100000, '<system-out>{}</system-out>'.format('x' * 3000000)
        cases = ''.join('<testcase name="t{0}" classname="c" time="0.{0}"/>'.format(number) for number in range(count))
        self.write('out/a.xml', '<testsuite name="long">{}{}</testsuite>'.format(output, cases))
        (line,) = self.run_ends()[1]
        self.assertEqual((line['tests'], line['slowest'][0]), (count, ['c::t99999', 1.0]))


if __name__ == '__main__':
    main()
