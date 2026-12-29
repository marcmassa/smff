"""That one process writes the end of an order, once (.agents/lib/order_run.py): who follows its CLI, or the guard."""
import json
import os
import signal
import time
from types import SimpleNamespace
from unittest import main, mock

from orders_support import OrdersTest

import orders  # noqa: E402


class OneEndTests(OrdersTest):
    """One process writes the end, once, and what the command prints is what the record says."""
    def agrees(self, process, result, code):
        said = json.loads(process.communicate(timeout=60)[0].splitlines()[-1])
        self.assertEqual((said, process.returncode), (self.record(said['id']), code))
        self.assertEqual(said['result'], result)
        return said

    def suspended(self, code, before=''):
        """An order of three seconds that is suspended when its CLI begins; the guard waits only one more."""
        self.does(code)
        process = self.go('--json', '--minutes=0.05', before='order_run.LATE = 1\n' + before)
        self.wait((self.ran / 'began').exists)
        process.send_signal(signal.SIGSTOP)
        self.addCleanup(process.send_signal, signal.SIGCONT)
        return process, max(path.name for path in self.place().glob('o-*'))

    def test_r15_stop_leaves_the_end_that_is_written_while_it_looks(self):
        done, said = self.order(), []
        path = self.place(done['id']) / 'order.json'
        path.write_text(json.dumps(dict(done, result='running', to=None)))

        def ends(*_):  # who follows it writes the end and leaves, after `--stop` read the record
            path.write_text(json.dumps(dict(done, result='stopped', why='signal')))
            return False
        with mock.patch.object(orders, '_followed', ends), mock.patch.dict(os.environ, self.env):
            self.assertTrue(orders._stop(SimpleNamespace(stop=done['id'], folder=None, root=str(self.shop)), said.append))
        self.assertEqual([(one['result'], one['why']) for one in said + [self.record(done['id'])]], [('stopped', 'signal')] * 2)

    def test_r15_stop_leaves_the_end_that_is_written_while_it_ends_what_is_left(self):
        done = self.order()
        path = self.place(done['id']) / 'order.json'
        for before in ({'result': 'running', 'to': None}, {'result': 'limit', 'why': 'left'}):
            for over in (True, False):
                path.write_text(json.dumps(dict(done, pid=99999999, **before)))
                end = dict(done, result='limit', why=None, files=['by-the-guard'])

                def ends(*_):
                    path.write_text(json.dumps(end))
                    return over
                with mock.patch.object(orders, '_over', ends), mock.patch.dict(os.environ, self.env):
                    self.assertTrue(orders._stop(SimpleNamespace(stop=done['id'], folder=None, root=str(self.shop)), lambda _: None))
                self.assertEqual(self.record(done['id']), end, (before, over))

    def test_r15_who_wakes_after_the_guard_ended_it_leaves_it_as_it_is(self):
        process, name = self.suspended('signal.signal(signal.SIGTERM, lambda *_: sys.exit(0)); begun(); time.sleep(90)')
        ended = self.ended(name)
        self.assertEqual((ended['result'], ended['files']), ('limit', []))
        self.write('later.txt', 'of the person')
        process.send_signal(signal.SIGCONT)
        self.assertEqual(self.agrees(process, 'limit', 1), ended)

    def test_r15_who_wakes_while_the_guard_writes_the_end_waits_for_it(self):
        process, name = self.suspended('begun(); time.sleep(90)', 'real = order_files.changed\norder_files.changed = lambda *a: '
                                       '(open({!r}, "a").write(str(os.getpid()) + " "), time.sleep(3), real(*a))[2]'.format(str(self.ran / 'wrote')))
        self.wait((self.ran / 'wrote').exists)
        process.send_signal(signal.SIGCONT)
        self.agrees(process, 'limit', 1)
        self.assertEqual(len((self.ran / 'wrote').read_text().split()), 1, 'one of them')

    def test_r15_when_the_guard_dies_before_it_writes_the_end_who_follows_writes_it(self):
        process, _name = self.suspended('begun(); time.sleep(90)', 'real = order_run.finish\n'
                                        'order_run.finish = lambda *a: real(*a) if os.getpid() == me else os._exit(0)')
        self.dead(self.pids())
        time.sleep(1)
        process.send_signal(signal.SIGCONT)
        self.agrees(process, 'limit', 1)

    def test_r15_the_guard_leaves_an_order_whose_cli_ended_to_who_follows_it(self):
        process, name = self.suspended('begun(); time.sleep(1); say()')
        time.sleep(6)
        self.assertEqual(self.record(name)['result'], 'running')
        process.send_signal(signal.SIGCONT)
        self.assertTrue(self.agrees(process, 'limit', 1)['answer'], 'nobody saw that it ended before')

    def test_r15_an_end_that_takes_long_to_write_is_not_the_limit(self):
        self.does('begun(); time.sleep(1); say()')
        process = self.go('--json', '--minutes=0.05', before='order_run.LATE, real = 1, order_files.changed\n'
                          'order_files.changed = lambda *a: (time.sleep(5), real(*a))[1]')
        self.assertTrue(self.agrees(process, 'pass', 0)['answer'])

    def test_r15_killed_while_it_writes_the_end_the_guard_writes_it(self):
        self.does('begun(); say()')
        process = self.go(before='real = order_files.changed\norder_files.changed = lambda *a: os.kill(me, 9) if os.getpid() == me else real(*a)')
        self.assertEqual(process.wait(20), -signal.SIGKILL)
        [path] = self.place().glob('o-*')
        self.assertEqual(self.ended(path.name)['result'], 'cut')

    def test_r15_an_end_without_error_after_the_limit_is_the_limit(self):
        self.does('begun(); time.sleep(4); say()')
        process = self.go('--json', '--minutes=0.05', before='real = order_run.Order._look\norder_run.Order._look = lambda self: (real(self), time.sleep(6))')
        self.agrees(process, 'limit', 1)

    def test_r15_a_computer_that_wakes_after_the_limit_leaves_the_end_to_who_follows_it(self):
        self.does('signal.signal(signal.SIGTERM, lambda *_: (time.sleep(3), print("late", flush=True), sys.exit(3))); begun(); time.sleep(1)\n'
                  'open({!r}, "w").close(); time.sleep(90)'.format(str(self.ran / 'slept')))
        process = self.go('--json', before='class Time:\n    def __getattr__(self, name): return getattr(time, name)\n    def clock_gettime(self, one): '
                          'return time.clock_gettime(one) + 90000 * os.path.exists({!r})\norder_run.time = Time()'.format(str(self.ran / 'slept')))
        self.assertEqual(self.agrees(process, 'limit', 1)['code'], 3)


if __name__ == '__main__':
    main()
