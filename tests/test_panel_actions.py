"""Who can act through the panel, and what a request can name (.agents/lib/panel_actions.py and `POST /act`): a request that is
refused runs nothing."""
import json
import os
import socket
import threading
import time
from unittest import main, mock

from panel_support import LIB, feature
from test_panel_server import ServedTest

import panel  # noqa: E402
from panel_act import Action, ActTest, ROWS, UNSEEN  # noqa: E402
import panel_actions  # noqa: E402


class CodeTests(ActTest):
    def test_r1_what_is_confirmed_is_shown_whole_and_only_its_code_runs_it(self):
        said = self.confirm('say', who='Ana', words='one\n$(two)')
        self.assertEqual(self.times(), [], 'to ask runs nothing')
        script = str(self.project / '.agents/bootstrap.sh')
        self.assertEqual({name: value for name, value in said.items() if name != 'code'}, {
            'action': 'say', 'project': str(self.project), 'command': 'bash {} say --who=Ana'.format(script), 'text': 'one\n$(two)', 'hidden': 0, 'minutes': 15,
            'runs': True, 'open': [], 'tasks': None})
        self.assertRegex(said['code'], r'^[\w-]{43}$')
        self.accept(said['code'])
        self.assertEqual(self.end(said['code']), {'state': 'pass', 'why': None, 'output': ''})
        self.assertEqual((self.words(), (self.ran / 'text').read_text()), (['say', '--who=Ana'], 'one\n$(two)'))

    def test_r1_no_action_without_its_code(self):
        code = self.confirm('try')['code']
        for wrong in ('x', '', code[:-1], code + 'x'):
            self.refused('code', {'codes': [wrong]})
            self.refused('code', {'codes': [code, wrong]})
        root = str(self.project)
        for body in ({}, {'action': 'try'}, {'codes': [code], 'action': 'try'}, {'codes': [code], 'project': root}, {'project': root},
                     {'codes': code}, {'codes': []}, {'codes': None}, {'codes': [None]}, {'codes': [[code]]}, {'codes': [code, code]},
                     {'codes': {code: 1}}, {'codes': ['x{}'.format(number) for number in range(panel_actions.KEPT + 1)]},
                     {'action': 'try', 'project': root, 'run': 'yes'}, {'action': 'begin', 'project': root},
                     {'action': 'try', 'project': [root]}, {'action': 'try', 'project': None}):
            self.refused('request', body)
        for name in ('', 'Try', 'update-restore', '__class__', None, ['try'], {'try': 1}):
            self.refused('action', {'action': name, 'project': root})
        self.accept(code)
        self.assertEqual(self.end(code)['state'], 'pass', 'what was refused did not use it')

    def test_r1_a_code_serves_once_also_for_two_that_come_together(self):
        code, said = self.confirm('try')['code'], []
        together = [threading.Thread(target=lambda: said.append(self.post({'codes': [code]}))) for _ in range(12)]
        for one in together:
            one.start()
        for one in together:
            one.join()
        self.assertEqual([(status, one['actions'][0]['id']) for status, one in said], [(200, code)] * 12)
        self.assertEqual((self.end(code)['state'], self.times()), ('pass', ['try']))
        self.assertEqual(self.accept(code)[0]['state'], 'pass', 'a page that lost the answer gets it')
        time.sleep(0.2)
        self.assertEqual(self.times(), ['try'])

    def test_r1_a_code_ends_after_ten_minutes_also_if_the_clock_goes_back(self):
        now = time.time()
        for later, code in ((599, 200), (601, 409), (-5, 409)):
            with mock.patch.object(panel_actions.time, 'time', return_value=now):
                asked = self.confirm('try')['code']
            with mock.patch.object(panel_actions.time, 'time', return_value=now + later):
                self.assertEqual(self.post({'codes': [asked]})[0], code, later)
        self.assertEqual((self.rest(self.server), len(self.times())), (None, 1))
        with mock.patch.object(panel_actions.time, 'time', return_value=now + 2000):
            self.confirm('try')
            self.assertEqual(len(self.server.actions.ready), 1)
        with mock.patch.object(panel_actions.time, 'time', return_value=now + 3000):
            self.confirm('fail')
        self.assertEqual(len(self.server.actions.ready), 1, 'the old ones are not kept')


class RequestTests(ActTest):
    """Another page of the browser, another person of the machine, and a request that is badly made."""

    def nothing(self, status, body=None, **more):
        """Neither to ask nor to run is answered."""
        code = self.confirm('try')['code']
        for each in ([body] if body is not None else [{'codes': [code]}, {'action': 'try', 'project': str(self.project)}]):
            found = self.post(each, **more)
            self.assertEqual(found, (status, None), more)
        self.assertEqual(self.times(), [], more)
        return code

    def test_r3_only_a_request_that_says_that_it_comes_from_this_page(self):
        ours, port = 'http://' + self.server.address, self.server.server_port
        for origin in (None, '', 'null', 'http://evil.example', 'http://localhost:{}'.format(port), 'https://' + self.server.address,
                       ours + '/', ours.upper(), ours + '.evil.example', 'http://127.0.0.1:{}'.format(port + 1), [ours, ours], [ours, 'null']):
            self.nothing(403, Origin=origin)
        for host in (None, 'evil.example:{}'.format(port), 'localhost:{}'.format(port), [self.server.address, 'evil.example']):
            code = self.nothing(403, Host=host)
        self.accept(code)

    def test_r3_only_with_the_secret_of_this_run(self):
        good = self.server.secret
        for secret in (None, '', 'x', good[:-1], good + 'x', 'ñ'.encode('latin-1')):
            self.nothing(403, **{panel.SECRET: secret})

    def test_r3_a_form_or_a_text_of_another_page_is_refused(self):
        for kind in (None, '', 'application/x-www-form-urlencoded', 'text/plain', 'multipart/form-data; boundary=x', 'text/plain; application/json',
                     'application/jsonp', 'application/json, text/plain', ['application/json', 'text/plain']):
            self.nothing(415, **{'Content-Type': kind})
        self.assertEqual(self.post({'action': 'try', 'project': str(self.project)}, **{'Content-Type': 'Application/JSON; charset=utf-8'})[0], 200)

    def test_r3_a_large_body_is_refused_before_it_is_read(self):
        most = panel_actions.LARGEST
        self.assertEqual(most, 64 * 1024)
        for size in (most + 1, 10 ** 12, '9' * 5000):
            self.nothing(413, b'{', **{'Content-Length': str(size)})
        asked = json.dumps({'action': 'say', 'project': str(self.project), 'who': 'Ana', 'words': ''}).encode()
        whole = asked[:-2] + b'x' * (most - len(asked)) + asked[-2:]
        self.assertEqual((len(whole), self.post(whole)[0]), (most, 200))

    def test_r3_a_body_whose_size_is_not_said_well_is_refused(self):
        for size in (None, '', '-1', '+5', '5.0', '0x5', '1_0', 'x', '٣'.encode(), ['5', '5'], ['5', '900'], '5, 5'):
            self.nothing(411, **{'Content-Length': size})
        for how in ('chunked', 'identity', 'gzip, chunked'):
            self.nothing(411, **{'Transfer-Encoding': how})
            self.nothing(411, **{'Transfer-Encoding': how, 'Content-Length': None})

    def test_r3_a_body_that_is_not_an_object_of_json_is_refused(self):
        for body in (b'', b'{', b'action=try', b'[]', b'"try"', b'null', b'5', b'{"code": "\xff"}', b'[' * 60000, b'{"code": 1}{}',
                     b'\xef\xbb\xbf{}', '{"code": "x"}'.encode('utf-16')):
            self.nothing(400, body)

    def raw(self, body, size):
        connection = socket.create_connection(('127.0.0.1', self.server.server_port), timeout=10)
        self.addCleanup(connection.close)
        head = 'POST /act HTTP/1.1\r\nHost: {0}\r\nOrigin: http://{0}\r\n{1}: {2}\r\nContent-Type: application/json\r\nContent-Length: {3}\r\n\r\n'
        connection.sendall(head.format(self.server.address, panel.SECRET, self.server.secret, size).encode() + body)
        return connection

    def test_r3_a_body_that_ends_before_its_size_runs_nothing(self):
        body = json.dumps({'codes': [self.confirm('try')['code']]}).encode()
        connection = self.raw(body, len(body) + 1)
        connection.shutdown(socket.SHUT_WR)
        self.assertTrue(connection.recv(100).startswith(b'HTTP/1.0 400 '))
        self.assertEqual(self.times(), [])

    def test_r3_a_body_that_never_ends_is_closed_and_runs_nothing(self):
        body = json.dumps({'codes': [self.confirm('try')['code']]}).encode()
        with mock.patch.object(panel, 'SECONDS', 1):
            connection, began, closed = self.raw(body, 60000), time.monotonic(), False
            while not closed and time.monotonic() - began < 6:
                time.sleep(0.2)
                try:
                    connection.sendall(b' ')
                except OSError:
                    closed = True
        self.assertTrue(closed)
        self.assertEqual((self.times(), self.server.arriving), ([], {}))

    def test_r3_no_other_address_or_method_acts(self):
        body = {'action': 'try', 'project': str(self.project)}
        for path in ('/', '/data', '/act/', '/act?x=1', '/ACT', '/%61ct', 'http://x/act'):
            self.assertEqual(self.post(body, path=path), (405, None), path)
        for method in ('PUT', 'DELETE', 'HEAD', 'OPTIONS', 'PATCH'):
            self.assertEqual(self.ask('/act', method)[0], 405, method)
        self.assertEqual(self.ask('/act?action=try&project=' + str(self.project))[0], 404)
        self.assertEqual(self.times(), [])


class NameTests(ActTest):
    def test_r3_a_project_that_the_panel_does_not_list_is_refused(self):
        other = self.root / 'other'
        self.manifest(other)
        self.script(other)
        root = str(self.project)
        for name in (str(other), root + '/', root + '/.', root + '/../other', 'project', '.', '', '~', root + '\0', '--help', root.upper()):
            self.refused('name', {'action': 'try', 'project': name})
        self.listed(other)
        self.refused('name', {'action': 'try', 'project': root})
        self.assertEqual(self.post({'action': 'try', 'project': str(other)})[0], 200)

    def test_r3_a_feature_must_be_one_of_that_project_that_the_page_was_given(self):
        other = self.root / 'other'
        self.manifest(other)
        self.features(feature(2, 'cart'), folder=other)
        self.listed(self.project, other)
        for name in ('F-2', 'F-1 ', 'f-1', '', '--target=done', 'F-1\n'):
            self.refused('name', {'action': 'begin', 'project': str(self.project), 'feature': name})
        self.refused('name', {'action': 'begin', 'project': str(other), 'feature': 'F-2'})  # nobody has looked at it yet
        self.data()
        self.assertEqual(self.post({'action': 'begin', 'project': str(other), 'feature': 'F-2'})[0], 200)

    def test_r3_what_the_panel_never_lists_is_refused(self):
        self.refused('name', {'action': 'stop', 'project': str(self.project), 'order': 'o-1'})

    def test_r3_a_list_that_cannot_be_read_lets_nothing_run(self):
        self.write('settings/smff/panel.json', '{broken', self.root / 'home')
        code, said = self.post({'action': 'try', 'project': str(self.project)})
        self.assertEqual(code, 400)
        self.assertIn('panel.json cannot be read', said['why'])

    def test_r3_no_value_acts_as_an_option(self):
        for value in ('--help', '-x', '--who=Eva', '--', '-', '--target=done --force', 'a b\nc', "'; touch x; '", '$(touch x)', '{project}', '*', '\\'):
            self.assertEqual(self.act('say', who=value, words=value)['state'], 'pass')
            self.assertEqual((self.words(), (self.ran / 'text').read_text()), (['say', '--who=' + value], value))
            self.act('files', who=value)
            self.assertEqual(self.words(), ['files', '--', value])
        for value in ('--help', '-x', '--', '-'):
            self.refused('value', {'action': 'loose', 'project': str(self.project), 'who': value})
        self.features(feature(1, 'store'), {'id': '--target=done', 'name': 'x', 'status': 'pending'})
        self.data()
        self.act('begin', feature='--target=done')
        self.assertEqual(self.words(), ['start', '--feature-id=--target=done', '--target=in_progress'])

    def test_r3_a_value_that_no_command_can_take_is_refused(self):
        for value in ('', '  \n', 'a\0b', '\ud800'):
            for given in ({'who': value, 'words': 'x'}, {'who': 'x', 'words': value}):
                self.refused('value', dict(given, action='say', project=str(self.project)))

    def test_r1_r2_what_would_not_be_seen_is_shown_and_the_command_is_the_same_in_a_terminal(self):
        for value in ('Ana', "it's", 'a\u202eb\nc', '\u200b7', 'x\x1b[31m', '¡ñ! $HOME `x` \\', "'\u202e'\\", *('a{}b'.format(one) for one in UNSEEN)):
            command = self.confirm('say', who=value, words='x')['command']
            self.assertTrue(command.isprintable(), ascii(value))
            self.assertFalse([one for one in UNSEEN if one in command], ascii(value))
            for shell in ('bash', 'zsh'):
                if any(os.path.exists(os.path.join(folder, shell)) for folder in os.environ['PATH'].split(os.pathsep)):
                    self.command(shell, '-c', command + ' < /dev/null')
                    self.assertEqual(self.words(), ['say', '--who=' + value], shell)


class TableTests(ServedTest):
    def test_r2_every_command_of_the_table_is_one_of_the_terminal_and_no_value_is_loose(self):
        known = (LIB.parent / 'bootstrap.sh').read_text(encoding='utf-8') + (LIB / 'help.txt').read_text(encoding='utf-8')
        for table in (panel_actions.ACTIONS, {name: ROWS[name] for name in ('undo',)}):
            for name, action in table.items():
                self.assertRegex(known, r'bootstrap\.sh {0} |\n    [a-z|]*\|{0}\)\n'.format(action.command[0]), name)  # the help has no room for `create`
                self.assertRegex(name, r'^[\w.:+-]{1,100}$')
                self.assertIn(action.whose, ('panel', 'project', 'spec'))

    def test_r3_a_row_that_puts_a_text_among_the_words_makes_no_command(self):
        with mock.patch.dict(panel_actions.ACTIONS, {'x': Action({'words': 'text'}, ('x', '--words={words}'), 'project')}):
            self.assertRaises(KeyError, self.server.actions.confirm, {'action': 'x', 'project': str(self.project), 'words': 'a text'})
        self.assertEqual(self.server.actions.ready, {})


if __name__ == '__main__':
    main()
