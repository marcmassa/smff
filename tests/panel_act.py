"""A panel with an invented table of actions, for the tests of what they do: each one runs a script that writes what it was given."""
import http.client
import json
import threading
import time
from unittest import mock

from test_panel_server import ServedTest

import panel  # noqa: E402
import panel_actions  # noqa: E402

Action = panel_actions.Action
ROWS = {
    'try': Action({}, ('try',), 'project'),
    'fail': Action({}, ('fail',), 'project'),
    'slow': Action({}, ('slow',), 'project'),
    'begin': Action({'feature': 'feature'}, ('start', '--feature-id={feature}', '--target=in_progress'), 'project'),
    'say': Action({'who': 'value', 'words': 'text'}, ('say', '--who={who}'), 'project'),
    'loose': Action({'who': 'value'}, ('loose', '{who}'), 'project'),  # a row that is written wrong
    'files': Action({'who': 'value'}, ('files', '--', '{who}'), 'project'),
    'stop': Action({'order': 'order'}, ('stop', '--stop={order}'), 'project'),  # of what this panel does not list
    'undo': Action({'update': 'value'}, ('update-restore', '{project}', '--id={update}'), 'panel'),
}
# Spaces, marks and fillers that look like nothing or like another character.
UNSEEN = '\u3164\u115f\u1160\uffa0\u180e\u034f\ufe0f\u2800\u00a0\u2003\u2028\U000e0100\u17b4\ufff9\U0001d173\U0001d159\u0301\u3000'
SCRIPT = '''#!/bin/bash
ran={}
printf '%s\\n' "$1" >> "$ran/times"
printf '%s\\0' "$@" > "$ran/words"
cat > "$ran/text"
env > "$ran/env"
pwd -P > "$ran/folder"
case "$1" in
fail) printf 'it \\033[31mbreaks\\n' >&2; exit 3 ;;
slow) touch "$ran/began"; while [ ! -e "$ran/go" ]; do sleep 0.02; done; echo whole; touch "$ran/ended" ;;
esac
'''


class ActTest(ServedTest):
    rows = ROWS

    def setUp(self):
        super().setUp()
        rows = mock.patch.dict(panel_actions.ACTIONS, self.rows)
        rows.start()
        self.addCleanup(rows.stop)
        self.ran = self.root / 'ran'
        self.ran.mkdir()
        self.addCleanup(self.rest, self.server)
        self.addCleanup((self.ran / 'go').write_text, '')  # no command waits after its test
        self.script(self.project)
        self.data()

    def script(self, folder):
        self.write('.agents/bootstrap.sh', SCRIPT.format(self.ran), folder)

    def post(self, body, server=None, path='/act', **headers):
        """(code, what it says). A header that is None is not sent."""
        server = server or self.server
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=20)
        self.addCleanup(connection.close)
        connection.putrequest('POST', path, skip_host=True, skip_accept_encoding=True)
        headers = dict({'Host': server.address, 'Origin': 'http://' + server.address, panel.SECRET: server.secret,
                        'Content-Type': 'application/json', 'Content-Length': str(len(body))}, **headers)
        for name, values in headers.items():
            for value in values if isinstance(values, list) else [values]:
                if value is not None:
                    connection.putheader(name, value)
        connection.endheaders(body)
        said = connection.getresponse()
        text = said.read()
        return said.status, json.loads(text) if text else None

    def confirm(self, action, server=None, **given):
        code, said = self.post(dict({'action': action, 'project': str(self.project)}, **given), server)
        self.assertEqual(code, 200, said)
        return said

    def accept(self, *codes, server=None):
        """What is said at once of the actions with these codes."""
        status, said = self.post({'codes': list(codes)}, server)
        self.assertEqual(status, 200, said)
        self.assertEqual([one['id'] for one in said['actions']], list(codes))
        return said['actions']

    def told(self, code, server=None):
        """What the data of the panel says of an action."""
        server = server or self.server
        connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=20)
        self.addCleanup(connection.close)
        connection.request('GET', '/action?id=' + code, headers={'Host': server.address, panel.SECRET: server.secret})
        said = connection.getresponse()
        text = said.read()
        return json.loads(text) if said.status == 200 else None

    def end(self, code, server=None):
        """How it ended: {state, why, output}."""
        limit = time.time() + 20
        while True:
            said = self.told(code, server)
            if said['state'] not in ('waiting', 'running'):
                return {name: said[name] for name in ('state', 'why', 'output')}
            self.assertLess(time.time(), limit, said)
            time.sleep(0.01)

    def act(self, action, **given):
        """How an action that is confirmed ends."""
        code = self.confirm(action, **given)['code']
        self.accept(code)
        return self.end(code)

    def rest(self, server):
        """Nothing that an action began goes on: neither the action nor its line in the log."""
        server.actions.stop()
        for process in server.actions.left:
            process.wait(30)

    def skipped(self, why, code, server=None):
        """It was accepted, and when its turn came nothing ran."""
        before = self.times()
        self.accept(code, server=server)
        self.assertEqual(self.end(code, server), {'state': 'refused', 'why': why, 'output': None})
        self.assertEqual(self.times(), before)

    def times(self):
        path = self.ran / 'times'
        return path.read_text().split() if path.exists() else []

    def words(self):
        return (self.ran / 'words').read_text().split('\0')[:-1]

    def refused(self, why, body, **more):
        """It says why, and nothing ran."""
        before = self.times()
        self.assertEqual(self.post(body, **more), (409, {'why': why}), body)
        self.assertEqual(self.times(), before, body)

    def until(self, name):
        end = time.time() + 10
        while not (self.ran / name).exists():
            self.assertLess(time.time(), end, name)
            time.sleep(0.01)

    def go(self):
        (self.ran / 'go').write_text('')

    def other(self, name='other'):
        folder = self.root / name
        self.manifest(folder)
        self.script(folder)
        return folder

    def second(self):
        """Another panel of the same person."""
        second = panel.Server(0, self.project)
        threading.Thread(target=second.serve_forever, daemon=True).start()
        for end in (second.projects.stop, second.server_close, second.shutdown):
            self.addCleanup(end)
        self.addCleanup(self.rest, second)
        self.addCleanup((self.ran / 'go').write_text, '')
        return second

    def begin(self, action='slow', server=None, **given):
        """The code of an action that has begun."""
        code = self.confirm(action, server, **given)['code']
        self.accept(code, server=server)
        self.until('began')
        return code

    def log(self, lines=0):
        """The lines of the activity log, when there are so many."""
        path, limit = self.project / '.git/smff/activity.jsonl', time.time() + 10
        while True:
            found = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
            if len(found) >= lines:
                return found
            self.assertLess(time.time(), limit, found)
            time.sleep(0.02)
