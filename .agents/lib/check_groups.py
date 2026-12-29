"""How a run with a plan is measured and stopped: nothing that it started outlives it. Standard library only.

Module `pace`. The run has a supervisor (`supervise`), outside of it, and a planner (`Groups`), which starts the checks.
All that the run starts is in one session, whose number the system gives to nobody else while the supervisor has not
collected its first process. Inside it each check, and each command of a stack, has a process group of its own. So the
supervisor finds every group of the run, also one that was born a moment ago and one whose check started more, and tells
them from those of other people that got an old number again: before each signal it asks for the session.

The planner writes in a file of the supervisor who it is and the groups that are checks: the supervisor names them and
stops them first. When a run is stopped, the planner stops its checks and then its stacks; the supervisor stops what is
left. A process that makes a session of its own (`setsid`, a daemon) is out of reach, and is left alone.
"""
import json
import math
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import threading
import time

import check_resources
import stacks

NOTES = 'HARNESS_CHECK_GROUPS'  # what the planner is told: the file where it writes its groups
INSIDE = 'HARNESS_CHECK_INSIDE'  # what a check is told: a run that it starts stays in its group, and ends with it
SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
GRACE = 2  # seconds between asking a group to end and forcing it
CHECKS_GRACE = GRACE + 1  # what the planner has to stop its checks, before the supervisor does it
STACKS_GRACE = 20  # and then to stop its stacks
TOLERANCE = 0.5  # cores over the limit: what the planner and the measurement use


def own_group():
    """The arguments of Popen for a process group of its own in the session of this run."""
    return {'process_group': 0} if sys.version_info >= (3, 11) else {'preexec_fn': os.setpgrp}


def processes():
    """[(pid, group, KiB, cores)] of every live process; None when `ps` cannot say it. No names and no arguments."""
    try:
        said = subprocess.run(['ps', '-axo', 'pid=,pgid=,stat=,rss=,pcpu='], env=dict(os.environ, LC_ALL='C'),
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10, check=True).stdout
        rows = [line.split() for line in said.decode('ascii', 'replace').splitlines()]
        return [(int(row[0]), int(row[1]), int(row[3]), float(row[4]) / 100)
                for row in rows if len(row) == 5 and not row[2].startswith('Z')]
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def ended(pid):
    """Whether a child of this process ended. It is not collected: until it is, nobody else can get its number."""
    if hasattr(os, 'waitid'):
        return os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT | os.WNOHANG) is not None
    queue = select.kqueue()  # macOS before Python 3.13
    try:
        event = select.kevent(pid, select.KQ_FILTER_PROC, select.KQ_EV_ADD, select.KQ_NOTE_EXIT)
        return bool(queue.control([event], 1, 0))
    except ProcessLookupError:
        return True
    finally:
        queue.close()


def _send(group, signum):
    try:
        os.killpg(group, signum)
    except (ProcessLookupError, PermissionError):  # macOS says the second one when only ended processes are left
        pass


def stop_group(leader):
    """Stop the group of a child that was not collected; how many live processes it had."""
    def alive():
        found = processes()
        return None if found is None else [row[0] for row in found if row[1] == leader]

    left = alive()
    if left == []:
        return 0
    for signum in (signal.SIGTERM, signal.SIGKILL):
        _send(leader, signum)
        until = time.monotonic() + GRACE
        while time.monotonic() < until:
            now = alive()
            if now == [] or now is None and signum == signal.SIGKILL and ended(leader):
                break
            time.sleep(0.05)
        else:
            continue
        break
    return len(left or ())


class Stopped(Exception):
    """The run is being stopped: this check did not end by itself."""


class Groups:
    """The groups of the checks that this planner runs. Each one is signalled and collected only by the thread that
    started it. Entered by the main thread, a signal sets `stopping`, which those threads see, and calls `wake`."""

    def __init__(self, wake=lambda: None):
        self.wake = wake
        self.stopping, self.signal = False, None
        self.starting = self.open = False  # a stack is starting; its command is running and a signal may cut it
        self.left, self.mib = {}, {}  # by check: the processes that it left behind, the most memory that its group took
        self.peaks = {}  # the same memory, by group, while it runs
        self.sampling, self.next_sample = threading.Lock(), 0
        self.before = {}
        # This run is part of a check, or nobody supervises it: its checks stay in its group, and end with it.
        self.flat = bool(os.environ.get(INSIDE)) or not os.environ.get(NOTES)
        supervisor = os.environ.get(check_resources.SESSION, '')
        self.supervisor = int(supervisor) if supervisor.isdecimal() else None

    def __enter__(self):
        if threading.current_thread() is threading.main_thread():
            self.before = {signum: signal.signal(signum, self.interrupt) for signum in SIGNALS}
        self.note('planner', os.getpid())
        return self

    def __exit__(self, kind, _error, _trace):
        if kind is None:
            self.note('planner', None)  # it left no stack
        for signum, handler in self.before.items():
            signal.signal(signum, handler)

    def interrupt(self, signum, _frame):
        """Only the first signal counts: another one would cut the cleaning."""
        if self.signal is None:
            self.signal, self.stopping = signum, True
            self.wake()
            if self.open:
                self.open = False
                raise SystemExit(128 + signum)

    def go_on(self):
        """SystemExit when the run was told to stop."""
        if self.signal is not None:
            raise SystemExit(128 + self.signal)

    @staticmethod
    def note(*what):
        path = os.environ.get(NOTES)
        if path:
            try:
                with open(path, 'ab', 0) as notes:
                    notes.write((json.dumps(what) + '\n').encode())
            except OSError:
                pass  # the supervisor finds the group without it, and stops it a little later

    def stack_command(self, *args):
        """What `Stacks` runs its commands with: in this session, and cut by a signal only while the stack starts."""
        self.open = self.starting
        try:
            if self.open:
                self.go_on()
            return stacks._run(*args, **own_group())
        finally:
            self.open = False

    def run(self, name, command, env=None, timeout=None, **kwargs):
        """The exit code of a check, once nothing is left of its group. As `subprocess.run`, it raises TimeoutExpired."""
        if self.stopping:
            raise Stopped('the run is being stopped')
        env = {key: value for key, value in dict(env or os.environ, **{INSIDE: '1'}).items() if key != NOTES}
        child = subprocess.Popen(command, env=env, **dict(kwargs, **({} if self.flat else own_group())))
        self.peaks[child.pid] = 0
        if not self.flat:
            self.note('check', child.pid, name)
        deadline, pause = math.inf if timeout is None else time.monotonic() + timeout, 0.001
        try:
            while not ended(child.pid):
                if self.stopping:
                    raise Stopped('the run is being stopped')
                if time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(command, timeout)
                self.measure()
                pause = min(pause * 2, 0.05)
                time.sleep(pause)
        finally:
            if self.flat:
                os.kill(child.pid, signal.SIGKILL)
            else:
                self.left[name] = stop_group(child.pid)
                self.note('ended', child.pid)  # before it is collected: from then on the number may be of another
            peak = self.peaks.pop(child.pid)
            if self.flat:
                child.wait()
            elif ended(child.pid):
                _pid, status, used = os.wait4(child.pid, 0)
                child.returncode = -os.WTERMSIG(status) if os.WIFSIGNALED(status) else os.WEXITSTATUS(status)
                # Of its largest process: all there is to know of a check that ended between two measurements.
                largest = used.ru_maxrss / (1024 * 1024 if sys.platform == 'darwin' else 1024)
                self.mib[name] = max(1, math.ceil(max(peak, largest)))
        return child.returncode

    def measure(self):
        """Once a second, whichever thread comes first: the memory of each group, and whether somebody still supervises."""
        if time.monotonic() < self.next_sample or not self.sampling.acquire(blocking=False):
            return
        try:
            self.next_sample = time.monotonic() + check_resources.POLL
            now = dict.fromkeys(list(self.peaks), 0)
            for _pid, group, kib, _cores in processes() or ():
                if group in now:
                    now[group] += kib / 1024
            for group, mib in now.items():
                if group in self.peaks:
                    self.peaks[group] = max(self.peaks[group], mib)
            if self.supervisor and self.before and self.signal is None and not stacks._alive(self.supervisor):
                print('[FAIL] the supervisor of this run is gone: the run stops', file=sys.stderr)
                os.kill(os.getpid(), signal.SIGTERM)
        finally:
            self.sampling.release()


def _warn(line):
    """Say it only if it can be said at once: who reads may be stopped or gone, and the cleaning goes on."""
    try:
        if select.select([], [2], [], 0)[1]:
            os.write(2, (line + '\n').encode())
    except (OSError, ValueError):
        pass


class _Session:
    """What the supervisor knows of the run: its first process, which nobody collected yet, and what the planner wrote."""

    def __init__(self, child, notes):
        self.child, self.number, self.notes = child, child.pid, notes
        self.asked = set()  # the groups that were asked to end

    def written(self):
        """(the planner, or None when there is none or it ended well; {group: name} of the checks that run)."""
        planner, checks = None, {}
        try:
            lines = self.notes.read_text(encoding='utf-8').split('\n')[:-1]  # the last one may be half written
        except OSError:
            lines = []
        for what, number, *name in map(json.loads, lines):
            if what == 'planner':
                planner = number
            elif what == 'check':
                checks[number] = name[0]
            else:
                checks.pop(number, None)
        return planner, checks

    def ours(self, pid, group):
        try:
            return os.getsid(pid) == self.number and os.getpgid(pid) == group
        except OSError:
            return False

    def rows(self):
        found = processes()
        return None if found is None else [row for row in found if self.ours(row[0], row[1])]

    def groups(self):
        """{group: its live processes}. Without `ps`, only the groups that are known and whose first process lives."""
        rows, found = self.rows(), {}
        if rows is None:
            return {group: [group] for group in [self.number, *self.written()[1]]
                    if self.ours(group, group) and not (group == self.number and ended(group))}
        for pid, group, _kib, _cores in rows:
            found.setdefault(group, []).append(pid)
        return found

    def signal(self, group, pids, signum):
        if any(self.ours(pid, group) for pid in pids):
            _send(group, signum)
            self.asked.add(group)

    def until(self, seconds, done, force=False):
        """Wait until `done(groups)`, at most `seconds`; the groups that there are. With `force`, kill them all the while."""
        deadline = time.monotonic() + seconds
        while True:
            found = self.groups()
            if done(found) or time.monotonic() >= deadline:
                return found
            for group, pids in found.items() if force else ():
                self.signal(group, pids, signal.SIGKILL)
            time.sleep(0.1)

    def stop(self):
        """Ask the planner to stop: first its checks, then its stacks. What it does not do in its time is left to `clean`."""
        self.signal(self.number, self.groups().get(self.number, ()), signal.SIGTERM)
        found = self.until(CHECKS_GRACE, lambda found: not set(found) & set(self.written()[1]))
        for group in set(found) & set(self.written()[1]):
            self.signal(group, found[group], signal.SIGKILL)

        def gone(_found=None):
            planner = self.written()[0]
            return planner is None or not self.ours(planner, self.number) or planner == self.number and ended(planner)
        found = self.until(STACKS_GRACE, gone)
        if not gone():  # before what it waits for: it would take a stack whose stop was cut for a stopped one
            self.signal(self.number, found.get(self.number, ()), signal.SIGKILL)
            _warn('[WARN] the run did not stop by itself in {} s: it is forced'.format(STACKS_GRACE))

    def clean(self):
        """Leave no process in the session."""
        for group, pids in self.groups().items():
            if group not in self.asked:
                self.signal(group, pids, signal.SIGTERM)
        self.until(GRACE, lambda found: not found)
        left = self.until(5, lambda found: not found, force=True)
        if left:
            _warn('[WARN] {} process(es) of the run could not be stopped: {}'.format(
                sum(map(len, left.values())), ', '.join(str(pid) for pids in left.values() for pid in pids)))


class _Watch(check_resources.Watch):
    def __init__(self, limits, session):
        super().__init__((limits[0], limits[1] + TOLERANCE))
        self.session = session

    def measure(self, _group):
        rows = self.session.rows()
        if rows is None:
            raise OSError('ps')
        return sum(row[2] for row in rows) / 1024, sum(row[3] for row in rows)

    def blame(self):
        names = self.session.written()[1].values()
        return '; checks that were running: ' + ', '.join(names) if names else ''


def _notes():
    """The file of this supervisor. Those of supervisors that were killed go away."""
    folder = check_resources.lock_folder()
    for path in folder.glob('groups-*'):
        number = path.name[len('groups-'):]
        if number.isdecimal() and not stacks._alive(int(number)):
            try:
                path.unlink()
            except OSError:
                pass
    path = folder / 'groups-{}'.format(os.getpid())
    path.write_text('')
    return path


def supervise(command, env, limits, timeout=None, **kwargs):
    """Run the command of a run with a plan, which has its turn already, and return its exit code: 128 + the signal that
    stopped it, or 125 for a limit of the machine. When this returns, nothing is left in the session of the run."""
    caught, sweeping = [], []

    def note(signum, _frame):
        caught.append(signum)
        if sweeping:  # the stack stays written, for the next run
            sys.exit(128 + signum)
    notes = _notes()
    main = threading.current_thread() is threading.main_thread()
    before = {signum: signal.signal(signum, note) for signum in SIGNALS} if main else {}
    try:
        child = subprocess.Popen(command, env=dict(env, **{NOTES: str(notes)}), start_new_session=True, **kwargs)
        session = _Session(child, notes)
        watch = _Watch(limits, session)
        deadline = math.inf if timeout is None else time.monotonic() + timeout
        code, over = None, False
        try:
            while not ended(child.pid):
                if caught:
                    code = 128 + caught[0]
                elif time.monotonic() >= deadline:
                    over = True
                elif watch.exceeded(child.pid):
                    code = 125
                if over or code is not None:
                    break
                time.sleep(0.05)
        except BaseException:
            over = True
            raise
        finally:
            if over or code is not None:
                session.stop()
            session.clean()
            planner = session.written()[0]
            ran = child.wait()
        if planner is not None:  # it did not get to say that it left no stack
            sweeping.append(True)
            stacks.sweep(_warn, owner=planner)
        if over:
            raise subprocess.TimeoutExpired(command, timeout)
        if code is None:
            code = 128 + caught[0] if caught else ran if ran >= 0 else 128 - ran
        return code
    finally:
        notes.unlink()
        for signum, handler in before.items():
            signal.signal(signum, handler)
