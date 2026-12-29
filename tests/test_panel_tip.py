"""Asking from the panel for the full verification of the last commit of a project (.agents/lib/panel_decide.py), with the real command
of a small project and a check that takes as long as the test wants."""
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import shutil
import time
from unittest import main, mock

from panel_decisions import DecideTest
from panel_support import NOON

import git_state  # noqa: E402
import panel_decide  # noqa: E402
import panel_run  # noqa: E402

CHECK = '''#!/bin/bash
echo "checked with $*"
ran={}
touch "$ran/checking"
while [ -e "$ran/hold" ]; do sleep 0.05; done
exit $(cat "$ran/code" 2>/dev/null || echo 0)
'''


class TipTest(DecideTest):
    def setUp(self):
        super().setUp()
        self.check_of(self.shop)

    def check_of(self, project):
        self.write('check.sh', CHECK.format(self.ran), project).chmod(0o755)
        self.commit('a check', folder=project)

    def tip(self, project=None):
        return self.get('/tip', project=project or self.shop)

    def asks(self, action='verify', project=None, **given):
        project = project or self.shop
        return self.act(action, project=str(project), **dict({'commit': self.tip(project)['commit']}, **given))

    def hold(self):
        (self.ran / 'hold').write_text('')
        self.addCleanup(self.free)

    def free(self):
        if (self.ran / 'hold').exists():
            (self.ran / 'hold').unlink()

    def result(self, project=None, after=None):
        """The result of the last commit, when there is one that is not `after`."""
        limit = time.time() + 40
        while True:
            said = self.tip(project)
            if said['result'] and said['result'] != after and not said['state']:
                return said['result']
            self.assertLess(time.time(), limit, said)
            time.sleep(0.05)

    def place(self, project=None):
        return git_state.verification_place(project or self.shop)


class AskTests(TipTest):
    def test_r12_a_commit_without_a_result_is_queued_and_its_result_is_shown_when_there_is_one(self):
        before = self.tip()
        head = self.git('rev-parse', 'HEAD', folder=self.shop)
        self.assertEqual({name: before[name] for name in ('project', 'why', 'commit', 'text', 'result', 'state')}, {
            'project': str(self.shop), 'why': None, 'commit': head, 'text': 'a check', 'result': None, 'state': None})
        self.nothing('unverified', 'verify-again', project=str(self.shop), commit=head)
        self.hold()
        said = self.asks()
        self.assertEqual(said['state'], 'pass', said)
        self.assertIn('[QUEUED] ' + head[:12], said['output'])
        self.until('checking')
        self.assertEqual((self.tip()['state'], self.tip()['result']), ('running', None), 'asked for is not verified')
        self.nothing('queued', 'verify', project=str(self.shop), commit=head)
        self.free()
        found = self.result()
        self.assertEqual(found['result'], 'pass')
        self.assertLess(abs(found['at'] - time.time()), 30)
        self.assertIn('checked with --full', Path(found['log']).read_text())

    def test_r12_a_commit_with_a_result_shows_it_and_only_a_repetition_is_offered(self):
        (self.ran / 'code').write_text('3')
        self.asks()
        first = self.result()
        self.assertEqual(first['result'], 'fail')
        self.nothing('verified', 'verify', project=str(self.shop), commit=self.tip()['commit'])
        time.sleep(1.1)  # the record says when by the second
        (self.ran / 'code').write_text('0')
        said = self.asks('verify-again')
        self.assertEqual(said['state'], 'pass', said)
        self.assertEqual(self.result(after=first)['result'], 'pass')
        self.assertIn('--fresh', Path(self.result()['log']).read_text())

    def test_r12_one_that_ends_while_it_is_read_is_not_taken_for_one_without_a_result(self):
        self.asks()
        result, seen = self.result(), []
        place = self.place()
        (place / 'queue.json').write_text(json.dumps([{'commit': self.tip()['commit'], 'root': str(self.shop)}]))
        (place / 'verified.json').rename(place / 'later')

        def ends(path, *_):  # what was read first is of before its end, and the rest of after it
            try:
                return real(path, *_)
            finally:
                if not seen:
                    (place / 'later').rename(place / 'verified.json')
                    (place / 'queue.json').write_text('[]')
                seen.append(path)
        real = panel_decide.load
        with mock.patch.object(panel_decide, 'load', ends):
            said = self.tip()
        self.assertEqual(len(seen), 2)
        self.assertTrue(said['result'] == result or said['state'], said)

    def test_r12_one_that_breaks_off_has_no_result_and_says_where_its_words_are(self):
        self.asks()
        self.result()
        self.assertIn('exit 0', Path(self.tip()['words']['verify']).read_text())
        self.commit('another', folder=self.shop)
        shutil.rmtree(str(self.place() / 'tree'))
        self.write('tree/ours.txt', 'not of a verification\n', self.place())
        self.asks()
        limit = time.time() + 40
        while self.tip()['state'] and time.time() < limit:
            time.sleep(0.05)
        said = self.tip()
        self.assertEqual((said['result'], said['state']), (None, None))
        self.assertIn('is not a verification tree', Path(said['words']['verify']).read_text())

    def test_r12_a_repetition_does_not_hold_the_turn_of_the_project(self):
        self.asks()
        first = self.result()
        time.sleep(1.1)  # the times of a result are in seconds
        self.features(self.human(), folder=self.shop)
        self.data()
        self.hold()
        began = time.time()
        self.assertEqual(self.asks('verify-again')['state'], 'pass')
        self.assertLess(time.time() - began, panel_run.BEGINS + 6)
        self.assertEqual((self.tip()['state'], self.tip()['result']), ('running', first), 'the result that there was is still the last')
        self.nothing('queued', 'verify-again', project=str(self.shop), commit=self.tip()['commit'])
        self.assertEqual(self.act('start', project=str(self.shop), feature='F-1')['state'], 'pass', 'another action has the turn meanwhile')
        time.sleep(1.1)
        self.free()
        self.assertEqual(self.result(after=first)['result'], 'pass')
        self.assertIn('[INFO] full verification of', (self.place() / 'repeat.log').read_text())

    def test_r19_a_repetition_that_cannot_begin_says_what_the_command_said(self):
        self.asks()
        self.result()
        (self.shop / 'check.sh').unlink()
        self.git('commit', '-qam', 'without it', folder=self.shop)
        self.write('.git/info/exclude', 'check.sh\n', self.shop)
        tip = self.tip()['commit']
        kept = self.place() / 'verified.json'
        said = json.loads(kept.read_text())
        kept.write_text(json.dumps({tip: list(said.values())[0]}))
        found = self.asks('verify-again')
        self.assertEqual(found['state'], 'fail')
        self.assertIn('no check.sh to run', found['output'])

    def test_r12_only_the_last_commit_of_the_main_line_is_verified(self):
        old = self.tip()['commit']
        code = self.confirm('verify', project=str(self.shop), commit=old)['code']
        self.write('more.txt', 'more', self.shop)
        self.commit('one more', folder=self.shop)
        self.nothing('tip', 'verify', project=str(self.shop), commit=old)
        self.accept(code)
        self.assertEqual(self.end(code)['why'], 'tip')
        self.assertFalse((self.place() / 'queue.json').exists())
        self.tip()
        for commit in (old, 'HEAD', '--drain', 'f' * 40):
            self.nothing('name', 'verify', project=str(self.shop), commit=commit)
        self.git('checkout', '-q', '-b', 'feat/other', folder=self.shop)
        self.write('more.txt', 'and more', self.shop)
        self.commit('in a branch', folder=self.shop)
        self.assertEqual(self.tip()['text'], 'one more')

    def test_r12_several_projects_are_queued_each_in_its_own(self):
        other = self.small('other', rendered=False)
        self.check_of(other)
        codes = [self.confirm('verify', project=str(one), commit=self.tip(one)['commit'])['code'] for one in (self.shop, other)]
        self.accept(*codes)
        self.assertEqual([self.end(code)['state'] for code in codes], ['pass', 'pass'])
        self.assertEqual([self.result(one)['result'] for one in (self.shop, other)], ['pass', 'pass'])

    def test_r8_what_is_open_stops_only_what_it_must(self):
        lock = self.place() / 'tree.lock'
        lock.parent.mkdir(parents=True, exist_ok=True)
        self.addCleanup(shutil.rmtree, str(self.place()), True)

        with open(str(lock), 'a') as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            self.assertEqual(self.tip()['state'], 'running')
            self.nothing('queued', 'verify', project=str(self.shop), commit=self.tip()['commit'])
            self.assertEqual(self.confirm('approve', **self.given())['open'], [])

    def test_r12_what_was_queued_and_nobody_verifies_can_be_asked_for(self):
        self.terminal(self.shop, 'verify', '--queue')
        place = self.place()
        self.assertEqual(self.tip()['state'], 'left')
        self.assertEqual(self.asks()['state'], 'pass')
        self.result()
        limit = time.time() + 20
        while json.loads((place / 'queue.json').read_text()):  # the commit leaves it after its result is written
            self.assertLess(time.time(), limit)
            time.sleep(0.05)


    def test_r12_what_has_its_result_is_neither_at_work_nor_in_the_queue(self):
        commit, place = self.tip()['commit'], self.place()

        def has(began):
            at = datetime.fromtimestamp(began, timezone.utc).isoformat(timespec='seconds')
            (place / 'verified.json').write_text(json.dumps({commit: {'result': 'pass', 'started': at, 'finished': at}}))
        self.terminal(self.shop, 'verify', '--queue')
        has(NOON)
        self.assertIsNone(self.tip()['state'], 'its end takes it out of the queue later')
        (place / 'verified.json').unlink()
        self.hold()
        self.asks()
        limit = time.time() + 40
        while self.tip()['state'] != 'running':
            self.assertLess(time.time(), limit)
            time.sleep(0.05)
        self.assertIsNone(self.tip()['result'])
        has(NOON)
        self.assertEqual(self.tip()['state'], 'running', 'that result is of one before')
        has(time.time())
        self.assertEqual((self.tip()['state'], self.tip()['result']['result']), (None, 'pass'), 'it ends after it writes it')


class WithoutTests(TipTest):
    def test_r12_a_project_without_factory_says_so(self):
        commit = self.tip()['commit']
        code = self.confirm('verify', project=str(self.shop), commit=commit)['code']
        (self.shop / '.agents/lib/verify.py').unlink()
        self.assertEqual((self.tip()['why'], self.tip()['commit']), ('factory', None))
        self.accept(code)
        self.assertEqual(self.end(code)['why'], 'factory')
        self.nothing('name', 'verify', project=str(self.shop), commit=commit)

    def test_r12_one_with_an_older_version_says_so_and_nothing_of_it_runs(self):
        commit = self.tip()['commit']
        for option in ('--start', '--fresh'):
            text = (self.shop / '.agents/lib/verify.py').read_text()
            code = self.confirm('verify', project=str(self.shop), commit=commit)['code']
            self.older('verify.py', "'{}'".format(option))
            self.assertEqual(self.tip()['why'], 'old', option)
            self.accept(code)
            self.assertEqual(self.end(code)['why'], 'old')
            (self.shop / '.agents/lib/verify.py').write_text(text)
            self.tip()
        self.assertFalse((self.place() / 'queue.json').exists())

    def test_r12_without_a_main_line_or_a_project_there_is_nothing_to_verify(self):
        bare = self.small('bare', git=False, rendered=False)
        self.assertEqual(self.tip(bare)['why'], 'main')
        (bare / '.agents/lib/verify.py').unlink()
        shutil.rmtree(str(bare / '.agents'))
        self.assertEqual(self.tip(bare)['why'], 'tool')
        self.get('/tip', 404, project='/etc')
        self.get('/tip', 404)

    def test_r12_the_data_says_whether_the_last_commit_has_a_result(self):
        def told():
            return next(one['checks'] for one in self.data() if one['root'] == str(self.shop))
        self.assertIs(told(), False)
        self.asks()
        self.result()
        self.assertIs(told(), True)
        (self.shop / '.agents/lib/verify.py').unlink()
        self.assertIsNone(told())


if __name__ == '__main__':
    main()
