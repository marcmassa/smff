"""Private entry to the build's orders.py. Pins arrive on the prompt pipe.
Consume only the header, leaving the original input for orders._text().
"""
from contextlib import suppress
from types import SimpleNamespace
import io
import stat
import threading
import signal
import subprocess
import hashlib
import json
import os
import sys

sys.argv.pop(0)  # -c
sys.path.insert(0, os.path.dirname(sys.argv[0]))
from pathlib import Path
import orders
import order_run
import order_clis
import order_record
import order_new

expected = json.loads(sys.stdin.buffer.readline())


def refuse():
    print('panel: order inputs changed', file=sys.stderr)
    raise SystemExit(2)


def check(key, value):
    if expected.get(key) != value:
        refuse()


original_root = orders._root
original_print = order_clis.print_of
original_brief = order_new.brief
original_find = order_record.find


def directory_id(path):
    item = path.lstat()
    if not stat.S_ISDIR(item.st_mode) or os.path.realpath(path) != str(path):
        refuse()
    return [item.st_dev, item.st_ino]


def root(folder):
    if 'stop' in expected:
        # Only the stop adapter supplies a verified common directory.
        # Keep orders._stop and all its PID, start, command and lock checks.
        project = Path(folder)
        check('folder', [str(project), *directory_id(project)])
        common = Path(expected['stop'][0])
        check('stop', [str(common), *directory_id(common)])
        return project, common, orders.git_state.repository(project, common)
    result = original_root(folder)
    info = result[0].stat()
    check('folder', [str(result[0]), info.st_dev, info.st_ino])
    return result


def program(path):
    return [path, os.path.realpath(path), list(original_print(path))]


def stamp(path):
    value = program(path)
    check('program', value)
    return tuple(value[2])


def brief(folder):
    value = original_brief(folder)
    check('brief', hashlib.sha256(value.encode()).hexdigest())
    return value


def find(common, name):
    if 'stop' in expected:
        check('directory', directory_id(common / 'smff/orders' / name))
    folder, record = original_find(common, name)
    if name == expected.get('order'):
        check('prior', hashlib.sha256(json.dumps(record).encode()).hexdigest())
        del expected['order']  # stop polls for the subsequent end
    return folder, record


# Keep Python's arguments, permissions, stop checks and deadline. Also
# reap the private group when a successful --help left a writer behind.
def help_text(*args):
    original, groups = order_clis.subprocess, []
    def start(*words, **options):
        process = subprocess.Popen(*words, **options)
        groups.append(process)
        return process
    try:
        order_clis.subprocess = SimpleNamespace(Popen=start, DEVNULL=subprocess.DEVNULL)
        return original_help(*args)
    finally:
        order_clis.subprocess = original
        for process in groups:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()


# Order.run normally passes the saved text file straight to the CLI.
# Snapshot it once, verify the unformatted bytes and feed a private pipe.
# A refusal uses Python's normal failed-start cleanup, including its guard.
changed = False


def prompt(path, mode):
    global changed
    changed = True
    length, digest = expected['prompt']
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, mode) as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size != length:
            raise OSError('order text changed')
        data = stream.read(length + 1)
    if hashlib.sha256(data).hexdigest() != digest:
        raise OSError('order text changed')
    return io.BytesIO(data)


def launch(words, *, stdin, **options):
    global changed
    data = stdin.getvalue()
    if program(words[0]) != expected['program']:
        raise OSError('CLI changed')
    changed = False
    process = subprocess.Popen(words, stdin=subprocess.PIPE, **options)

    def send():
        with suppress(BrokenPipeError), process.stdin:
            process.stdin.write(data)
    # Start after fork, so the guard and preexec_fn still run single-threaded.
    # A CLI that never reads cannot delay Order._follow or the deadline.
    try:
        threading.Thread(target=send, daemon=True).start()
    except RuntimeError:
        process.stdin.close()
        process.kill()
    return process


original_teller = orders._teller
def teller(whole):
    tell = original_teller(whole)
    def answer(*args):
        if changed:
            refuse()
        tell(*args)
    return answer


order_run.open = prompt
order_run.subprocess = SimpleNamespace(**(vars(subprocess) | dict(Popen=launch)))
orders._teller = teller
original_help = order_clis._help
order_clis._help = help_text
orders._root = root
order_clis.print_of = stamp
order_new.brief = brief
order_record.find = find
sys.exit(orders.main())
