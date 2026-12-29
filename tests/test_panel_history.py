"""What the panel reads of git and of what the framework leaves beside it (.agents/lib/panel_git.py and panel_files.py):
commits, branches, merges and approvals; the activity log; the full verifications."""
import json
import os
import subprocess
import time
from unittest import main, mock

from panel_support import NOON, PanelTest, feature, panel_git, panel_read

import events  # noqa: E402
import git_state  # noqa: E402

LOG, TESTS = '.git/smff/activity.jsonl', '.git/smff/tests.jsonl'
RUN = {'v': 1, 'at': '2025-12-21T12:00:00Z', 'feature': None, 'agent': 'verify'}


def approval(letter, **more):
    return dict({'spec_digest': letter * 64, 'reviewer': 'Ana', 'evidence_ref': 'session 2025-12-20'}, **more)


class HistoryTests(PanelTest):
    def feature_branch(self, branch, message, *parts):
        """A branch from the main line with its commits, merged with a commit. Gives the time of its first one."""
        self.git('checkout', '-q', '-b', branch)
        first = self.clock + 120
        for part in parts:
            self.commit(part)
        self.git('checkout', '-q', '-')
        self.git('merge', '-q', '--no-ff', '-m', message, branch)
        return first

    def test_r5_the_merges_say_their_branch_their_first_commit_and_what_they_name(self):
        self.features(feature(1, 'login', 'done'), feature(2, 'search'), {'id': 'go', 'name': 'word'})
        self.start()
        first = self.feature_branch('feat/login', 'Merge: login goes in (F-1)', 'one', 'two', 'three')
        self.git('branch', '-D', 'feat/login')
        second = self.feature_branch('fix/crash', "Merge branch 'fix/crash'", 'fix')
        self.git('branch', '-D', 'fix/crash')
        self.feature_branch('feat/search', 'Merge: it is ready to go', 'x', 'y')
        self.feature_branch('up/go', 'Merge pull request #7 from ana/f-2-again', 'z')
        raw = self.read()
        self.assertEqual([(m['branch'], m['commits'], m['names'], m['text'].split('\n')[0]) for m in raw['merges']], [
            ('f-2-again', 1, ['F-2'], 'Merge pull request #7 from ana/f-2-again'),
            ('feat/search', 2, ['F-2'], 'Merge: it is ready to go'), ('fix/crash', 1, [], "Merge branch 'fix/crash'"),
            (None, 3, ['F-1'], 'Merge: login goes in (F-1)')], 'the word `go` names no feature')
        self.assertEqual([m['first'] for m in raw['merges'][2:]], [second, first])
        self.assertEqual({c['on'] for c in raw['commits']}, {'main'})
        self.assertEqual((len(raw['commits']), raw['cut']), (12, False))
        self.assertEqual(raw['commits'][0]['at'], self.clock)

    def test_r5_an_open_branch_says_when_it_began_and_what_it_adds(self):
        self.features(feature(1, 'login', 'in_progress'))
        self.start()
        self.git('checkout', '-q', '-b', 'feat/login')
        began = self.clock + 120
        self.commit('one\n\nAfter a review of F-1.')
        self.git('checkout', '-q', '-b', 'try')
        tried = self.commit('a try')
        self.git('checkout', '-q', 'main')
        self.commit('main goes on')
        self.git('checkout', '-q', 'feat/login')
        self.git('merge', '-q', '-m', "Merge branch 'main' into feat/login", 'main')
        self.commit('two')
        self.git('checkout', '-q', 'main')
        self.git('branch', 'new')
        raw = self.read()
        self.assertEqual({b['name']: (b['feature'], b['commits'], b['first']) for b in raw['branches']}, {
            'main': (None, 0, None), 'new': (None, 0, None), 'try': (None, 2, began), 'feat/login': ('F-1', 3, began)})
        on = {c['text'].split('\n')[0]: (c['on'], c['names']) for c in raw['commits']}
        self.assertEqual(on['one'], ('try', ['F-1']), 'a commit of two branches is of the one that adds fewer')
        self.assertEqual((on['two'], on['main goes on'], on['a try'][0]), (('feat/login', []), ('main', []), 'try'))
        self.assertEqual([c['parents'] for c in raw['commits'] if c['id'] == tried], [[c['id'] for c in raw['commits']
                                                                                       if c['text'].startswith('one')]])

    def test_r5_where_an_approval_was_committed(self):
        self.features(feature(1, 'a'), feature(2, 'b'), feature(3, 'c'))
        self.start()
        self.features(feature(1, 'a', 'spec_ready', spec_approval=approval('a')), feature(2, 'b'), feature(3, 'c'))
        first, at = self.commit('approve a'), self.clock - 60
        self.features(feature(1, 'a', 'done', spec_approval=approval('a')), feature(2, 'b', spec_approval=approval('b')),
                      feature(3, 'c', spec_approval={'reviewer': 'Ana'}))
        self.commit('more')
        self.features(feature(1, 'a', 'done', spec_approval=approval('a')), feature(2, 'b', spec_approval=approval('c')),
                      feature(3, 'c', spec_approval={'reviewer': 'Ana'}))
        found = [f['approval'] for f in self.read()['features']]
        self.assertEqual(found[0], {'by': 'Ana', 'reference': 'session 2025-12-20', 'commit': first, 'at': at})
        self.assertEqual([(a['commit'], a['at']) for a in found[1:]], [(None, None)] * 2, 'not committed yet, and without digest')

    def test_r5_the_main_line_is_main_or_else_master_and_no_variable_changes_it(self):
        self.features(feature(1, 'login'))
        self.git('init', '-q', '-b', 'master')
        self.commit('start')
        self.feature_branch('feat/login', 'Merge: F-1', 'one')
        with mock.patch.dict(os.environ, HARNESS_MAIN_BRANCH='feat/login', HARNESS_VERIFY_DIR=str(self.root / 'other'),
                             GIT_DIR=str(self.root / 'none')) as _:
            self.write('verified.json', '{"%s": {"result": "fail"}}' % ('a' * 40), self.root / 'other')
            raw = self.read()
            self.assertEqual((raw['main'], len(raw['merges']), raw['verifications']['results']), ('master', 1, []))
            self.git('branch', 'main', 'HEAD~1')
            self.assertEqual((self.read()['main'], self.read()['merges']), ('main', []))
        self.git('branch', '-D', 'main')
        self.git('branch', '-m', 'master', 'trunk')
        raw = self.read()
        self.assertEqual((raw['main'], raw['merges'], {b['first'] for b in raw['branches']}), (None, [], {None}),
                         'without a main line nothing says what is merged, nor where a branch began')

    def test_r5_a_history_that_was_cut_does_not_say_when_a_branch_began(self):
        self.features(feature(1, 'login'))
        self.start()
        self.feature_branch('feat/login', 'Merge: F-1', 'one', 'two', 'three')
        whole, self.project = self.project, self.root / 'clone'
        self.git('clone', '-q', '--depth', '2', 'file://' + str(whole), self.project, folder=self.root)
        raw = self.read()
        self.assertEqual((raw['cut'], [m['first'] for m in raw['merges']], raw['problems']), (True, [None], []))


class LogTests(PanelTest):
    def lines(self, *lines, name=LOG):
        self.write(name, b''.join((line if isinstance(line, bytes) else json.dumps(line).encode()) + b'\n' for line in lines))

    def setUp(self):
        super().setUp()
        self.features(feature(1, 'login'))
        self.commit_ = self.start()

    def test_r11_unknown_lines_are_skipped_and_counted_and_any_writer_is_shown_the_same(self):
        ours = dict(RUN, event='phase checked', feature='F-1', agent='codex', worktree='work', phase=2, phases=5, result='build')
        self.lines(ours, dict(ours, agent='other-driver', phase=3, extra='x', at='2025-12-21T11:00:00Z'), b'', b'{"v": 1, "at', b'[1]',
                   b'{"v": true}', b'\xff\xfe', b'[' * 100000, dict(ours, v=2), dict(ours, v=99), dict(ours, event='phase dreamt'),
                   dict(ours, event=['x']), dict(ours, at='yesterday'), dict(ours, at='2025-13-45T12:00:00Z'), dict(ours, at=5),
                   dict(ours, phase=-1, phases='5', result='dreamt', failed_checks=['a‮b'], feature='a b', agent=None))
        raw = self.read()
        self.assertEqual([(e['agent'], e['phase'], e['at']) for e in raw['events']],
                         [('other-driver', 3, NOON - 3600), ('codex', 2, NOON), ('unknown', None, NOON)])
        self.assertEqual(raw['events'][1], {'at': NOON, 'event': 'phase checked', 'feature': 'F-1', 'agent': 'codex',
                                            'worktree': 'work', 'phase': 2, 'phases': 5, 'result': 'build', 'failed_checks': None})
        self.assertEqual(raw['events'][2], dict(raw['events'][1], agent='unknown', feature=None, phase=None, phases=None, result=None))
        self.assertEqual((raw['skipped'], raw['problems']), ({'lines': 9, 'events': 1, 'versions': 2}, []))

    def test_r11_each_event_of_the_table_has_all_its_fields(self):
        self.lines(*[dict(RUN, event=name) for name in events.KNOWN if name != 'tests finished'])
        self.lines(dict(RUN, event='tests finished', suite='core', slowest=[['a', 1.5]]), name=TESTS)
        raw = self.read()
        for event in raw['events'] + raw['tests']:
            self.assertEqual(set(event), {'at', 'event', 'feature', 'agent', 'worktree', *events.KNOWN[event['event']]})
        self.assertEqual((len(raw['events']), raw['tests'][0]['slowest']), (len(events.KNOWN) - 1, [['a', 1.5]]))

    def test_r15_a_line_that_was_read_is_not_read_again_and_one_in_part_is_when_it_is_whole(self):
        name = self.project / LOG
        self.lines(dict(RUN, event='spec started'), dict(RUN, event='spec checked'), b'broken')
        self.assertEqual((len(self.read()['events']), self.read()['skipped']['lines']), (2, 1))
        whole = json.dumps(dict(RUN, event='spec started')).encode()
        with mock.patch.object(panel_read.events, '_known', side_effect=panel_read.events._known) as known:
            name.write_bytes(name.read_bytes() + whole[:30])
            self.assertEqual((len(self.read()['events']), self.read()['skipped']['lines'], known.call_count), (2, 2, 0))
            name.write_bytes(name.read_bytes() + whole[30:] + b'\n')
            self.assertEqual((len(self.read()['events']), self.read()['skipped']['lines'], known.call_count), (3, 1, 1))
            name.write_bytes(name.read_bytes().partition(b'\n')[2])
            self.assertEqual((len(self.read()['events']), known.call_count), (2, 3), 'its writer cut it')

    def test_r4_the_log_is_read_under_a_shared_lock_and_never_made(self):
        self.read()
        self.assertFalse((self.project / '.git/smff').exists())
        self.lines(dict(RUN, event='spec started'))
        holder = 'import fcntl, sys\nf = open(sys.argv[1])\nfcntl.flock(f, int(sys.argv[2]))\nprint(1, flush=True)\nsys.stdin.read()'
        for kind, seen, problems in ((1, 1, []), (2, 0, ['log'])):
            with subprocess.Popen(['python3', '-c', holder, str(self.project / LOG), str(kind)], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE) as other, mock.patch.object(panel_read.panel_files, 'WAIT', 0.05):
                other.stdout.readline()
                raw = self.read()
                other.stdin.close()
            self.assertEqual((len(raw['events']), self.codes(raw), raw['retry']), (seen, problems, bool(problems)))
        raw = self.read()
        self.assertEqual((len(raw['events']), raw['problems'], raw['retry']), (1, [], False))

    def test_r5_a_log_larger_than_its_limit_gives_its_newest_lines(self):
        self.lines(*[dict(RUN, event='spec started', feature='F-{}'.format(number)) for number in range(300)])
        with mock.patch.object(panel_read.panel_files, 'LOG', 5000):
            raw = self.read()
        self.assertEqual((raw['events'][-1]['feature'], raw['skipped']['lines']), ('F-299', 0))
        self.assertTrue(10 < len(raw['events']) < 100)


class VerificationTests(PanelTest):
    def setUp(self):
        super().setUp()
        self.features(feature(1, 'login', 'in_progress'))
        self.first = self.start()
        self.place = git_state.verification_place(self.project)

    def began(self, run, commit, **more):
        return json.dumps(dict(RUN, event='verification started', run=run, commit=commit, **more)) + '\n'

    def test_r5_the_verifications_and_the_queues(self):
        work = self.worktree('work', 'feat/login')
        there = self.commit('part', folder=work)
        tree = self.place / 'tree'
        self.git('worktree', 'add', '-q', '--detach', tree, 'main')
        self.git('merge', '-q', '--no-ff', '-m', 'Merge it', 'feat/login', folder=tree)
        merge = self.git('rev-parse', 'HEAD', folder=tree)
        self.write('verified.json', json.dumps({
            there: {'result': 'fail', 'started': '2025-12-21T12:00:00+00:00', 'finished': '2025-12-21T13:05:00+01:00', 'tree': 'b' * 40,
                    'log': '/x'}, self.first: {'result': 'pass', 'started': 'no', 'finished': '2025-12-21T12:00:01'},
            'main': {'result': 'pass'}, 'c' * 40: {'result': 'dreamt'}, 'd' * 40: 5}), self.place)
        self.write('queue.json', json.dumps([{'commit': merge, 'root': '/x'}, {'commit': 5}, 7, {'commit': 'e' * 40}]), self.place)
        self.write('integrate-queue.json', json.dumps([{'branch': 'feat/login', 'message': None}, {'branch': ['x']}, 'y']), self.place)
        raw = self.read()
        found = raw['verifications']
        self.assertEqual(found['results'], [
            {'commit': self.first, 'branch': 'main', 'result': 'pass', 'from': None, 'to': None, 'tree': None},
            {'commit': there, 'branch': 'feat/login', 'result': 'fail', 'from': NOON, 'to': NOON + 300, 'tree': 'b' * 40}])
        self.assertEqual(found['queued'], [{'commit': merge, 'branch': 'feat/login'}, {'commit': 'e' * 40, 'branch': None}],
                         'a merge on its way is of the branch that it brings')
        self.assertEqual((found['merging'], found['open'], raw['problems']), (['feat/login'], [], []))
        self.assertEqual([c['on'] for c in raw['commits'] if c['id'] == merge], [None])
        for name in ('verified.json', 'queue.json', 'integrate-queue.json'):
            self.write(name, '{"x"', self.place)
        raw = self.read()
        self.assertEqual((raw['verifications']['results'], self.codes(raw)), ([], ['verifications'] * 3))

    def test_r11_a_verification_that_another_program_tells_is_shown_like_ours(self):
        def ended(run, commit, result, **more):
            return json.dumps(dict(RUN, event='verification finished', run=run, commit=commit, result=result, **more)) + '\n'
        self.write(LOG, ended('1', self.first, 'fail', seconds=9) + ended('2', self.first, 'pass', seconds=60)
                   + ended('3', 'b' * 40, 'fail') + ended('4', 'c' * 40, 'unknown', seconds=5))
        found = self.read()['verifications']['results']
        self.assertEqual(sorted(found, key=lambda one: one['commit'] != self.first), [
            {'commit': self.first, 'branch': 'main', 'result': 'fail', 'from': NOON - 9, 'to': NOON, 'tree': None},
            {'commit': self.first, 'branch': 'main', 'result': 'pass', 'from': NOON - 60, 'to': NOON, 'tree': None},
            {'commit': 'b' * 40, 'branch': None, 'result': 'fail', 'from': None, 'to': NOON, 'tree': None}])
        self.write('verified.json', json.dumps({self.first: {'result': 'fail'}}), self.place)
        found = [one['result'] for one in self.read()['verifications']['results'] if one['commit'] == self.first]
        self.assertEqual(found, ['fail'], 'the record of our own verification counts, and once')

    def test_r15_a_verification_whose_process_is_gone_is_told_from_one_that_runs(self):
        with subprocess.Popen(['sleep', '60']) as runs:
            self.addCleanup(runs.kill)
            since = git_state.process_start(runs.pid)
            self.write(LOG, ''.join((
                self.began('ended', self.first, pid=runs.pid, since=since), self.began('other', self.first, pid=runs.pid, since=RUN['at']),
                self.began('mute', self.first), self.began('mine', self.first, pid=runs.pid, since=since),
                json.dumps(dict(RUN, event='verification finished', run='ended', commit=self.first, result='pass')) + '\n')))
            raw, before = self.read(), panel_read.stamp(self.project)
            self.assertEqual([(v['run'], v['alive'], v['branch'], v['from']) for v in raw['verifications']['open']],
                             [('other', False, 'main', NOON), ('mute', None, 'main', NOON), ('mine', True, 'main', NOON)])
            runs.kill()
            runs.wait()
            self.assertEqual([v['alive'] for v in panel_read.look(raw)['verifications']['open']], [False, None, False])
            self.assertEqual(panel_read.stamp(self.project), before)
            with mock.patch.object(git_state, 'process_start', return_value=None):
                self.assertEqual([v['alive'] for v in panel_read.look(raw)['verifications']['open']], [False, None, None],
                                 'a machine that does not tell it of any process')


if __name__ == '__main__':
    main()
