#!/usr/bin/env python3
"""The turn of each project, and the process that runs one action of the panel with it, apart from the panel.

It takes what to run from its standard input, gives the command its limits and says, in lines of JSON, that it began and how it
ended. Then it frees the turn, and last it writes the line of the log. A killed panel changes none of this; if this process
is killed, the command goes on, without limits, and keeps the turn. The file of a turn tells every panel what runs and when each
thing ended.
"""
from contextlib import suppress
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

import panel_list

MINUTES = 10  # that a confirmation serves, and that what ended is remembered
LARGEST = 1000000  # bytes of the file of a turn
STEP = 0.05  # seconds between two looks at a command
CUT = '[...]\n'
BEGINS = 3  # seconds in which a command that goes on by itself says that it cannot
LOG, WRITER = '.agents/lib/activity.py', Path(__file__).resolve().with_name('emit.py')  # what a project with the log has; what writes in it


class Refused(ValueError):
    """Nothing ran. In one word: `request`, `action`, `name`, `value`, `code`, `closing`, and those of an action that was accepted
    and did not begin: `gone` (the project is not in the list or is another folder), `busy`, `done` (the same thing ran after this was
    confirmed), `turn`, `system` and `closing`."""


def recent(moment, now):
    """By the clock of the wall: the other one stops while the machine sleeps."""
    return 0 <= now - moment <= MINUTES * 60


def place(folder):
    """What a folder is, whatever its name."""
    try:
        said = os.stat(folder)
    except OSError:
        raise Refused('gone')
    return said.st_dev, said.st_ino


def _turns():
    return os.path.join(os.path.dirname(panel_list.path()), 'turns')


def _read(handle):
    """(what runs, {what ran: when it ended}). A file that says nothing known says nothing."""
    try:
        said, now = json.loads(os.pread(handle, LARGEST, 0).decode()), time.time()
        return said['running'] and dict(said['running']), {what: at for what, at in said['ended'].items() if recent(at, now)}
    except (ValueError, KeyError, TypeError, AttributeError):
        return None, {}


def _write(handle, running, ended):
    said = json.dumps({'running': running, 'ended': ended}).encode()
    os.pwrite(handle, said, 0)
    os.ftruncate(handle, len(said))


def _settle(handle):
    """What still says that it runs when nobody has the turn ended without its process: now, for all that is known."""
    running, ended = _read(handle)
    if running:
        ended[running.get('what')] = time.time()
    _write(handle, None, ended)
    return ended


def take(project, where, what, made):
    """The turn of a project, for something confirmed at the moment `made`: the handle of its file, locked, that a process keeps. Without
    `where`, that of the list, which goes by the folder that holds it."""
    handle = None
    try:
        if where and place(project) != where:
            raise Refused('gone')
        base = _turns()
        for folder in (os.path.dirname(base), base):
            os.makedirs(folder, mode=0o700, exist_ok=True)
        handle = os.open(os.path.join(base, '{}-{}'.format(*(where or place(os.path.dirname(base))))), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if _settle(handle).get(what, 0) >= made:  # it was confirmed for the project as it was
            raise Refused('done')
        return handle
    except (OSError, Refused) as error:
        if handle is not None:
            os.close(handle)
        raise error if isinstance(error, Refused) else Refused('busy' if isinstance(error, BlockingIOError) else 'turn')


def running():
    """What runs in every project, whoever began it."""
    found, base = [], _turns()
    with suppress(OSError):
        for name in os.listdir(base):
            with suppress(OSError):
                handle = os.open(os.path.join(base, name), os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
                try:
                    said = _read(handle)[0]
                    if said:  # the lock is not touched without a reason: it would look busy for a moment
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        _settle(handle)
                except BlockingIOError:
                    found.append(said)
                finally:
                    os.close(handle)
    return found


def _say(**said):
    with suppress(OSError):  # the panel may be gone
        print(json.dumps(said), flush=True)


def _output(log=None):
    """(a handle to read and to cut, one that only adds) of a file without a name, or of a new `log`, which stays."""
    if log:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with suppress(FileNotFoundError):
            os.unlink(log)  # another may still write in it
        handle = os.open(log, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
        return handle, os.open(log, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC)
    handle, name = tempfile.mkstemp()
    try:
        return handle, os.open(name, os.O_WRONLY | os.O_APPEND | os.O_CLOEXEC)
    finally:
        os.unlink(name)


def _tail(output, kept):
    size = os.fstat(output).st_size
    return os.pread(output, kept, max(0, size - kept)), size > kept


def _cut(output, most, kept):
    """Leaves the end of an output that is too large. What the command says in that instant is lost, where the mark is."""
    with suppress(OSError):
        if os.fstat(output).st_size > most:
            end = _tail(output, kept)[0] + ('\n' + CUT).encode()
            os.pwrite(output, end, 0)
            os.ftruncate(output, len(end))


def _alive(group):
    try:
        os.killpg(group, 0)
    except OSError:
        return False
    return True


def _follow(process, output, order):
    """Waits for the command, and says whether it passed its limit. Then its group is interrupted, so that it can leave things as they
    were; and killed, if that takes too long. This clock stops while the machine sleeps."""
    late = False
    for sign, seconds in ((None, order['seconds']), (signal.SIGINT, order['grace']), (signal.SIGKILL, 5)):
        if sign:
            late = True
            with suppress(OSError):
                os.killpg(process.pid, sign)
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            _cut(output, order['most'], order['kept'])
            with suppress(subprocess.TimeoutExpired):
                process.wait(STEP)
                if not late or not _alive(process.pid):
                    return late
                time.sleep(STEP)
    return late


def _record(said, result, seconds):
    """One line in the log of a project that keeps one. Without it, the action is done all the same."""
    if not os.path.isfile(os.path.join(said['project'], LOG)):
        return
    fields = ['--log={}={}'.format(name, value) for name, value in (('action', said['action']), ('result', result), ('seconds', seconds))]
    with suppress(OSError, subprocess.SubprocessError):
        subprocess.run([sys.executable, str(WRITER), 'action finished', '--root=' + said['project'], '--log-only', *fields] +
                       (['--feature-id=' + said['feature']] if said['feature'] else []),
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)


def main():
    order = json.loads(sys.stdin.buffer.read().decode())  # half of it, of a panel that was killed, runs nothing
    signal.signal(signal.SIGINT, lambda *_: None)  # not ignored: the command would ignore it too
    turn, began, code = order['turn'], time.monotonic(), None
    said, ended = dict(order['running'], since=int(time.time())), _read(turn)[1]
    try:
        _write(turn, said, ended)
        text = tempfile.TemporaryFile()
        text.write(order['text'].encode())
        text.seek(0)
        output, writer = _output(order.get('log'))
    except OSError:
        with suppress(OSError):
            _write(turn, None, ended)
        fcntl.flock(turn, fcntl.LOCK_UN)
        return _say(state='refused', why='system', since=None)
    late = False
    try:
        process = subprocess.Popen(order['command'], cwd=order['folder'], stdin=text, stdout=writer, stderr=subprocess.STDOUT,
                                   start_new_session=True, pass_fds=() if order.get('log') else (turn,))
    except OSError as error:
        os.write(writer, str(error).encode('utf-8', 'replace'))
    else:
        said['pid'] = process.pid
        with suppress(OSError):
            _write(turn, said, ended)
        _say(state='running', since=said['since'], pid=process.pid)
        if order.get('log'):  # it is long, and other things of the project can be done meanwhile
            try:
                code = process.wait(BEGINS)
            except subprocess.TimeoutExpired:
                code = 0
        else:
            late, code = _follow(process, output, order), process.returncode
    state, seconds = 'pass' if code == 0 else 'limit' if late else 'fail', round(time.monotonic() - began, 1)
    end, cut = _tail(output, order['kept'])
    with suppress(OSError):
        _write(turn, None, dict(ended, **{said['what']: time.time()}))
    fcntl.flock(turn, fcntl.LOCK_UN)  # for all that have the handle, as what the command left running
    _say(state=state, seconds=seconds, code=code, output=(CUT if cut else '') + end.decode('utf-8', 'replace'))
    if order['logged']:
        _record(said, 'pass' if state == 'pass' else 'fail', seconds)


if __name__ == '__main__':
    main()
