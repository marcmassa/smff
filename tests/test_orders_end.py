"""How an order ends (.agents/lib/orders.py): by itself, stopped, out of time, and when the panel, its terminal or its own process ends.
Everything that it started ends with it, and nothing else does."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
from unittest import main, mock

from orders_support import OrdersTest

import order_processes  # noqa: E402

# One in its group that ignores SIGTERM, one in another session that ignores it, and one that was left to nobody.
STUBBORN = '''
signal.signal(signal.SIGTERM, signal.SIG_IGN)
deaf = [sys.executable, '-c', 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(1, flush=True); time.sleep(90)']
near, far = subprocess.Popen(deaf, stdout=subprocess.PIPE), subprocess.Popen(deaf, stdout=subprocess.PIPE, start_new_session=True)
left = subprocess.run([sys.executable, '-c', 'import subprocess, sys; p = subprocess.Popen(sys.argv[1:], start_new_session=True, '
                       'stdout=subprocess.DEVNULL); print(p.pid)', *deaf], stdout=subprocess.PIPE).stdout
near.stdout.readline(); far.stdout.readline()
begun(near.pid, far.pid, int(left))
time.sleep(90)
'''
SLOW = 'print("half", file=sys.stderr, flush=True); open("half.txt", "w").write("x"); begun(); time.sleep(90)'


class EndTest(OrdersTest):
    def stop(self, name, code=0):
        done = subprocess.run(self.words('--stop=' + name, '--json'), env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)
        self.assertEqual(done.returncode, code, done.stderr)
        return json.loads(done.stdout) if done.stdout else done.stderr.decode()

    def other(self, *words):
        """A process that no order started."""
        process = subprocess.Popen(words or [sys.executable, '-c', 'import time; time.sleep(90)'], start_new_session=True)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process


class StopTests(EndTest):
    def test_r15_stopping_ends_what_ignores_it_what_is_in_another_session_and_what_was_left_to_nobody(self):
        self.does(STUBBORN)
        other = self.other()
        process, order = self.start()
        pids = self.pids()
        self.assertEqual(self.alive(*pids), sorted(pids))
        began = time.time()
        self.assertEqual(self.stop(order['id'])['result'], 'stopped')
        self.assertLess(time.time() - began, 15)
        self.assertEqual((self.alive(*pids), other.poll()), ([], None))
        self.assertEqual((process.wait(5), self.record(order['id'])['to'] is not None), (1, True))

    def test_r15_who_ends_by_itself_has_time_to_do_it(self):
        self.does('def leave(*_):\n    time.sleep(1); open("left.txt", "w").write("whole"); sys.exit(1)\n'
                  'signal.signal(signal.SIGTERM, leave); begun(); time.sleep(90)')
        _process, order = self.start()
        self.assertEqual(self.stop(order['id'])['files'], ['left.txt'])
        self.assertEqual((self.shop / 'left.txt').read_text(), 'whole')

    def test_r15_what_an_order_that_ended_well_left_running_ends_too(self):
        self.does('p = subprocess.Popen(["sleep", "90"], start_new_session=True); begun(p.pid); time.sleep(1.5); say()')
        self.assertEqual(self.order()['result'], 'pass')
        self.dead(self.pids(), 1)

    def test_r15_a_verification_that_it_left_in_the_queue_goes_on(self):
        verify = self.write('.agents/lib/verify.py', 'import subprocess, sys\nsubprocess.run([sys.executable, "-c", "import time; time.sleep(90)"])\n')
        self.does('p = subprocess.Popen([sys.executable, {!r}, "--root", os.getcwd(), "--drain"], start_new_session=True, close_fds=False)\n'
                  'time.sleep(0.5); begun(p.pid); time.sleep(90)'.format(str(verify)))
        _process, order = self.start()
        cli, drain = self.pids()
        [step] = [one.pid for one in order_processes.listed().values() if one.parent == drain]
        self.addCleanup(os.kill, step, signal.SIGKILL)
        self.addCleanup(os.kill, drain, signal.SIGKILL)
        self.stop(order['id'])
        self.assertEqual(self.alive(cli, drain, step), sorted([drain, step]))
        self.does('say()')
        self.assertEqual(self.order()['result'], 'pass', 'it does not keep the folder')

    def test_r15_one_that_ended_is_not_stopped_again_and_one_that_is_not_there_is_said(self):
        done = self.order()
        self.assertEqual(self.stop(done['id']), done)
        for name in ('o-0000000000000-000000', '../../..', 'x', ''):
            self.stop(name, 2)

    def test_r15_a_record_with_the_number_of_another_process_ends_nothing(self):
        done, other = self.order(), self.other()
        path = self.place(done['id']) / 'order.json'
        for since in ('2025-01-01T00:00:00Z', None):
            path.write_text(json.dumps(dict(done, result='running', to=None, pid=other.pid, since=since, child={'pid': other.pid, 'since': since})))
            self.assertEqual(self.stop(done['id'], 0 if since else 1)['result'], 'cut')
            self.assertIsNone(other.poll())
        for text in ('{broken', '[]', '{}', '{"result": "running", "pid": "x"}'):
            path.write_text(text)
            self.stop(done['id'], 2)

    def test_r15_only_the_command_of_orders_is_taken_for_one_that_follows(self):
        wait, script, other = 'import time; time.sleep(90)', self.root / 'x y/.agents/lib/orders.py', self.root / 'other.py'
        script.parent.mkdir(parents=True)
        for path in (script, other):
            path.write_text(wait)
        here = [str(script), '--root=' + str(self.shop), '--cli=codex']
        for words in ([sys.executable, '-c', wait, *here], ['/bin/sh', '-c', 'kill -STOP $$; :', *here], [sys.executable, str(other), *here],
                      [sys.executable, str(script), str(self.shop)]):
            with self.subTest(words=words):
                self.assertFalse(order_processes.follows(self.other(*words).pid))
        in_rust = '"""Private entry of the panel in Rust.\nIt has more lines, and a / in them.\n"""\n' + wait
        for words in ([sys.executable, *here], [sys.executable, '-IBS', '-c', in_rust, *here], ['python3', here[0], '--root', '/x --y', '--cli=codex', '--folder=../shop']):
            with self.subTest(words=words):
                self.assertTrue(order_processes.follows(self.other(*words).pid))


class SameTests(EndTest):
    """Which processes are of an order: by hand, with lists that are invented."""
    P = order_processes.Process

    def ours(self, listed, seen=(), child=10, since=100):
        with mock.patch.object(order_processes, 'listed', lambda: {one.pid: one for one in listed}), \
                mock.patch.object(order_processes, 'marked', lambda mark: {77}), \
                mock.patch.object(order_processes, 'drains', lambda pids, common: {60}):
            tree = order_processes.Tree(child, since, Path('/x/smff/orders/o-1'))
            tree.seen.update(dict(seen))
            return set(tree.look(marks=True))

    def test_r15_a_number_that_is_now_of_another_process_is_not_ours(self):
        P = self.P
        self.assertEqual(self.ours([P(10, 1, 10, 100), P(11, 10, 10, 200), P(12, 11, 12, 200), P(13, 1, 10, 200), P(14, 1, 14, 200)]), {10, 11, 12, 13})
        self.assertEqual(self.ours([P(10, 1, 10, 900), P(11, 10, 10, 900)]), set(), 'another one has the number of the CLI, and its group')
        self.assertEqual(self.ours([P(20, 1, 20, 200), P(21, 20, 20, 300)], {20: 200}), {20, 21}, 'left to nobody after it was seen')
        self.assertEqual(self.ours([P(20, 1, 20, 900), P(21, 20, 20, 900)], {20: 200}), set())
        self.assertEqual(self.ours([P(77, 1, 77, 200), P(78, 77, 77, 200)]), {77, 78}, 'its environment says it')
        self.assertEqual(self.ours([P(10, 1, 10, 100), P(60, 10, 60, 200), P(61, 60, 60, 200)]), {10})

    def test_r15_an_order_never_ends_itself_nor_the_first_process(self):
        P, me = self.P, os.getpid()
        self.assertEqual(self.ours([P(1, 0, 1, 100), P(0, 0, 0, 100), P(me, 10, 10, 200), P(10, 1, 10, 100)]), {10})

    def test_r15_when_the_system_does_not_say_what_runs_nothing_is_said_to_have_ended(self):
        with mock.patch.object(order_processes, '_ps', lambda *_: ''), mock.patch.object(order_processes, 'CLEAN', 0.2), \
                mock.patch.object(order_processes, 'LAST', 0.2):
            self.assertFalse(order_processes.Tree(10, 100, Path('/x/smff/orders/o-1')).end())

    def test_r15_an_order_goes_on_and_ends_when_the_system_does_not_say_it_for_a_while(self):
        (self.bin / 'ps').write_text('#!/bin/sh\n[ -e {}/blind ] && exit 1\nexec {} "$@"\n'.format(self.ran, shutil.which('ps')))
        (self.bin / 'ps').chmod(0o755)
        self.does('begun(); open({!r}, "w").close(); time.sleep(2.5); say()'.format(str(self.ran / 'blind')))
        done = self.order(code=0)
        self.assertEqual((done['result'], done['why']), ('pass', 'left'), 'nobody knows what it left')
        self.does('begun(); time.sleep(90)')
        (self.ran / 'blind').unlink()
        process, order = self.start()
        (self.ran / 'blind').touch()
        process.send_signal(signal.SIGTERM)
        self.assertEqual((process.wait(20), self.record(order['id'])['why']), (1, 'left'))
        self.assertEqual(self.alive(*self.pids()), [], 'the CLI at least')


class LimitTests(EndTest):
    def test_r15_it_ends_when_its_time_is_over(self):
        self.does(STUBBORN)
        self.start('--minutes=0.05')
        pids = self.pids()
        process = self.begun[-1]
        said, _ = process.communicate(timeout=30)
        done = json.loads(said.splitlines()[-1])
        self.assertEqual((process.returncode, done['result'], self.alive(*pids)), (1, 'limit', []))

    def test_r15_the_time_is_sixty_minutes_unless_the_person_says_another(self):
        self.assertEqual((self.order()['minutes'], self.order('--minutes=5')['minutes']), (60, 5))
        for minutes in ('0', '-1', 'x', 'nan', 'inf', '1441', '1e9'):
            self.order('--minutes=' + minutes, code=2)


class PanelTests(EndTest):
    def panel(self):
        """(a program that starts an order as the panel does, and waits; the record)."""
        self.does(STUBBORN)
        program = ('import os, subprocess, sys, time\nr, w = os.pipe()\n'
                   'p = subprocess.Popen(sys.argv[1:] + ["--until-closed=%d" % r], pass_fds=(r,), stdin=subprocess.PIPE, start_new_session=True)\n'
                   'os.close(r)\np.stdin.write(b"x")\np.stdin.close()\nsys.stdin.read()\nos.close(w)\ntime.sleep(60)\n')
        process = subprocess.Popen([sys.executable, '-c', program] + self.words('--json'), env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(process.communicate)
        self.addCleanup(process.kill)
        name = json.loads(process.stdout.readline())['id']
        self.wait(lambda: (self.ran / 'began').exists())
        return process, name

    def test_r15_it_ends_when_the_panel_closes(self):
        process, name = self.panel()
        process.stdin.close()
        process.stdin = None
        self.assertEqual(self.ended(name, 15)['result'], 'stopped')
        self.assertEqual(self.alive(*self.pids()), [])

    def test_r15_it_ends_when_the_panel_is_killed(self):
        process, name = self.panel()
        process.kill()
        self.assertEqual(self.ended(name, 15)['result'], 'stopped')
        self.assertEqual(self.alive(*self.pids()), [])

    def test_r15_it_does_not_begin_with_a_descriptor_that_is_not_one(self):
        for value in ('99', '-1', 'x', '0', '1'):
            self.order('--until-closed=' + value, code=2)
        self.assertEqual(self.calls(), [])


class KilledTests(EndTest):
    def test_r15_it_ends_with_its_terminal_or_when_it_is_interrupted(self):
        for sign in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
            self.does(SLOW)
            process, order = self.start()
            process.send_signal(sign)
            self.assertEqual((process.wait(15), self.record(order['id'])['result'], self.alive(*self.pids())), (1, 'stopped', []), sign)

    def test_r15_when_its_own_process_is_killed_the_cli_ends_and_the_record_says_that_it_was_cut(self):
        self.does(STUBBORN)
        process, order = self.start()
        process.kill()
        self.dead(self.pids())
        done = self.ended(order['id'])
        self.assertEqual((done['result'], done['to'] is not None, done['files']), ('cut', True, []))
        self.does('say()')
        self.assertEqual(self.order()['result'], 'pass', 'its folder is free')

    def test_r15_when_all_its_group_is_killed_at_once_the_cli_ends_too(self):
        self.does(SLOW)
        process, order = self.start()
        os.killpg(process.pid, signal.SIGKILL)
        self.assertEqual(self.ended(order['id'])['result'], 'cut')
        self.assertEqual(self.alive(*self.pids()), [])

    def test_r15_while_what_was_cut_still_ends_the_folder_is_not_free(self):
        self.does(STUBBORN)
        process, order = self.start()
        process.kill()
        process.wait()
        self.wait(lambda: self.record(order['id'])['pid'] != order['pid'])
        self.assertEqual(self.record(order['id'])['result'], 'running')
        self.assertIn(order['id'], self.order(code=2))

    def test_r15_when_nobody_is_left_to_end_it_the_folder_waits_and_it_can_be_stopped(self):
        self.does('signal.signal(signal.SIGPIPE, signal.SIG_IGN); ' + SLOW)
        process, order = self.start()
        [guard] = [one.pid for one in order_processes.listed().values() if one.parent == process.pid and one.pid != order['child']['pid']]
        os.kill(guard, signal.SIGKILL)
        process.kill()
        process.wait()
        self.assertEqual(self.alive(*self.pids()), self.pids())
        self.assertIn(order['id'], self.order(code=2))
        self.assertEqual(self.stop(order['id'])['result'], 'cut')
        self.assertEqual(self.alive(*self.pids()), [])

    def test_r15_a_suspended_terminal_does_not_leave_it_without_limits(self):
        self.does(SLOW)
        process, order = self.start('--minutes=0.05', suspends=True)
        process.send_signal(signal.SIGTSTP)
        self.assertEqual((process.wait(20), self.record(order['id'])['result']), (1, 'limit'))


if __name__ == '__main__':
    main()
