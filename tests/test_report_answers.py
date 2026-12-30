"""The answers to the reports (.agents/lib/reports.py): who waits for one, who reads it later, and what an answer never does."""
import json
import fcntl
import os
import signal
import subprocess
import sys
import time
from unittest import main, mock

from panel_support import LIB, feature
from report_support import ReportTest

import panel_documents  # noqa: E402
import reports  # noqa: E402


class AnswerTest(ReportTest):
    def setUp(self):
        super().setUp()
        self.waiting = []
        self.addCleanup(self.rest)

    def rest(self):
        for process in self.waiting:
            process.kill()
            process.communicate()

    def begin(self, *words, order=None):
        env = {name: value for name, value in os.environ.items() if name != 'SMFF_ORDER'}
        process = subprocess.Popen([sys.executable, str(LIB / 'reports.py'), '--root=' + str(self.project), *words], stdin=subprocess.PIPE,
                                   env=dict(env, **{'SMFF_ORDER': order} if order else {}), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))  # a suite in the background ignores it
        self.waiting.append(process)
        return process

    def run_(self, *words, text=b'', order=None):
        process = self.begin(*words, order=order)
        said, errors = process.communicate(text, timeout=30)
        return process.returncode, said.decode(), errors.decode()

    def asks(self, *words, title='T'):
        """A command that waits: (its process, the identifier of its report)."""
        process = self.begin(str(self.text()), '--title', title, '--ask', 'Go on?', '--wait', *words)
        first, second = process.stdout.readline().decode(), process.stdout.readline().decode()
        number = os.path.basename(first.strip())[:-3]
        self.assertIn('waiting for the answer to ' + number, second)
        return process, number

    def ends(self, process, seconds=5):
        said, errors = process.communicate(timeout=seconds)
        return process.returncode, said.decode(), errors.decode()

    def shown(self):
        return panel_documents.reports(str(self.folder.parent), panel_documents.Notes())


class WaitTests(AnswerTest):
    def test_r18_who_waits_prints_the_answer_within_five_seconds_and_it_stays_beside_the_report(self):
        process, number = self.asks()
        text = '  Yes: `x` $(y) ñ\r\n\n--wait\x1b[31m'.encode()
        self.assertEqual(self.run_('--answer=' + number, text=text)[0], 0)
        code, said, errors = self.ends(process)
        self.assertEqual((code, said), (0, text.decode() + '\n'))
        self.assertIn('approves no spec', errors)
        path = self.folder / (number + '.answer.md')
        self.assertEqual((path.read_bytes(), path.stat().st_mode & 0o777), (text, 0o600))

    def test_r18_two_that_wait_get_each_its_own(self):
        (one, first), (other, second) = self.asks(), self.asks()
        self.run_('--answer=' + second, text=b'two')
        self.assertEqual(self.ends(other)[:2], (0, 'two\n'))
        self.assertIsNone(one.poll())
        self.run_('--answer=' + first, text=b'one')
        self.assertEqual(self.ends(one)[:2], (0, 'one\n'))

    def test_r18_when_nobody_answers_it_exits_3_and_says_how_to_read_it_later(self):
        process, number = self.asks('--minutes=0.01')
        code, said, errors = self.ends(process)
        self.assertEqual((code, said), (3, ''))
        self.assertIn('report --read-answer=' + number, errors)
        self.assertEqual(self.run_('--read-answer=' + number)[0], 3)
        self.assertEqual(self.run_('--answer=' + number, text=b'late')[0], 0)
        self.assertEqual(self.run_('--read-answer=' + number)[:2], (0, 'late\n'))

    def test_r18_it_waits_thirty_minutes_unless_it_is_told_another_time(self):
        for words, minutes in (([], 30), (['--minutes=2'], 2)):
            with mock.patch.object(reports, '_wait', return_value=0) as wait, mock.patch('builtins.print'):
                self.assertEqual(reports.main([str(self.text()), '--root=' + str(self.project), '--ask=Q', '--wait', *words]), 0)
            self.assertEqual(wait.call_args[0][2], minutes)

    def test_r18_an_answer_that_was_there_before_it_looks_is_taken(self):
        path = self.keep(ask='Go on?')
        reports.answer(self.project, path.stem, b'before')
        done = subprocess.run([sys.executable, '-c', 'import sys; sys.path.insert(0, {!r}); import reports; sys.exit(reports._wait({!r}, {!r}, 0.001))'.format(
            str(LIB), str(self.project), path.stem)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((done.returncode, done.stdout.splitlines()[-1]), (0, b'before'))

    def test_r18_without_its_report_or_with_an_answer_that_is_not_a_file_it_ends_at_once_with_why(self):
        for spoil in (lambda number: (self.folder / (number + '.md')).unlink(),
                      lambda number: (self.folder / (number + '.answer.md')).symlink_to('/etc/hosts')):
            process, number = self.asks()
            spoil(number)
            code, said, errors = self.ends(process)
            self.assertEqual((code, said), (1, ''))
            self.assertIn('[FAIL]', errors)
            self.assertIn(number, errors)
            self.assertNotIn('Traceback', errors)

    def test_r18_while_another_program_writes_a_report_it_goes_on(self):
        process, number = self.asks()
        handle = os.open(self.folder, os.O_RDONLY)
        fcntl.flock(handle, fcntl.LOCK_EX)
        time.sleep(2.5)
        self.assertIsNone(process.poll())
        os.close(handle)
        self.run_('--answer=' + number, text=b'yes')
        self.assertEqual(self.ends(process)[:2], (0, 'yes\n'))

    def test_r18_one_that_is_interrupted_says_how_to_read_it_later(self):
        process, number = self.asks()
        time.sleep(1)  # the report is there a moment before it waits
        process.send_signal(signal.SIGINT)
        code, _said, errors = self.ends(process)
        self.assertEqual((code, 'Traceback' in errors, '--read-answer=' + number in errors), (3, False, True))

    def test_r18_inside_an_order_it_leaves_the_report_and_does_not_wait(self):
        began = time.monotonic()
        code, said, errors = self.run_(str(self.text()), '--ask=Go on?', '--wait', order='o-1')
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual((code, len(self.kept()), said.count('\n')), (3, 1, 1))
        self.assertIn('by continuing it', errors)
        [one] = self.shown()
        self.assertEqual((one['order'], one['ask'], one['waits']), ('o-1', 'Go on?', False))


class KeptTests(AnswerTest):
    def test_r18_one_that_waits_stays_among_fifty_newer_ones_and_the_page_has_it(self):
        process, number = self.asks(title='waits')
        for each in range(55):
            self.keep(title='n{}'.format(each))
        self.assertIn(number + '.md', self.kept())
        self.assertEqual(len(self.kept()), 51)
        listed = self.shown()
        self.assertEqual((len(listed), listed[-1]['title'], listed[-1]['waits']), (51, 'waits', True))
        self.assertEqual([one['waits'] for one in listed[:-1]], [False] * 50)
        self.run_('--answer=' + number, text=b'yes')
        self.assertEqual(self.ends(process)[0], 0)
        self.assertEqual(len(self.shown()), 50, 'nobody waits now')
        self.keep()
        self.assertNotIn(number + '.md', self.kept())

    def test_r18_the_answer_goes_with_its_report_and_is_none_itself(self):
        path = self.keep(ask='Go on?')
        reports.answer(self.project, path.stem, b'---\ntitle: x\n---\nYes')
        [one] = self.shown()
        self.assertEqual((one['answered'], panel_documents.answer(one['path'])), (True, '---\ntitle: x\n---\nYes'))
        for _ in range(50):
            self.keep()
        self.assertEqual([name for name in self.kept() if name.startswith(path.stem)], [])
        self.assertEqual(len(self.kept()), 50)

    def test_r18_the_one_who_waits_and_is_killed_holds_nothing(self):
        process, _number = self.asks()
        self.assertTrue(self.shown()[0]['waits'])
        process.kill()
        process.wait()
        end = time.monotonic() + 5  # a `git` that it was starting has its handles too, for some milliseconds
        while self.shown()[0]['waits'] and time.monotonic() < end:
            time.sleep(0.01)
        self.assertFalse(self.shown()[0]['waits'])


class RefusedTests(AnswerTest):
    def refused_(self, why, number, text=b'yes', code=1, **more):
        before = {path: path.read_bytes() for path in self.folder.iterdir() if path.is_file()} if self.folder.exists() else {}
        done = self.run_('--answer=' + number, text=text, **more)
        self.assertEqual((done[0], done[1]), (code, ''), done)
        self.assertIn(why, done[2])
        self.assertEqual({path: path.read_bytes() for path in self.folder.iterdir() if path.is_file()} if self.folder.exists() else {}, before)

    def test_r18_a_report_without_a_question_or_that_is_not_there_has_no_answer(self):
        self.refused_('no report', '0000000000001-x')
        self.assertFalse(self.folder.exists(), 'and nothing is made')
        self.refused_('no question', self.keep('ask: this is text\n').stem)
        self.refused_('no question', self.keep('---\nask: this is text\n---\n', title='T').stem)
        self.write('0000000000009-x.md', 'text\nask: this is text\n---\nmore', self.folder)  # of another program, without a header
        self.refused_('no question', '0000000000009-x')
        outside = self.write('0000000000001-x.md', '---\nask: q\n---\n', self.root)
        for number in ('', '../0000000000001-x', str(outside)[:-3], '0000000000001-x.md', '0000000000001-x.answer', 'x'):
            self.refused_('is not the identifier', number)
        self.assertEqual(self.run_('--read-answer=../x')[0], 1)

    def test_r18_it_is_answered_once_by_the_person_and_with_a_text(self):
        number = self.keep(ask='Go on?').stem
        for text in (b'', b' \n', b'\xff'):
            self.refused_('answer', number, text)
        self.refused_('at most 512 KB', number, b'x' * (512 * 1024 + 1))
        self.refused_('only the person', number, order='o-1')
        self.assertEqual(self.run_('--answer=' + number, text=b'one')[0], 0)
        self.refused_('already has', number, b'two')

    def test_r18_a_link_is_neither_followed_nor_written_through(self):
        number = self.keep(ask='Go on?').stem
        there = self.write('there', 'mine', self.root)
        (self.folder / (number + '.answer.md')).symlink_to(there)
        self.refused_('already has', number)
        self.assertEqual(self.run_('--read-answer=' + number)[0], 1)
        self.assertEqual((there.read_text(), self.shown()[0]['answered']), ('mine', True))
        self.assertIsNone(panel_documents.answer(self.shown()[0]['path']))

    def test_r18_the_options_that_do_not_go_together_are_refused(self):
        text = str(self.text())
        for words in ([], [text, '--wait'], [text, '--ask= ', '--wait'], [text, '--ask=Q', '--minutes=3'], [text, '--answer=x'], ['--answer=x', '--ask=Q'],
                      ['--answer=x', '--read-answer=x'], *([text, '--ask=Q', '--wait', '--minutes=' + one] for one in ('0', '-1', 'nan', 'inf', '1441'))):
            self.assertEqual(self.run_(*words)[0], 2, words)
        self.assertEqual(self.kept(), [])

    def test_r18_it_is_kept_in_the_project_that_is_named(self):
        number, other = self.keep(ask='Go on?').stem, self.root / 'other'
        other.mkdir()
        self.assertEqual(self.run_('--answer=' + number, '--project=' + str(other), text=b'x')[0], 1)
        self.assertEqual(list(other.iterdir()), [])
        self.assertEqual(self.run_('--root=' + str(other), '--project=' + str(self.project), '--answer=' + number, text=b'x')[0], 0)


class ApprovesNothingTests(AnswerTest):
    def test_r18_an_answer_that_says_approved_changes_no_feature(self):
        self.features(feature(1, 'store', 'spec_ready'))
        before = (self.project / 'feature_list.json').read_bytes()
        process = self.begin(str(self.text()), '--feature=F-1', '--ask=Do you approve F-1?', '--wait')
        number = os.path.basename(process.stdout.readline().decode().strip())[:-3]
        self.run_('--answer=' + number, text=b'approved')
        self.assertIn('approves no spec', self.ends(process)[2])
        self.assertEqual((self.project / 'feature_list.json').read_bytes(), before)
        self.assertNotIn('spec_approval', json.loads(before)['features'][0])
        self.assertFalse((self.project / 'progress').exists())
        done = subprocess.run([sys.executable, str(LIB / 'workflow_cli.py'), '--root', str(self.project), 'transition', '--feature-id=F-1', '--target=in_progress'],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual((self.project / 'feature_list.json').read_bytes(), before)


if __name__ == '__main__':
    main()
