"""Asks a folder from a process that can be left behind, when its disk does not answer; and what the page can add or take out."""
from contextlib import suppress
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import threading
import time

from panel_files import visible
import panel_git
import panel_list
import panel_look
import panel_open
from panel_run import Refused

SECONDS = 5  # for a folder to answer
LONGEST = 25  # for a search, which ends by itself before that
AT_ONCE = {'folder': 4, 'search': 1}
LEFT = 3  # processes that do not die: with them, no other begins
SEEN = 1000  # folders that can be added: the last that were looked at
ASK = [sys.executable, panel_open.__file__]
LOOK = [sys.executable, str(Path(__file__).with_name('panel.py'))]


class Ordered(ValueError):
    pass


def apart(words, seconds, began=lambda process: None):
    """(its lines of JSON, why there may be none: `slow` or its last words, its process). After `seconds` it is killed and not waited for."""
    process = subprocess.Popen(words, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    began(process)
    late, said, why, watch = time.monotonic() + seconds, b'', 'slow', select.poll()
    with process.stdout as output:
        watch.register(output, select.POLLIN)
        while watch.poll(max(0, late - time.monotonic()) * 1000):
            part = os.read(output.fileno(), 65536)
            if not part:
                why = ''
                break
            said += part
    panel_git.kill(process)
    with suppress(subprocess.TimeoutExpired):
        process.wait(0.5)  # one that ended is gone in an instant
    found = []
    for line in said.split(b'\n')[:-1]:
        try:
            found.append(json.loads(line))
        except ValueError:
            why = why if why == 'slow' else visible(line.decode('utf-8', 'replace')[:2000])
    return found, why or 'system', process


def _mark(one):
    """What was seen of a folder and has to be the same when it is added."""
    return hashlib.sha256(json.dumps([one.get(name) for name in ('folder', 'place', 'programs', 'hooks', 'why')]).encode()).digest()


class Looks:
    """What the page asks of folders, and the two actions that change the list. `last` answers for the rest."""

    def __init__(self, projects, last):
        self.projects, self.last = projects, last
        self.lock, self.closed = threading.Lock(), False
        self.asking, self.running, self.left = dict.fromkeys(AT_ONCE, 0), set(), []
        self.seen = {}  # folder that can be added -> its mark

    def _began(self, process):
        with self.lock:
            self.running.add(process)
        if self.closed:
            self.stop()

    def _ask(self, words, seconds):
        found, why, process = apart(words, seconds, self._began)
        with self.lock:
            self.running.discard(process)
            self.left += [process] * (process.poll() is None)
        return found, why

    def _stuck(self):
        with self.lock:
            self.left = [process for process in self.left if process.poll() is None]
        return len(self.left) >= LEFT

    def answer(self, asked):
        """(status, what the page is told) of `{folder}`, or of `{search}` for the projects inside one."""
        [(what, text)] = asked.items() if len(asked) == 1 else [(None, None)]
        if what not in AT_ONCE or not isinstance(text, str):
            return 409, {'why': 'request'}
        path, why = panel_look.written(text)
        if why:
            return 200, self._said(what, None, [], why)
        stuck = self._stuck()
        with self.lock:
            why = 'closing' if self.closed else 'stuck' if stuck else 'busy' if self.asking[what] >= AT_ONCE[what] else None
            if why:
                return 409, {'why': why}
            self.asking[what] += 1
        try:
            found, why = self._ask([*LOOK, '--{}={}'.format('look' if what == 'folder' else 'find', text), '--json'], SECONDS if what == 'folder' else LONGEST)
        except OSError:
            return 409, {'why': 'system'}
        finally:
            with self.lock:
                self.asking[what] -= 1
        said = self._said(what, path, found, why)
        with self.lock:
            for one in said['found'] if what == 'search' else [said]:
                if one['can']:
                    self.seen.pop(one['folder'], None)
                    self.seen[one['folder']] = _mark(one)
            self.seen = dict(list(self.seen.items())[-SEEN:])
        return 200, said

    @staticmethod
    def _said(what, path, found, why):
        if what == 'search':
            return panel_look.gathered(found or [{'why': None if why == 'slow' else why}])
        return found[-1] if found else dict(dict.fromkeys(panel_look.FIELDS), shown=path and visible(path), why=why)

    def stop(self):
        self.closed = True
        with self.lock:
            for process in self.running:
                panel_git.kill(process)

    def listed(self, kind, root):
        return list(self.seen) if kind == 'looked' else self.last.listed(kind, root)

    def add(self, action, given):
        return {'started': os.path.realpath(self.projects.started)} if action == 'add' else self.last.add(action, given)

    def check(self, action, given):
        """The command itself asks for the orders of one that leaves."""
        if action == 'add':
            folder = given['project']
            if folder in panel_list.listed():
                raise Refused('done')
            found = [] if self._stuck() else self._ask([*LOOK, '--look=' + folder, '--json'], SECONDS)[0]
            if not found or _mark(found[-1]) != self.seen.get(folder):
                raise Refused('gone')
        return self.last.check(action, given)

    def ended(self, action, given, said):
        return self.last.ended(action, given, said)


def leave(folders):
    """The list without these projects. When an order runs in one, all stay."""
    def ask(folder):
        said = apart([*ASK, folder], SECONDS)[0]
        if said and said[0]:
            raise Ordered('the order {} runs in {}: wait for it or stop it. The list is as it was'.format(visible(said[0]), visible(folder)))
        if not said:
            print('panel: it is not known whether an order runs in', visible(folder), file=sys.stderr)
        return said
    return panel_list.remove(folders, ask)
