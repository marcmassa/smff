"""A panel over a small repository with two invented agent CLIs, for the tests of its orders. No real CLI is ever found."""
import http.client
import json
import os
import threading
import time
from unittest import mock

from orders_support import LIB, OrdersTest  # noqa: F401

import panel  # noqa: E402
from order_processes import same  # noqa: E402
import panel_git  # noqa: E402

FEATURE = {'id': 'F-1', 'name': 'store', 'title': 'The store', 'sdd': True, 'status': 'in_progress'}
RELEASE = 'end = time.time() + 30\nwhile not os.path.exists(os.path.join(ran, "go")) and time.time() < end: time.sleep(0.02)\n'


class PanelOrdersTest(OrdersTest):
    def setUp(self):
        super().setUp()
        self.shop = self.shop.resolve()
        self.write('feature_list.json', json.dumps({'version': 1, 'features': [FEATURE]}))
        self.write('.agents/agentic.json', '{"version": 1}')
        self.write('.agents/lib/activity.py', '')  # it keeps a log
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'features')
        env = dict({name: value for name, value in os.environ.items() if not name.startswith(('CLAUDE', 'CODEX', 'HARNESS_', 'SMFF_'))},
                   HOME=str(self.root / 'home'), XDG_CONFIG_HOME=str(self.root / 'home/settings'), PATH=self.env['PATH'], PYTHONDONTWRITEBYTECODE='1')
        there = mock.patch.dict(os.environ, env, clear=True)
        there.start()
        self.addCleanup(there.stop)
        self.server = self.open()
        self.data()  # as the page does before anything

    def open(self):
        server = panel.Server(0, self.shop)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(panel_git._RUNNING.update, stopped=False)
        self.addCleanup(server.projects.stop)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(self.close, server)
        return server

    @staticmethod
    def close(server):
        server.orders.stop()
        server.orders.wait()

    def ask(self, path, body=None):
        """(code, what it says)."""
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=30)
        self.addCleanup(connection.close)
        headers = {'Host': self.server.address, 'Origin': 'http://' + self.server.address, panel.SECRET: self.server.secret, 'Content-Type': 'application/json'}
        connection.request('POST' if body else 'GET', path, json.dumps(body) if body else None, headers)
        said = connection.getresponse()
        text = said.read()
        return said.status, json.loads(text) if text else None

    def data(self, path='/data'):
        code, said = self.ask(path)
        self.assertEqual(code, 200, said)
        return said

    def orders(self):
        return self.data('/orders')['projects'][0]['orders']

    def confirm(self, action='order', code=200, **given):
        needs = {'order': {'cli': 'claude', 'may': 'read', 'folder': str(self.shop), 'minutes': '5', 'feature': '', 'text': 'Look at it.\nAll of it.'},
                 'order-new': {'cli': 'claude', 'folder': str(self.shop), 'minutes': '5', 'text': 'Sell books.'},
                 'order-more': {'may': 'read', 'minutes': '5', 'text': 'And now?'}, 'order-stop': {}, 'answer': {'text': 'Yes.'}}[action]
        found, said = self.ask('/act', dict(dict(needs, **given), action=action, project=str(self.shop)))
        self.assertEqual(found, code, said)
        return said

    def act(self, action='order', **given):
        """How an action ended for the page: of an order, that its CLI began."""
        code = self.confirm(action, **given)['code']
        self.assertEqual(self.ask('/act', {'codes': [code]})[0], 200)
        end = time.time() + 30
        while True:
            said = self.data('/action?id=' + code)
            if said['state'] not in ('waiting', 'running'):
                return said
            self.assertLess(time.time(), end, said)
            time.sleep(0.02)

    def send(self, action='order', **given):
        """The identifier of an order whose CLI began."""
        said = self.act(action, **given)
        self.assertEqual(said['state'], 'pass', said)
        return json.loads(said['output'])['id']

    def ended(self, name, seconds=25):
        said = super().ended(name, seconds)
        self.wait(lambda: not same(said['pid'], said['since']), name, seconds)  # after its result it leaves its report, and says which
        return self.record(name)

    def one(self, name):
        return self.data('/order?project={}&id={}'.format(self.shop, name))

    def lines(self, event='action finished', most=1):
        """The lines of the activity log of an event, once there are so many."""
        path = self.shop / '.git/smff/activity.jsonl'

        def read():
            said = map(json.loads, path.read_text().splitlines()) if path.exists() else ()
            return [one for one in said if one['event'] == event]
        self.wait(lambda: len(read()) >= most, event)
        return read()
