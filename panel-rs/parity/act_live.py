"""Operator-only loopback check. Both live servers use an isolated HOME and a fake bootstrap."""
import json
import signal
import sys
import time
import unittest

from act import Base, panel, write
from look_live import BINARY, HOST, TOKEN, serve
from post import request
from queue_checks import wait_for


class LiveQueue(Base):
    def ask(self, server, path, body=None, status=200):
        if body is None:
            raw = f'GET {path} HTTP/1.1\r\nHost: {HOST}\r\n{panel.SECRET}: {TOKEN}\r\n\r\n'.encode()
        else:
            raw = request(json.dumps(body).encode(), path)
        response = server.ask(raw)
        self.assertTrue(response.startswith(f'HTTP/1.0 {status} '.encode()), response[:150])
        return json.loads(response.partition(b'\r\n\r\n')[2])

    def test_interruption_and_shared_turn(self):
        data = self.startable()
        write(self.tool, """echo started >> "$HOME/trace"
for ((i=0;i<400;i++)); do test -e "$HOME/release" && break; /bin/sleep .05; done
echo done >> "$HOME/trace"
""")
        trace, release = self.home / 'trace', self.home / 'release'
        with serve([sys.executable, '-B', panel.__file__], self.root) as python, serve([BINARY], self.root) as rust:
            for server in (python, rust):
                self.ask(server, '/data')
                bad = request(json.dumps(data).encode(), '/act', **{panel.SECRET: None})
                self.assertTrue(server.ask(bad).startswith(b'HTTP/1.0 403 '))
            a, b = [self.ask(server, '/act', data) for server in (python, rust)]
            theirs, ours = a.pop('code'), b.pop('code')
            self.assertEqual(a, b)
            self.assertEqual(self.ask(rust, '/act', dict(codes=[theirs]), 409)['why'], 'code')
            another = self.ask(rust, '/act', data)['code']
            try:
                self.ask(rust, '/act', dict(codes=[ours, another]))
                wait_for(trace.exists)
                seen = self.ask(python, '/action?id=' + ours)
                self.assertEqual((seen['state'], seen['command'], seen['output']), ('running', None, None))
                self.ask(python, '/act', dict(codes=[theirs]))
                wait_for(lambda: self.ask(python, '/action?id=' + theirs)['why'] == 'busy')
                rust.process.send_signal(signal.SIGINT)
                time.sleep(.4)
                self.assertIsNone(rust.process.poll())
                rust.process.send_signal(signal.SIGINT)
                rust.process.wait(4)
                self.assertEqual(self.ask(python, '/action?id=' + ours)['state'], 'running')
            finally:
                release.touch()
                if trace.exists():
                    wait_for(lambda: 'done' in trace.read_text())
            self.assertEqual(trace.read_text(), 'started\ndone\n')


if __name__ == '__main__':
    unittest.main()
