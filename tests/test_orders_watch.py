"""Who follows an order when what follows it is killed or suspended, and what `--stop` may end (.agents/lib/orders.py, order_run.py)."""
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from unittest import main, mock

from orders_support import OrdersTest

import git_state  # noqa: E402
import order_processes  # noqa: E402
import order_run  # noqa: E402

# A CLI that is a program of the system, whose environment macOS hides.
SYSTEM = 'case "$*" in *--help*) cat {help}; exit 0;; esac\necho $$ > {ran}/new; mv {ran}/new {ran}/pid\nexec /bin/sleep 60'
# `ps` waits, the first time that it is asked for something after the CLI began.
SLOW_PS = 'if [ -e {ran}/pid ] && mkdir {ran}/once 2>/dev/null; then sleep 3; fi\nexec {real} "$@"'


class WatchTest(OrdersTest):
    def begin(self, *more, **given):
        """An order whose CLI has just begun, which nobody asked anything about: (its process, the number of its CLI)."""
        process = subprocess.Popen(self.words(*more, **given), env=self.env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.begun.append(process)
        process.stdin.write(b'x')
        process.stdin.close()
        process.stdin = None
        while not (self.ran / 'pid').exists():
            time.sleep(0.001)
        pid = int((self.ran / 'pid').read_text())
        self.addCleanup(self.kill, pid)
        return process, pid

    def kill(self, pid):
        if self.alive(pid):
            os.kill(pid, signal.SIGKILL)

    def guard(self, process, child):
        [guard] = [one.pid for one in order_processes.listed().values() if one.parent == process.pid and one.pid != child and
                   'orders.py' in order_processes._ps('-ww', '-o', 'command=', '-p', str(one.pid))]
        return guard

    def stop(self, name, code):
        done = subprocess.run(self.words('--stop=' + name, '--json'), env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)
        self.assertEqual(done.returncode, code, (done.stdout, done.stderr))
        return json.loads(done.stdout), done.stderr.decode()

    def other(self, *words):
        process = subprocess.Popen(words or [sys.executable, '-c', 'import time; time.sleep(90)'], start_new_session=True, stdout=subprocess.DEVNULL)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process


class KilledTests(WatchTest):
    def test_r15_killed_just_after_the_cli_started_it_ends_and_the_record_says_which_one_it_was(self):
        self.program('claude', SYSTEM)
        for slow in (True, False, False, False):
            if slow:
                self.program('ps', SLOW_PS)
            process, pid = self.begin()
            if slow:
                self.wait((self.ran / 'once').exists)
            process.kill()
            process.wait()
            name = max(path.name for path in self.place().glob('o-*'))
            done = self.ended(name)
            self.assertEqual((done['result'], done['why'], done['child']['pid'], self.alive(pid)), ('cut', None, pid, []))
            (self.ran / 'pid').unlink()
            (self.bin / 'ps').unlink(missing_ok=True)

    def test_r15_when_both_are_killed_just_after_the_cli_started_the_record_says_which_one_it_is(self):
        self.program('claude', SYSTEM.replace('/bin/sleep 60', sys.executable + ' -c "import time; time.sleep(60)"'))
        code, _said, _errors = self.plain(before='def die(self):\n    os.kill(self.guard[0], 9); os.kill(os.getpid(), 9)\norder_run.Order._write = die')
        self.wait((self.ran / 'pid').exists)
        pid = int((self.ran / 'pid').read_text())
        self.addCleanup(self.kill, pid)
        self.assertEqual(code, -signal.SIGKILL)
        [path] = self.place().glob('o-*')
        self.assertEqual((self.record(path.name)['child']['pid'], self.alive(pid)), (pid, [pid]))
        self.assertEqual(self.stop(path.name, 0)[0]['result'], 'cut')
        self.assertEqual(self.alive(pid), [])

    def test_r15_without_who_waits_for_its_end_the_cli_does_not_start(self):
        code, _said, _errors = self.plain(before='def none(*_):\n    r, w = os.pipe(); os.close(r); pid = os.fork()\n    if not pid: os._exit(0)\n'
                                          '    return pid, w, os.open(os.devnull, 0)\norder_run._guard = none')
        self.assertEqual((code, self.calls()), (1, []))

    def test_r15_who_waits_for_its_end_uses_the_record_too(self):
        done, other = self.order(), self.other()
        folder = self.place(done['id'])
        child = {'pid': other.pid, 'since': git_state.process_start(other.pid)}
        (folder / 'order.json').write_text(json.dumps(dict(done, result='running', child=child)))
        turn = os.open(os.devnull, os.O_RDWR)
        pid, tell, *_token = order_run._guard(folder, self.shop, turn, None, time.clock_gettime(order_run.CLOCK) + 60, done)
        os.close(turn)
        os.close(tell)
        os.waitpid(pid, 0)
        self.assertEqual((other.wait(1), self.record(done['id'])['result']), (-signal.SIGTERM, 'cut'))

    def test_r15_killed_when_its_record_is_not_there_the_cli_ends_too(self):
        self.does('import glob; [os.remove(one) for one in glob.glob(".git/smff/orders/o-*/order.json")]; begun(); time.sleep(60)')
        process = subprocess.Popen(self.words(), env=self.env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
        self.begun.append(process)
        process.stdin.write(b'x')
        process.stdin.close()
        process.stdin = None
        self.wait((self.ran / 'began').exists)
        time.sleep(1.5)
        process.kill()
        self.dead(self.pids())
        [path] = self.place().glob('o-*')
        self.wait((path / 'order.json').exists)
        self.assertEqual(self.ended(path.name)['result'], 'cut')

    def test_r15_what_could_not_be_ended_keeps_its_folder_until_it_ends(self):
        self.does('p = subprocess.Popen(["/bin/sleep", "60"], start_new_session=True, close_fds=False, stdout=subprocess.DEVNULL, '
                  'stderr=subprocess.DEVNULL); begun(p.pid); time.sleep(1)')
        for killed in ('', '\norder_run.Order._follow = lambda *_: (time.sleep(1), os.kill(os.getpid(), 9))'):
            code, said, _errors = self.plain(before='order_run.Tree.end = lambda *_, **__: False' + killed)
            [pid, left] = self.pids()
            self.addCleanup(self.kill, left)
            name = max(path.name for path in self.place().glob('o-*'))
            self.assertEqual((self.ended(name)['why'], 'may still run' in said), ('left', not killed), (code, said))
            self.assertIn(name, self.order(code=2))
            self.kill(left)
            self.dead([pid, left])
            (self.ran / 'began').unlink()

    def test_r15_while_something_of_it_may_run_its_folder_is_not_free(self):
        self.does('begun(); time.sleep(60)')
        process, order = self.start()
        guard = self.guard(process, order['child']['pid'])
        os.kill(guard, signal.SIGKILL)
        process.kill()
        process.wait()
        self.kill(order['child']['pid'])
        [turn] = self.place().glob('.turn-*')
        with turn.open('rb') as handle:  # as a process that nobody finds, and that was given the turn
            self.wait(lambda: not self.alive(order['child']['pid']))
            fcntl.flock(handle, fcntl.LOCK_EX)
            done, _said = self.stop(order['id'], 1)
            self.assertEqual((done['result'], done['why']), ('cut', 'left'))
        self.does('say()')
        self.assertEqual(self.order()['result'], 'pass')


class SuspendedTests(WatchTest):
    def test_r15_the_limit_is_kept_when_what_follows_it_is_suspended(self):
        self.does('begun(); time.sleep(90)')
        process, order = self.start('--minutes=0.05')
        process.send_signal(signal.SIGSTOP)
        self.addCleanup(process.send_signal, signal.SIGCONT)
        done = self.ended(order['id'], 45)
        self.assertEqual((done['result'], self.alive(*self.pids())), ('limit', []))
        process.send_signal(signal.SIGCONT)
        self.assertEqual((process.wait(20), self.record(order['id'])['result']), (1, 'limit'))

    def test_r15_it_ends_when_the_panel_closes_while_what_follows_it_is_suspended(self):
        self.does('begun(); time.sleep(90)')
        hear, tell = os.pipe()
        process, order = self.start('--until-closed={}'.format(hear), fds=(hear,))
        os.close(hear)
        process.send_signal(signal.SIGSTOP)
        self.addCleanup(process.send_signal, signal.SIGCONT)
        os.close(tell)
        done = self.ended(order['id'], 45)
        self.assertEqual((done['result'], done['why'], self.alive(*self.pids())), ('stopped', 'panel', []))
        process.send_signal(signal.SIGCONT)
        process.wait(20)
        self.assertEqual((self.record(order['id'])['result'], self.record(order['id'])['why']), ('stopped', 'panel'))

    def test_r15_one_whose_process_is_suspended_can_be_stopped(self):
        self.does('begun(); time.sleep(90)')
        process, order = self.start()
        process.send_signal(signal.SIGSTOP)
        self.addCleanup(process.send_signal, signal.SIGCONT)
        self.assertEqual(self.stop(order['id'], 0)[0]['result'], 'stopped')


class LeftTests(WatchTest):
    def test_r15_what_is_left_is_named_again_with_what_to_do_until_it_ends(self):
        self.program('claude', SYSTEM.replace('exec ', 'exec /usr/bin/env -i '))
        process, pid = self.begin()
        [path] = self.place().glob('o-*')
        self.wait(lambda: self.record(path.name)['child'])
        os.kill(self.guard(process, pid), signal.SIGKILL)
        process.kill()
        process.wait()
        for _ in range(2):
            done, said = self.stop(path.name, 1)
            self.assertEqual((done['why'], 'kill {}'.format(pid) in said), ('left', True), said)
        said = self.order(code=2)
        self.assertTrue('kill {}'.format(pid) in said and path.name in said, said)
        self.kill(pid)
        self.wait(lambda: not self.alive(pid))
        self.assertIsNone(self.stop(path.name, 0)[0]['why'])

    def test_r15_of_one_that_is_followed_a_new_one_says_only_that_it_runs(self):
        self.does('begun(); time.sleep(60)')
        _process, order = self.start()
        said = self.order(code=2)
        self.assertEqual((order['id'] in said, 'nobody' in said, 'kill' in said), (True, False, False), said)

    def test_r15_with_a_full_disk_it_does_not_say_that_the_cli_works(self):
        code, said, errors = self.plain(before='write, count = order_record.write, []\ndef full(*a):\n    count.append(1)\n    if len(count) > 5: '
                                        'raise OSError(28, "No space left on device")\n    return write(*a)\norder_record.write = full')
        self.assertEqual((code, 'works in' in said, 'did not start' in errors, self.calls()), (1, False, True, []), said)

    def test_r15_a_record_that_the_cli_changed_does_not_save_it(self):
        for change in ('{}', '{"result": 5, "child": "x", "answer": []}', '{"child": {"pid": "x"}}', '{"result": "pass"}'):
            self.does('import glob; time.sleep(1.5); [open(one, "w").write({!r}) for one in glob.glob(".git/smff/orders/o-*/order.json")]\n'
                      'begun(); time.sleep(60)'.format(change))
            process = self.go()
            self.wait((self.ran / 'began').exists)
            process.kill()
            process.wait()
            self.dead(self.pids())
            name = max(path.name for path in self.place().glob('o-*'))
            self.wait(lambda: self.record(name).get('result') in ('cut', 'pass'), change)
            self.assertEqual(self.record(name)['result'], 'pass' if 'pass' in change else 'cut')
            (self.ran / 'began').unlink()
            for path in self.place().glob('o-*'):
                shutil.rmtree(path)


class ForgedTests(WatchTest):
    """A record that names a process of the person: an order that can write in the git folder can leave one."""
    def forge(self, done, **more):
        (self.place(done['id']) / 'order.json').write_text(json.dumps(dict(done, result='running', to=None, **more)))
        return self.stop(done['id'], 1)

    def test_r15_a_process_that_is_not_shown_to_be_of_the_order_is_not_ended_and_it_is_said(self):
        done, other = self.order(), self.other()
        named = {'pid': other.pid, 'since': git_state.process_start(other.pid)}
        for more in (dict(named, child=None), dict(pid=99999999, child=named), dict(named, child=named), dict(pid=99999999, child=dict(named, since=None))):
            if more['child'] is None:
                (self.place(done['id']) / 'order.json').write_text(json.dumps(dict(done, result='running', to=None, **more)))
                self.assertEqual(self.stop(done['id'], 0)[0]['result'], 'cut')
            else:
                said, errors = self.forge(done, **more)
                self.assertEqual((said['why'], str(other.pid) in errors), ('left', True), errors)
            self.assertIsNone(other.poll(), more)

    def test_r15_the_process_that_follows_another_order_is_not_stopped(self):
        done = self.order()
        self.git('worktree', 'add', '-q', '-b', 'side', str(self.root / 'side'))
        self.does('begun(); time.sleep(60)')
        process, other = self.start('--folder=' + str(self.root / 'side'))
        theirs = {'pid': other['pid'], 'since': other['since']}
        for more in ({}, {'folder': other['folder']}, {'child': other['child']}, {'folder': other['folder'], 'child': other['child']}):
            (self.place(done['id']) / 'order.json').write_text(json.dumps(dict(done, result='running', to=None, **dict(theirs, **more))))
            self.stop(done['id'], 1 if 'child' in more else 0)
            self.assertEqual((process.poll(), self.alive(*self.pids())), (None, self.pids()), more)

    def test_r15_a_process_that_the_record_of_one_that_runs_names_instead_of_its_own_is_not_ended(self):
        self.does('begun(); time.sleep(60)')
        order, other = self.start()[1], self.other()
        (self.place(order['id']) / 'order.json').write_text(json.dumps(dict(order, pid=other.pid, since=git_state.process_start(other.pid))))
        # Who follows it still has its turn, or not any more: `--stop` can say one thing or the other.
        subprocess.run(self.words('--stop=' + order['id']), env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
        self.assertEqual((other.poll(), self.alive(*self.pids())), (None, []))

    def test_r15_one_whose_folder_is_not_there_can_be_stopped(self):
        self.git('worktree', 'add', '-q', '-b', 'side', str(self.root / 'side'))
        self.does('begun(); time.sleep(60)')
        process, order = self.start('--folder=' + str(self.root / 'side'))
        shutil.rmtree(self.root / 'side')
        self.assertEqual(self.stop(order['id'], 0)[0]['result'], 'stopped')
        self.assertEqual(process.wait(5), 1)

    def test_r15_nor_is_a_group_whose_first_process_ended(self):
        done = self.order()
        first = subprocess.Popen([sys.executable, '-c', 'import subprocess; print(subprocess.Popen(["/bin/sleep", "60"], stdout=subprocess.DEVNULL).pid)'],
                                 stdout=subprocess.PIPE, start_new_session=True)
        since, left = git_state.process_start(first.pid), int(first.communicate()[0])
        self.addCleanup(self.kill, left)
        self.assertEqual(self.forge(done, pid=99999999, child={'pid': first.pid, 'since': since})[0]['why'], 'left')
        self.assertEqual(self.alive(left), [left])


class VerificationTests(WatchTest):
    def test_r15_only_the_verification_of_this_repository_goes_on(self):
        verify = self.write('.agents/lib/verify.py', 'import time; time.sleep(60)\n')
        away = self.root / 'away'
        self.write('.agents/lib/verify.py', 'import time; time.sleep(60)\n', away)
        self.git('init', '-q', cwd=away)
        tail = [str(verify), '--root', str(self.shop), '--drain']
        spin = 'while :; do sleep 1; done'
        real = self.other(sys.executable, *tail)
        others = [self.other('/bin/sh', '-c', spin, 'verify.py x', '--drain'), self.other('/bin/sh', '-c', spin, *tail),
                  self.other('/bin/sh', '-c', spin, sys.executable, *tail), self.other(sys.executable, *tail, 'more'),
                  self.other(sys.executable, str(away / '.agents/lib/verify.py'), '--root', str(away), '--drain'),
                  self.other(sys.executable, str(self.write('verify.py', 'import time; time.sleep(60)\n')), '--root', str(self.shop), '--drain')]
        time.sleep(0.5)
        self.assertEqual(order_processes.drains([real.pid] + [one.pid for one in others], (self.shop / '.git').resolve()), {real.pid})
        with mock.patch.object(order_processes, '_words', lambda _pid: ' '.join(['/bin/sh', *tail])):
            self.assertEqual(order_processes.drains([2], (self.shop / '.git').resolve()), set())


if __name__ == '__main__':
    main()
