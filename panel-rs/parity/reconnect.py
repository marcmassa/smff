"""200 page requests against immediately returning idle readers.

Default: drive both panels' admission and HTTP parsing with pipes, no TCP.
--live: operator only, run the actual listeners on loopback instead.
"""
import asyncio
import io
import select
import subprocess
import sys
import threading
import time
import unittest

from look import BINARY, HERE, panel, project
from places import Reader
from review import process

PAGE = b'GET / HTTP/1.1\r\nHost: 127.0.0.1:99\r\n\r\n'
COUNTS = (130, 200, 300)
PROBE = HERE / 'target/debug/examples/probe'
LIVE = '--live' in sys.argv


def python_reader():
    # Use the real ThreadingHTTPServer dispatch and panel.Handler without
    # binding a port. A page takes 25 ms to arrive after admission.
    stop, output = threading.Event(), threading.Lock()

    class Input(io.BytesIO):
        def readline(self, *args):
            if not self.tell():
                stop.wait(.025 if self.getbuffer().nbytes else panel.SECONDS)
            return super().readline(*args)

    class Client:
        def __init__(self, idle):
            self.idle, self.ok = idle, False

        def settimeout(self, seconds):
            pass

        def makefile(self, *args):
            return Input(b'' if self.idle else PAGE)

        def sendall(self, data):
            self.ok |= data.startswith(b'HTTP/1.0 200 ')

        def shutdown(self, how):
            pass

        def close(self):
            with output:
                print('idle' if self.idle else 'ok' if self.ok else 'lost', flush=True)

    server = object.__new__(panel.Server)
    server.RequestHandlerClass, server.address = panel.Handler, '127.0.0.1:99'
    server.arriving, server.daemon_threads = {}, False
    try:
        for line in sys.stdin:
            server.process_request(Client(line.strip() == 'idle'), ('127.0.0.1', 1))
    finally:
        stop.set()
        server._threads.join()


def offline(command, count):
    with process(command, stdin=subprocess.PIPE, bufsize=0) as child:
        child.stdin.write(b'idle\n' * count)
        lost = returned = 0
        deadline = time.monotonic() + 30
        for _ in range(20):
            child.stdin.write(b'page\n' * 10)
            left = 10
            while left:
                if not select.select([child.stdout], [], [], max(0, deadline - time.monotonic()))[0]:
                    raise TimeoutError('no reply')
                line = child.stdout.readline().strip()
                if line == b'idle':
                    child.stdin.write(b'idle\n')
                    returned += 1
                elif line in (b'ok', b'lost'):
                    lost += line == b'lost'
                    left -= 1
                else:
                    raise RuntimeError(line, child.stderr.read(500))
        child.stdin.close()
        child.stdin = None
        _, error = child.communicate(timeout=12)
        if child.returncode or error:
            raise RuntimeError(child.returncode, error[:500])
        return lost, returned


async def live(server, count):
    """Keep count local connections idle, immediately replacing each one closed."""
    ready, returned = set(), 0

    async def idle(index):
        nonlocal returned
        while True:
            writer = None
            try:
                reader, writer = await asyncio.wait_for(asyncio.open_connection('127.0.0.1', server.port), 3)
                ready.add(index)
                await reader.read()
            except OSError:
                if writer is None:
                    await asyncio.sleep(.01)
            finally:
                if writer:
                    writer.close()
                    returned += 1

    async def page():
        reader, writer = await asyncio.open_connection('127.0.0.1', server.port)
        try:
            writer.write(server.wire(PAGE))
            await writer.drain()
            header, _, body = (await reader.read()).partition(b'\r\n\r\n')
            size = f'Content-Length: {len(body)}'.encode()
            return header.startswith(b'HTTP/1.0 200 ') and body and size in header.split(b'\r\n')
        finally:
            writer.close()

    clients = [asyncio.create_task(idle(i)) for i in range(count)]
    try:
        async with asyncio.timeout(12):
            while len(ready) < count:
                await asyncio.sleep(.01)
        lost = 0
        for _ in range(200):
            try:
                if not await asyncio.wait_for(page(), 3):
                    lost += 1
            except OSError:
                lost += 1
        return lost, returned
    finally:
        for task in clients:
            task.cancel()
        await asyncio.gather(*clients, return_exceptions=True)


class Reconnect(Reader):
    def test_idle_readers(self):
        project(self.root)
        for count in COUNTS:
            for name in ('python', 'rust'):
                with self.subTest(clients=count, panel=name):
                    if LIVE:
                        from look_live import serve
                        command = [sys.executable, '-B', panel.__file__] if name == 'python' else [BINARY]
                        with serve(command, self.root) as server:
                            lost, returned = asyncio.run(asyncio.wait_for(live(server, count), 100))
                    else:
                        command = [sys.executable, '-B', __file__, '--python-reader'] if name == 'python' else [
                            PROBE, '--admission', self.root]
                        lost, returned = offline(command, count)
                    print(f'{name} {count} idle, {returned} reconnects, {lost}/200 lost', flush=True)
                    if name == 'rust':
                        self.assertGreater(returned, 0)
                    self.assertEqual(lost, 0)


if __name__ == '__main__':
    if sys.argv[1:] == ['--python-reader']:
        python_reader()
    else:
        if LIVE:
            sys.argv.remove('--live')
        print('loopback' if LIVE else 'offline pipes', flush=True)
        unittest.main()
