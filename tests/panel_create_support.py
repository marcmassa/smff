"""A panel over new projects, with invented agent programs, for the tests of what it does while they are created."""
import http.client
import json
import os
import sys
import threading
import time
from unittest import mock

from create_support import FinishTest, write
from orders_support import CLAUDE_HELP, CODEX_HELP, OrdersTest

import panel  # noqa: E402
import panel_git  # noqa: E402


class PanelCreateTest(FinishTest):
    def setUp(self):
        super().setUp()
        self.bin, self.ran = self.root / 'bin', self.root / 'ran'
        self.bin.mkdir()
        self.ran.mkdir()
        (self.bin / 'python3').symlink_to(sys.executable)
        for name, said in (('claude', CLAUDE_HELP), ('codex', CODEX_HELP)):
            OrdersTest.cli(self, name, said)
        OrdersTest.does(self, 'say()')
        env = dict({name: value for name, value in self.env.items() if not name.startswith(('CLAUDE', 'CODEX', 'SMFF_ORDER'))},
                   PATH='{}:/usr/bin:/bin'.format(self.bin), HOME=str(self.root / 'home'))
        there = mock.patch.dict(os.environ, env, clear=True)
        there.start()
        self.addCleanup(there.stop)
        write(self.root / 'plain', '.agents/agentic.json', '{"version": 1}')
        self.listing(self.root / 'plain')
        self.server = self.open()

    def listing(self, *folders):
        write(self.settings, 'smff/panel.json', json.dumps({'version': 1, 'projects': list(map(str, folders))}))

    def open(self):
        server = panel.Server(0, self.root / 'plain')
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def close():
            server.shutdown()
            server.server_close()
            for one in server.parts:
                one.stop()
            server.actions.stop()
            for one in server.parts:
                one.wait()
            for process in server.actions.left:
                process.wait(30)
            server.projects.stop()
            panel_git._RUNNING.update(stopped=False)
        self.addCleanup(close)
        return server

    def ask(self, path, body=None, secret=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=60)
        self.addCleanup(connection.close)
        connection.request('POST' if body else 'GET', path, json.dumps(body) if body else None, {
            'Host': self.server.address, 'Origin': 'http://' + self.server.address, panel.SECRET: self.server.secret if secret is None else secret, 'Content-Type': 'application/json'})
        said = connection.getresponse()
        text = said.read()
        return said.status, json.loads(text) if text else None

    def get(self, path):
        code, said = self.ask(path)
        self.assertEqual(code, 200, said)
        return said

    def one(self, project):
        [said] = self.get('/create?project={}'.format(project))['projects']
        return said

    def confirm(self, action, project, code=200, **given):
        found, said = self.ask('/act', dict(given, action=action, project=str(project)))
        self.assertEqual(found, code, said)
        return said

    def send(self, code):
        """How an action that was confirmed ends."""
        self.assertEqual(self.ask('/act', {'codes': [code]})[0], 200)
        end = time.time() + 60
        while True:
            said = self.get('/action?id=' + code)
            if said['state'] not in ('waiting', 'running'):
                return said
            self.assertLess(time.time(), end, said)
            time.sleep(0.02)

    def act(self, action, project, **given):
        return self.send(self.confirm(action, project, **given)['code'])

    def order(self, project, text, **given):
        self.server.orders.all()
        return self.confirm('order', project, cli='claude', may='write', folder=str(project), minutes='20', feature='', text=text, **given)

    def calls(self):
        path = self.ran / 'calls'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def refused(self, why, code):
        said = self.send(code)
        self.assertEqual((said['state'], said['why'], self.calls()), ('refused', why, []))

    def shown(self, *names):
        """New projects, in the list."""
        projects = [self.project(name) for name in names]
        self.listing(self.root / 'plain', *projects)
        self.get('/data')
        return projects
