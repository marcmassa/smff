"""What is open in a project before the panel changes it (.agents/lib/panel_open.py): an order, a verification and an unfinished update
stop it, and a session, or a project without a log, is said before."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from unittest import main

from panel_updates import CHANGED, UpdateTest

import git_state  # noqa: E402

HOUR = 3600


def ago(seconds):
    return time.strftime(git_state.MOMENT, time.gmtime(time.time() - seconds))


class OpenTest(UpdateTest):
    def setUp(self):
        super().setUp()
        self.shop = self.small('shop', rendered=False)

    def order(self, folder=None, **more):
        process = subprocess.Popen(['sleep', '60'])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        said = dict({'id': 'o-1', 'cli': 'codex', 'folder': '.', 'feature': 'FEAT-9', 'pid': process.pid, 'result': 'running', 'to': None,
                     'since': git_state.process_start(process.pid), 'from': ago(60)}, **more)
        self.write('.git/smff/orders/o-1/order.json', json.dumps(said), folder or self.shop)
        return process

    def line(self, event, at, **fields):
        path = self.shop / '.git/smff/activity.jsonl'
        path.parent.mkdir(exist_ok=True)
        with open(str(path), 'a') as log:
            log.write(json.dumps(dict({'v': 1, 'at': ago(at), 'event': event, 'feature': None, 'agent': 'claude-code', 'worktree': 'shop'}, **fields)) + '\n')

    def open(self):
        return [(one['what'], one['who'] or one['why']) for one in self.get('/update', project=self.shop)['open']]

    def stops(self, why):
        """It stops an update, a choice and one that was confirmed before; nothing changes, and the next project goes on."""
        plan = self.server.updates.given['plan', str(self.shop)][0]
        before = self.everything(self.shop)
        self.no(why, 'update', self.shop, release=str(self.release), plan=plan)
        self.assertEqual(self.everything(self.shop), before)


class OrderTests(OpenTest):
    def test_r8_an_order_that_runs_stops_an_update_also_one_that_was_confirmed_before(self):
        then = self.small('then', rendered=False)
        self.edit(self.shop, 'docs/factory.md')
        codes = [self.ready(self.shop)['code'], self.ready(then)['code']]
        process, before = self.order(), self.everything(self.shop)
        self.assertEqual(self.open(), [('order', 'FEAT-9')])
        self.stops('order')
        self.no('order', 'keep', self.shop, file='docs/factory.md')
        self.accept(*codes)
        self.assertEqual([(said['state'], said['why']) for said in map(self.end, codes)], [('refused', 'order'), ('pass', None)])
        self.same(self.shop, before)
        process.kill()
        process.wait()
        self.assertEqual(self.open(), [], 'its process is gone')
        self.updated(self.shop)

    def test_r8_an_order_whose_process_is_another_or_that_ended_stops_nothing(self):
        for more in ({'since': ago(999)}, {'result': 'pass', 'to': ago(5)}):
            self.order(**more)
            self.assertEqual(self.open(), [], more)

    def test_r8_a_record_that_cannot_be_understood_stops_it(self):
        self.order()
        path = self.shop / '.git/smff/orders/o-1/order.json'
        self.plan(self.shop)
        here = '"pid": {}'.format(os.getpid())
        for text in ('{broken', '[]', '{"result": "running", "pid": "x"}', '{"result": "running"}', '{"result": "running", %s}' % here,
                     '{"result": "running", "since": "2025-01-01T00:00:00Z"}', None):
            path.unlink()
            path.write_text(text) if text else os.mkfifo(str(path))
            [one] = self.get('/update', project=self.shop)['open']
            self.assertEqual(one['what'], 'unknown', text)
            self.assertIn('.git/smff/orders/o-1/order.json', one['why'], 'which file it is, to repair it or to take it away')
            self.stops('unknown')
        path.unlink()
        path.write_text('{"result": "running", "pid": 99999999}')
        self.assertEqual(self.open(), [], 'its process is gone, whenever it began')


class VerificationTests(OpenTest):
    def test_r8_a_commit_that_is_being_verified_stops_it_also_without_a_log(self):
        self.plan(self.shop)
        place = git_state.verification_place(self.shop, self.shop / '.git')
        place.mkdir(parents=True)
        with open(str(place / 'tree.lock'), 'a') as lock:
            self.assertEqual(self.open(), [])
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(self.open(), [('verification', None)])
            self.stops('verification')
        self.assertEqual(self.open(), [])

    def test_r8_one_that_the_log_has_counts_while_its_process_lives(self):
        self.plan(self.shop)
        start = git_state.process_start(os.getpid())
        self.line('verification started', 50, run='a', commit='a' * 40, pid=os.getpid(), since=start)
        self.assertEqual(self.open(), [('verification', 'a' * 12)])
        self.stops('verification')
        self.line('verification finished', 40, run='a', commit='a' * 40, result='pass', seconds=1)
        self.line('verification started', 30, run='b', commit='b' * 40, pid=os.getpid(), since=ago(99 * HOUR))
        self.assertEqual(self.open(), [])


class UnfinishedTests(OpenTest):
    def test_r8_an_unfinished_update_stops_the_next_and_not_the_one_that_repairs_it(self):
        before = self.everything(self.shop)
        update = self.updated(self.shop)['applied']
        path = self.shop / '.harness/backups' / update / 'journal.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), state='started')))
        self.server.updates.given['plan', str(self.shop)] = ['x']
        said = self.get('/update', project=self.shop)
        self.assertEqual((self.open(), said['last']['state']), ([('unfinished', update)], 'started'))
        self.no('unfinished', 'update', self.shop, release=str(self.release), plan='x')
        self.assertEqual(self.do('undo', self.shop, update=update)['state'], 'pass')
        self.same(self.shop, before)

    def test_r8_a_journal_that_is_damaged_is_said_with_the_way_out(self):
        update = self.updated(self.shop)['applied']
        path = self.shop / '.harness/backups' / update / 'journal.json'
        path.write_text(path.read_text()[:200])
        for address in ('/plan', '/update'):
            said = self.get(address, project=self.shop)
            for text in (said['said'], said['open'][0]['why']):
                self.assertTrue(text.endswith('and move the folder out of .harness/backups'), text)

    def test_r8_undoing_waits_for_an_order_too(self):
        update = self.updated(self.shop)['applied']
        self.get('/update', project=self.shop)
        self.order()
        self.no('order', 'undo', self.shop, update=update, through=update)
        self.assertIn('new in SMFF', (self.shop / CHANGED).read_text())


class SessionTests(OpenTest):
    def test_r8_a_session_without_an_end_in_the_last_twelve_hours_is_said_and_stops_nothing(self):
        self.line('session started', 13 * HOUR, session='old')
        self.line('session started', 900, session='ended')
        self.line('session finished', 800, session='ended')
        self.assertEqual(self.open(), [])
        self.line('session started', 700, session='here')
        self.assertEqual(self.open(), [('session', 'claude-code')])
        said = self.ready(self.shop)
        self.assertEqual([one['what'] for one in said['open']], ['session'], 'it is said again beside what is confirmed')
        self.accept(said['code'])
        self.assertEqual(self.end(said['code'])['state'], 'pass')

    def test_r8_a_project_that_keeps_no_log_is_said(self):
        self.manifest(self.shop, activity={'enabled': False})
        self.assertEqual(self.open(), [('log', 'off')])
        self.assertEqual([one['what'] for one in self.ready(self.shop)['open']], ['log'])
        self.manifest(self.shop)
        self.assertEqual(self.open(), [])
        shutil.rmtree(Path.home() / '.local/share/smff/programs')
        self.assertEqual(self.open(), [('log', 'program')])
        (self.shop / '.agents/lib/activity.py').unlink()
        self.assertEqual(self.open(), [('log', 'insight')])

    def test_r8_without_git_it_is_updated_and_a_git_that_cannot_be_read_stops_it(self):
        plain = self.small('plain', rendered=False, git=False)
        self.assertEqual(self.get('/update', project=plain)['open'], [])
        self.updated(plain)
        self.plan(self.shop)
        (self.shop / '.git/HEAD').write_text('broken')
        self.assertEqual([one['what'] for one in self.get('/update', project=self.shop)['open']], ['unknown'])
        self.stops('unknown')


if __name__ == '__main__':
    main()
