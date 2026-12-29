"""One order, from the start of its CLI to its end. orders.py is its command.

This process follows the CLI. A second one, the guard, ends it and writes so if this one is killed, or suspended when the CLI must end.
"""
from contextlib import suppress
import json
import os
import selectors
import signal
import subprocess
import sys
import time

import git_state
import order_clis
import order_files
import order_left
import order_new
import order_record
from order_processes import CLEAN, LAST, Tree, moment

ANSWER = 512 * 1024  # bytes
ENDS = 'pass', 'fail', 'stopped', 'limit', 'cut'
FILES = 1000  # named in the record
LOOK, STEP = 1, 0.2  # seconds between two looks at the processes, and at everything else
CLOCK = getattr(time, 'CLOCK_BOOTTIME', time.CLOCK_MONOTONIC)  # also while the machine sleeps
LATE = CLEAN + LAST + 6  # seconds that this process has to end an order before the guard does
HANG = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)


def clock():
    return time.clock_gettime(CLOCK)


def moment_now():
    return time.strftime(git_state.MOMENT, time.gmtime())


def complain(error):
    with suppress(OSError):
        print('[FAIL] order: {}'.format(visible(str(error))), file=sys.stderr, flush=True)


def visible(text):
    return ''.join(one if one.isprintable() or one in '\n\t' else '\ufffd' for one in text)


def finish(folder, record, root, result, why=None, code=None, answer=None, output=b'', new=None):
    """Whether the record of how an order ended could be written. `new`: what an order of a new feature noted before."""
    record.update(result=result, why=why, code=code, to=moment_now())
    if record.get('may') == 'write':
        order_files.clean(root, complain)
    try:
        files = order_files.changed(root, order_record.read_json(folder, 'start'))
        record.update(files=files[:FILES], more=max(0, len(files) - FILES))
        if why != 'left':
            (order_files.notes() / folder.name).unlink(missing_ok=True)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        complain(error)
        record.update(files=None, more=0)
    if record.get('may') == 'write':
        record.update(order_left.end(folder.parent, folder.name, root))
        if record.get('new'):
            record.update(order_new.end(root, record, new, result == 'pass' and why is None))
    for name, data in (('answer.md', answer and answer.encode('utf-8', 'replace')[:ANSWER].decode('utf-8', 'ignore').encode()),
                       ('output', result != 'pass' and output)):
        if data:
            try:
                order_record.write(folder, name, data)
                record['answer'] = record['answer'] or name == 'answer.md'
            except OSError as error:
                complain(error)
    for _ in range(2):
        try:
            order_record.save(folder, record)
            return True
        except OSError as error:
            complain(error)
            record.update(files=None, answer=False)  # it may fit now
            for name in ('output', 'answer.md', 'start'):
                with suppress(OSError):
                    os.unlink(folder / name)
    return False


def _guard(folder, root, turn, panel, limit, record):
    """The guard: its number, the handle where it is told what runs (`null` ends it), and that of one byte: who reads it writes the end."""
    (hear, tell), (token, once) = os.pipe(), os.pipe()
    os.write(once, b'.')
    os.close(once)
    pid = os.fork()
    if pid:
        os.close(hear)
        return pid, tell, token
    try:
        os.setsid()
        for sign in HANG:
            signal.signal(sign, signal.SIG_IGN)
        os.close(tell)
        nothing = os.open(os.devnull, os.O_RDWR)
        for handle in (0, 1, 2):
            os.dup2(nothing, handle)
        said, rest, wait, due = {'child': None, 'start': None, 'seen': {}}, b'', selectors.DefaultSelector(), None
        for handle in filter(None, (hear, panel)):
            wait.register(handle, selectors.EVENT_READ)

        def tree():
            child = record['child'] or {}
            return Tree(said['child'] or child.get('pid'), said['start'] or moment(child.get('since')), folder,
                        {int(one): start for one, start in said['seen'].items()})

        # What ended, who follows it says how.
        while not (said and due and clock() >= due[2] and tree().runs() and os.read(token, 1)):
            ready = {key.fd for key, _events in wait.select(LOOK)}
            if panel in ready:
                with suppress(BlockingIOError):
                    if not os.read(panel, 65536):
                        wait.unregister(panel)
                        due = due or ('stopped', 'panel', clock() + LATE)
            if clock() >= limit:  # from when it is seen: the machine can have slept
                due = due or ('limit', None, clock() + LATE)
            if hear in ready:
                data = os.read(hear, 65536)
                if not data:
                    due = 'cut', None
                    break
                *whole, rest = (rest + data).split(b'\n')
                if whole:
                    said = json.loads(whole[-1].decode())
        if said:
            with suppress(ValueError):  # the CLI can have changed it
                record = dict(record, **order_record.saved(folder))
            ended = record['result'] in ENDS
            if not ended:
                record.update(result='running', pid=os.getpid(), since=git_state.process_start(os.getpid()))
                with suppress(OSError):
                    order_record.save(folder, record)
            left = not tree().end()
            if not ended:
                finish(folder, record, root, due[0], 'left' if left else due[1])
            if not left:  # what may still run keeps the folder
                order_record.free(turn)
    finally:
        os._exit(0)


class Order:
    def __init__(self, folder, record, root, turn, panel, stopped, new=None):
        self.folder, self.record, self.root, self.turn, self.panel, self.new = folder, record, root, turn, panel, new
        self.heard, self.stopped, self.tree = order_clis.Heard(record['cli']), stopped, None
        self.wait, self.guard, self.told = selectors.DefaultSelector(), None, None
        self.limit = clock() + record['minutes'] * 60

    def _write(self):
        try:
            order_record.save(self.folder, self.record)
        except OSError as error:  # the one of before still says that it runs
            complain(error)

    def _tell(self, said):
        if said != self.told:
            self.told = said
            with suppress(OSError):
                os.write(self.guard[1], json.dumps(said).encode() + b'\n')

    def _look(self):
        with suppress(OSError):  # the next time
            self.tree.look()
        self._tell({'child': self.tree.child, 'start': self.tree.seen.get(self.tree.child), 'seen': self.tree.seen})

    def _hear(self, seconds=0):
        """Takes what the CLI printed, and whether the panel closed. Whether there was something."""
        found = self.wait.select(seconds)
        for key, _events in found:
            try:
                data = os.read(key.fd, 65536)
            except BlockingIOError:
                continue
            except OSError:
                data = b''
            if not data:
                self.wait.unregister(key.fileobj)
            if key.data == 'panel':
                self.stopped += [] if data else ['panel']
            elif data:
                self.heard.add(data, key.data == 'answer')
        return bool(found)

    def _follow(self, process):
        """Until the CLI ends, or must: why it must, or None."""
        look = 0
        while process.poll() is None:
            if self.stopped:
                return 'stopped'
            now = clock()
            if now >= self.limit:
                return 'limit'
            if now >= look:
                self._look()
                look = now + LOOK
            self._hear(STEP)
            if self.heard.session and self.heard.session != self.record['session']:
                self.record['session'] = self.heard.session
                self._write()
        return 'limit' if clock() >= self.limit else None

    def _wait(self):
        with suppress(OSError):
            os.waitpid(self.guard[0], 0)

    def _born(self):
        """In the process that will be the CLI, before it is: the guard and the record know it, or it never begins."""
        pid, now = os.getpid(), moment_now()
        self._tell({'child': pid, 'start': moment(now), 'seen': {}})  # without a guard, SIGPIPE ends it
        order_record.save(self.folder, dict(self.record, child={'pid': pid, 'since': now}))

    def run(self, words, began):
        """Whether the CLI ended well and its record says so. Nothing that it left runs."""
        self.guard = _guard(self.folder, self.root, self.turn, self.panel, self.limit, self.record)
        process, result, why = None, 'fail', None
        try:
            with open(self.folder / 'text', 'rb') as text:
                process = subprocess.Popen(words, cwd=self.root, env=order_clis.environment(self.folder.name), stdin=text,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, pass_fds=(self.turn,),
                                           preexec_fn=self._born)
        except (OSError, subprocess.SubprocessError) as error:
            complain('the CLI did not start: {}'.format(error if isinstance(error, OSError) else 'its record cannot be written'))
        if process:
            since = git_state.process_start(process.pid)
            self.tree = Tree(process.pid, moment(since), self.folder)
            self.record['child'] = {'pid': process.pid, 'since': since}
            self._write()
            for pipe, name in ((process.stdout, 'answer'), (process.stderr, 'rest')):
                os.set_blocking(pipe.fileno(), False)
                self.wait.register(pipe, selectors.EVENT_READ, name)
            if self.panel:
                self.wait.register(self.panel, selectors.EVENT_READ, 'panel')
            began(self.record)
            forced = self._follow(process)
            left = not self.tree.end(between=self._hear)
            if left:
                process.kill()
            with suppress(subprocess.TimeoutExpired):
                process.wait(1)
            for _ in range(1000):  # what is not read yet; a verification may keep it open
                if not self._hear():
                    break
            why = 'left' if left else self.stopped[0] if forced == 'stopped' else None
            result = forced or ('pass' if process.returncode == 0 else 'fail')
        if not os.read(self.guard[2], 1):  # the guard ends it
            self._wait()
            with suppress(ValueError):
                there = order_record.saved(self.folder)
                if there.get('result') in ENDS:
                    self.record.update(there)
                    return False
        code = process.returncode if process else None
        answer = self.heard.end(self.folder / 'last')
        if result == 'pass' and self.heard.failed:
            result = 'fail'
        self.record['session'] = self.heard.session or self.record['session']
        written = finish(self.folder, self.record, self.root, result, why, code, answer, bytes(self.heard.output), self.new)
        with suppress(OSError):
            os.write(self.guard[1], b'null\n')
        os.close(self.guard[1])
        self._wait()
        if why != 'left':
            order_record.free(self.turn)
        return written and result == 'pass'
