"""Loopback only, explicitly run by the operator. Uses the debug build."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import fcntl
import json
import os
import re
import select
import signal
import socket
import subprocess
import sys
import time
import unittest

from look import BINARY, Folders, panel, project, repository, write
from places import Reader
from review import hold_reader
from post import HOST, TOKEN, request


class Live:
    def __init__(self, process):
        self.process = process
        if not select.select([process.stdout], [], [], 10)[0]:
            raise TimeoutError('no startup line')
        line = process.stdout.readline()
        self.address, self.secret = line.split()[1].removeprefix(b'http://').split(b'/#')
        self.port = int(self.address.split(b':')[1])

    def connect(self):
        return socket.create_connection(('127.0.0.1', self.port), timeout=18)

    def wire(self, raw):
        return raw.replace(HOST.encode(), self.address).replace(TOKEN.encode(), self.secret)

    def ask(self, raw):
        with self.connect() as client:
            client.sendall(self.wire(raw))
            try:
                client.shutdown(socket.SHUT_WR)
            except OSError:
                pass
            data = bytearray()
            try:
                while part := client.recv(65536):
                    data.extend(part)
            except ConnectionResetError:
                pass
        return re.sub(rb'\r\nDate: [^\r]+', b'', bytes(data))

    def deadlines(self):
        # Both sockets take longer than one header + body allowance together.
        # The second keeps sending and must not extend its body deadline.
        with self.connect() as slow, self.connect() as valid:
            wire = self.wire(request())
            valid.sendall(wire[:-4])
            slow.sendall(self.wire(request(b'{', **{'Content-Length': 60000})))
            began = time.monotonic()
            header_sent = False
            closed = False
            while time.monotonic() - began < 13:
                age = time.monotonic() - began
                if age >= 5 and not header_sent:
                    valid.sendall(wire[-4:-2])
                    header_sent = True
                if not closed:
                    try:
                        slow.sendall(b' ')
                        if select.select([slow], [], [], 0)[0]:
                            response = slow.recv(512)
                            assert not response.startswith(b'HTTP/1.0 200')
                            closed = True
                    except OSError:
                        closed = True
                    if closed:
                        assert 9 <= age < 13, age
                if age >= 11 and closed:
                    break
                time.sleep(0.1)
            assert closed and header_sent
            valid.sendall(wire[-2:])
            assert valid.recv(512).startswith(b'HTTP/1.0 409 ')


@contextmanager
def serve(cmd, root):
    child = subprocess.Popen([*cmd, '--root', root, '--port', '0'], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    try:
        yield Live(child)
    finally:
        try:
            child.terminate()
            child.wait(timeout=8)
        finally:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait(timeout=2)
            child.stdout.close()


class PageReads(Reader):
    def test_creation_and_peer_details_require_the_secret(self):
        repository(project(self.root), 'https://example.invalid/fake')
        write(self.root / '.git/smff/create.json', json.dumps(dict(version=1, files={}, words='x', git=[])))
        running = dict(id='test', action='start', project=str(self.root), feature='F', state='running',
                       why=None, since=10, seconds=None, pid=123, open=[], what='hidden')
        turn = write(self.kept.parent / 'turns/one', json.dumps(dict(running=running, ended={})))
        fd = os.open(turn, os.O_RDWR)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)

        def get(server, path, authorized):
            header = f'{panel.SECRET}: {TOKEN}\r\n' if authorized else ''
            raw = f'GET {path} HTTP/1.1\r\nHost: {HOST}\r\n{header}\r\n'.encode()
            response = server.ask(raw)
            self.assertTrue(response.startswith(b'HTTP/1.0 200 ' if authorized else b'HTTP/1.0 403 '), response[:70])
            body = response.partition(b'\r\n\r\n')[2]
            if authorized:
                return json.loads(body)
            self.assertEqual(body, b'')

        with serve([sys.executable, '-B', panel.__file__], self.root) as python, serve([BINARY], self.root) as rust:
            for path in ['/place?folder=~/future', '/create', '/action?id=test']:
                for authorized in (False, True):
                    self.assertEqual(get(rust, path, authorized), get(python, path, authorized))
            peers = get(python, '/data', True)['actions']
            self.assertEqual(get(rust, '/data', True)['actions'], peers)


class WireTests(Folders):
    def test_the_oldest_unfinished_body_makes_room(self):
        with serve([BINARY], self.root) as panel, ExitStack() as stack:
            first = stack.enter_context(panel.connect())
            first.sendall(panel.wire(request())[:-1])
            idle = [stack.enter_context(panel.connect()) for _ in range(130)]
            with panel.connect() as client:
                client.settimeout(3)
                client.sendall(panel.wire(request()))
                self.assertTrue(client.recv(512).startswith(b'HTTP/1.0 409 '))
            for old in [first, *idle[:3]]:
                old.settimeout(1)
                try:
                    self.assertEqual(old.recv(1), b'')
                except ConnectionResetError:
                    pass
            self.assertFalse(select.select([idle[3]], [], [], .1)[0])

    def test_headers_have_an_absolute_deadline(self):
        with serve([BINARY], self.root) as panel, panel.connect() as client, panel.connect() as stalled:
            for peer in (client, stalled):
                peer.sendall(b'GET / HTTP/1.1\r\nX-Wait: ')
            start = time.monotonic()
            sent = False
            while time.monotonic() - start < 13:
                # The final read must wait only for the remaining time.
                # Constant traffic alone also passes with a fixed timeout.
                if not sent and time.monotonic() - start >= 5:
                    stalled.sendall(b'x')
                    sent = True
                try:
                    client.sendall(b'x')
                    if not select.select([client], [], [], .1)[0]:
                        continue
                    self.assertEqual(client.recv(512), b'')
                except ConnectionResetError:
                    pass
                self.assertGreaterEqual(time.monotonic() - start, 9)
                self.assertTrue(select.select([stalled], [], [], 2)[0], 'another full timeout after the last byte')
                try:
                    self.assertEqual(stalled.recv(1), b'')
                except ConnectionResetError:
                    pass
                return
            self.fail('each byte extended the header deadline')

    def test_stop_reaps_a_blocked_lookup(self):
        with serve([BINARY], self.root) as panel, panel.connect() as client:
            self.kept.parent.mkdir(parents=True, exist_ok=True)
            os.mkfifo(self.kept)
            client.sendall(panel.wire(request(json.dumps({'folder': str(self.root)}).encode())))
            writer = hold_reader(self.kept)
            try:
                panel.process.terminate()
                self.assertEqual(panel.process.wait(timeout=3), 0)
                with self.assertRaises(BrokenPipeError):
                    os.write(writer, b'x')
            finally:
                os.close(writer)

    def test_posts_and_deadlines(self):
        with serve([sys.executable, '-B', panel.__file__], self.root) as python, serve([BINARY], self.root) as rust:
            for raw in [request(json.dumps({key: str(self.root)}).encode()) for key in ('folder', 'search')] + [
                    request(), request(Origin=None), request(Origin='https://other.invalid'), request(Host='false'),
                    request(**{panel.SECRET: None}), request(**{'Transfer-Encoding': 'chunked'}),
                    request(**{'Content-Type': 'text/plain'}), request(**{'Content-Length': 65537}),
                    request(**{'Content-Length': 4}), request(b'{}' + b' ' * 65534), request(b'\xff'),
                    request(path='/look?x'), request(b'[]'),
                    f'GET /modules HTTP/1.1\r\nHost: {HOST}\r\n{panel.SECRET}: {TOKEN}\r\n\r\n'.encode()]:
                expected = python.ask(raw)
                self.assertTrue(expected.startswith(b'HTTP/1.0 '))
                self.assertEqual(rust.ask(raw), expected, raw[:200])
            with ThreadPoolExecutor(2) as pool:
                for future in [pool.submit(server.deadlines) for server in (python, rust)]:
                    future.result(timeout=32)
        self.assertFalse(self.kept.exists())


if __name__ == '__main__':
    unittest.main()
