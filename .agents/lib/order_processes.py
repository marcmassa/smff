"""The processes of an order, and how all of them end.

They are its CLI, with its group; what descends from them, or did once; and what has the mark of the order in its environment. A process is its number
and when it began. A full verification in the queue is of nobody.
"""
from calendar import timegm
from collections import namedtuple
from contextlib import suppress
from datetime import datetime
from functools import lru_cache
import os
import re
import signal
import subprocess
import time

import git_state

MARK = 'SMFF_ORDER'
CLEAN, LAST, STEP = 10, 4, 0.1  # seconds after SIGTERM, after SIGKILL, and between two looks
Process = namedtuple('Process', 'pid parent group start')


@lru_cache(4096)
def _seconds(said):
    return timegm(datetime.strptime(said, '%a %b %d %H:%M:%S %Y').timetuple())


def _ps(*words):
    return subprocess.run(['ps', *words], env=dict(os.environ, LC_ALL='C', TZ='UTC0'), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL).stdout.decode('utf-8', 'replace')


def listed():
    """{number: Process} of all that run, without what only waits for its parent."""
    found = {}
    for line in _ps('-ax', '-o', 'pid=,ppid=,pgid=,stat=,lstart=').splitlines():
        words = line.split()
        with suppress(ValueError):
            if not words[3].startswith('Z'):
                found[int(words[0])] = Process(*map(int, words[:3]), _seconds(' '.join(words[4:])))
    if os.getpid() not in found:
        raise OSError('`ps` does not say what runs')
    return found


def _near(one, other):
    return abs(one - other) <= 2  # `ps` can vary by a second


def moment(since):
    try:
        return timegm(datetime.strptime(since, git_state.MOMENT).timetuple())
    except (TypeError, ValueError):
        return None


def same(pid, since):
    began, now = moment(since), moment(git_state.process_start(pid))
    return None not in (began, now) and _near(began, now)


def marked(mark):
    """The processes seen to have the mark in their environment."""
    if os.path.isdir('/proc/self'):
        found = set()
        for name in filter(str.isdigit, os.listdir('/proc')):
            with suppress(OSError), open('/proc/{}/environ'.format(name), 'rb') as file:
                if '{}={}'.format(MARK, mark).encode() in file.read().split(b'\0'):
                    found.add(int(name))
        return found
    # The environment comes after the words, and nothing says where: a program can have the mark in its words, or an end of line.
    said = re.compile(r'(?m) {}={}(?= |$)'.format(MARK, re.escape(mark)))
    lines = [line.split(None, 1) for line in _ps('-axEww', '-o', 'pid=,command=').splitlines() if said.search(line)]
    return {int(pid) for pid, _words in lines if pid.isdigit() and
            said.search(_ps('-Eww', '-o', 'command=', '-p', pid)[len(_ps('-ww', '-o', 'command=', '-p', pid).rstrip('\n')):])}


def _words(pid):
    return _ps('-ww', '-o', 'command=', '-p', str(pid)).rstrip()


def drains(pids, common):
    """Those that verify the queue of this repository, by exactly the words of `verify --start`."""
    said = {pid: re.fullmatch(r'(/.*/[Pp]ython[\d.]*) (/.*)/\.agents/lib/verify\.py --root (/.*) --drain', _words(pid)) for pid in pids}
    return {pid for pid, one in said.items() if one and os.path.isfile(one[1]) and all(git_state.common_folder(one[n]) == common for n in (2, 3))}


def runs(said):
    """Whether the process of a record is there."""
    return said['result'] == 'running' and same(said['pid'], said.get('since'))


def follows(pid):  # anyone can write a record
    said = re.match(r'(?s)(?:/.*/)?[Pp]ython[\d.]*(?: -IBS -c """Private entry .*)? (/.*/\.agents/lib/orders\.py) --', _words(pid))
    return bool(said) and os.path.isfile(said[1])


def strange(pid, start, mark):
    """The process that a record names, or its group when it ended, without those that show the name of the order. Anyone can write a record."""
    there = listed()
    named = {one.pid for one in there.values() if (
        one.pid == pid and (start is None or _near(one.start, start)) if pid in there else one.group == pid)}
    return {one for one in named - marked(mark) if mark not in _words(one)}


class Tree:
    """What the order of a folder started. `child`: its CLI, since `start`; `seen`: {number: when it began} of what was found."""

    def __init__(self, child, start, folder, seen=None):
        self.child, self.mark, self.common = child, folder.name, folder.parents[2]
        self.seen = dict(seen or {})
        if child and start is not None:
            self.seen[child] = start

    def look(self, marks=False):
        """{number: Process} of what runs. With `marks`, also by the environment, and without what verifies."""
        there = listed()
        found = {pid for pid, start in self.seen.items() if pid in there and _near(there[pid].start, start)}
        # A group keeps the number of its first process while it has any: nobody else can get it.
        groups = {pid for pid in self.seen if pid not in there or pid in found}
        found |= {one.pid for one in there.values() if one.group in groups}
        if marks:
            found |= marked(self.mark) & set(there)
        found = self._below(found, there)
        self.seen = {**{pid: start for pid, start in self.seen.items() if pid not in there and any(one.group == pid for one in there.values())},
                     **{pid: there[pid].start for pid in found}}
        if marks:
            found -= self._below(drains((pid for pid in found if there[pid].group == pid != self.child), self.common), there)
        return {pid: there[pid] for pid in found}

    def runs(self):
        try:
            return bool(self.look(marks=True))
        except OSError:
            return True

    @staticmethod
    def _below(found, there):
        """These and all that descends from them; never this process nor the first ones of the machine."""
        found, below = set(found), {}
        for one in there.values():
            below.setdefault(one.parent, []).append(one.pid)
        left = list(found)
        while left:
            new = [pid for pid in below.get(left.pop(), ()) if pid not in found]
            found.update(new)
            left += new
        return found - {0, 1, os.getpid()}

    def end(self, between=lambda: None):
        """Whether nothing is left; False too when nobody knows."""
        told = set()
        for sign, seconds in ((signal.SIGTERM, CLEAN), (signal.SIGKILL, LAST)):
            limit = time.monotonic() + seconds
            while time.monotonic() < limit:
                left = {}
                with suppress(OSError):
                    left = self.look(marks=True)
                    if not left:
                        return True
                for one in left.values():
                    if sign == signal.SIGKILL or one not in told:
                        told.add(one)
                        with suppress(OSError):
                            os.kill(one.pid, sign)
                between()
                time.sleep(STEP)
        return not self.runs()
