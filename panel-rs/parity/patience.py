#!/usr/bin/env python3
"""What a panel does with time: slow projects, connections that never end, many at once, and an interruption. From outside, with a git
that is slow for some projects and counts its calls, so that both panels are asked the same.

    patience.py [NAME=COMMAND ...]
    patience.py --readers   (socket-free comparison using the debug probe)
    patience.py --readers-live   (same fixtures through HTTP, port zero)
"""
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

import hostile

HERE = Path(__file__).resolve().parent
GIT = shutil.which('git')
SLOW = '''#!/bin/sh
echo x >> "{calls}"
case "$*" in *slow*) [ -e "{gate}" ] || sleep 60;; esac
exec {git} "$@"
'''


class Panel:
    def __init__(self, command, folder, count=2, slow=True):
        self.folder = Path(folder)
        self.gate, self.calls = self.folder / 'gate', self.folder / 'calls'
        hostile.write(self.folder, 'bin/git', SLOW.format(calls=self.calls, gate=self.gate, git=GIT)).chmod(0o755)
        self.projects = [self.folder / name for name in ([*('slow-{}'.format(one) for one in range(count)), 'quick'] if slow else ['quick'])]
        for project in self.projects:
            project.mkdir()
            hostile.manifest(project)
            hostile.features(project, hostile.feature(1, 'one', 'in_progress'))
            hostile.start(project)
        hostile.write(self.folder, 'config/smff/panel.json', json.dumps({'version': 1, 'projects': list(map(str, self.projects))}))
        env = dict(os.environ, HOME=str(folder), XDG_CONFIG_HOME=str(self.folder / 'config'), XDG_CACHE_HOME=str(self.folder / 'cache'), GIT_CONFIG_GLOBAL='/dev/null',
                   PATH='{}:{}'.format(self.folder / 'bin', os.environ['PATH']), PYTHONDONTWRITEBYTECODE='1')
        self.process = subprocess.Popen([*shlex.split(command), '--root', str(self.projects[0]), '--port', '0'], env=env, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler))
        self.address, self.secret = self.process.stdout.readline().split()[1].split('/#')
        self.port = int(self.address.rsplit(':', 1)[1])

    def ask(self, path='/data'):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=60)
        connection.request('GET', path, headers={'X-Panel-Secret': self.secret})
        answer = connection.getresponse()
        body = answer.read()
        connection.close()
        return answer.status, body

    def data(self, path='/data'):
        return json.loads(self.ask(path)[1])['projects']

    def counted(self):
        return self.calls.read_text().count('x')

    def end(self):
        if self.process.poll() is None:
            self.gate.touch()
            self.process.terminate()
        self.process.wait(20)
        self.process.stdout.close()
        self.process.stderr.close()


def timed(work):
    began = time.monotonic()
    found = work()
    return found, time.monotonic() - began


def held(command, folder):
    panel = Panel(command, folder)
    try:
        (one, two, quick), took = timed(panel.data)
        assert took < 5, took
        assert one['reading'] and two['reading'] and 'overview' not in one and one['problems'] == [], one
        assert 'overview' in quick and 'reading' not in quick and 'late' not in quick, quick
        _, took = timed(lambda: panel.data('/line'))
        assert took < 4.5, took
        before = panel.counted()
        panel.data()
        assert panel.counted() - before < 8, 'never two readings of one project at once'
        panel.gate.touch()  # those that sleep are cut after 20 seconds, and the next go on
        limit = time.monotonic() + 60
        while any('reading' in one or 'late' in one or one['git'] is None for one in panel.data()):
            assert time.monotonic() < limit, 'they never end'
            time.sleep(.5)
        panel.gate.unlink()
        hostile.features(panel.projects[0], hostile.feature(1, 'one', 'done'))
        hostile.features(panel.projects[2], hostile.feature(1, 'one', 'done'))
        hostile.commit(panel.projects[0], 'more')
        said, took = timed(panel.data)
        assert took < 5, took
        assert said[0]['overview']['stages']['building'] == 1 and said[2]['overview']['stages']['main'] == 1, 'the last that is known, and what is now'
        assert time.time() - 60 < said[0]['late'] <= time.time(), said[0]['late']
    finally:
        panel.end()


def quiet(command, folder):
    panel = Panel(command, folder, slow=False)
    try:
        panel.data()
        for _ in range(4):
            time.sleep(.3)
            panel.data()
        before = panel.counted()
        for _ in range(5):
            assert panel.data()[0]['overview']['uncommitted'] == 0
        assert panel.counted() == before, 'git is asked again without a change'
        hostile.write(panel.projects[0], 'new.txt', 'x')
        assert panel.data()[0]['overview']['uncommitted'] == 1
        with ThreadPoolExecutor(100) as pool:
            codes = [code for code, _ in pool.map(lambda _: panel.ask('/data'), range(400))]
        assert codes == [200] * 400, 'many at once are all answered'
        assert subprocess.run(['nc', '-z', '-G', '1', socket.gethostname(), str(panel.port)], stderr=subprocess.DEVNULL).returncode or socket.gethostbyname(
            socket.gethostname()).startswith('127.'), 'another address of the machine reaches it'
    finally:
        panel.end()


def endless(command, folder):
    panel = Panel(command, folder, slow=False)
    try:
        some = [socket.create_connection(('127.0.0.1', panel.port), timeout=30) for _ in range(100)]
        some[0].sendall(b'GET /data HTTP/1.1\r\n')
        code, took = timed(lambda: panel.ask('/')[0])
        assert code == 200 and took < 2, 'a hundred that ask nothing hold the page: {}'.format(took)
        began, closed = time.monotonic(), None
        while closed is None and time.monotonic() - began < 20:
            time.sleep(.3)
            try:
                some[0].sendall(b'X: y\r\n')  # each line arrives in time, and the request never ends
            except OSError:
                closed = time.monotonic() - began
        assert closed and 8 < closed < 14, closed
        for one in some[1:]:
            assert one.recv(1) == b'', 'one that asks nothing is closed too'
        for one in some:
            one.close()
    finally:
        panel.end()


def stopped(command, folder):
    for name in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        there = Path(folder) / str(name)
        there.mkdir()
        panel = Panel(command, there, count=1)
        try:
            with ThreadPoolExecutor(1) as pool:
                asks = pool.submit(lambda: panel.ask()[0])
                while 'x' not in (panel.calls.read_text() if panel.calls.exists() else ''):
                    time.sleep(.05)
                time.sleep(.5)
                panel.process.send_signal(name)
                code, took = timed(lambda: panel.process.wait(10))
                assert code == 0 and took < 2, (name, code, took)
                asks.exception()
            assert panel.process.stdout.read().endswith('panel: stopped\n') and 'Traceback' not in panel.process.stderr.read()
            left = subprocess.run(['pgrep', '-f', str(there)], stdout=subprocess.PIPE, text=True).stdout
            assert not left, 'a git command is left behind: ' + left
        finally:
            panel.end()


def main():
    if sys.argv[1:] in (['--readers'], ['--readers-live']):
        from readers import readers
        readers(live=sys.argv[1] == '--readers-live')
        return 0
    rust = HERE.parent / 'target/release/smff-panel'
    panels = [one.split('=', 1) for one in sys.argv[1:]] or [('python', '{} {}'.format(sys.executable, HERE.parents[1] / '.agents/lib/panel.py')), ('rust', str(rust))]
    failed = 0
    with tempfile.TemporaryDirectory(prefix='panel-patience-') as folder, ThreadPoolExecutor(8) as pool:
        asked = []
        for name, command in panels:
            for work in (held, quiet, endless, stopped):
                there = Path(folder).resolve() / name / work.__name__
                there.mkdir(parents=True)
                asked.append((name, work.__name__, pool.submit(work, command, there)))
        for name, what, found in asked:
            error = found.exception()
            failed += error is not None
            print('{:8} {:14} {}'.format(name, what, 'ok' if error is None else repr(error)[:600]), flush=True)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
