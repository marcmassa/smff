"""The server of the panel (.agents/lib/panel.py): who can read, what it gives, and what it leaves behind."""
import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from unittest import main, mock

from panel_support import LIB, PanelTest, feature, picture

import panel  # noqa: E402
import panel_git  # noqa: E402
import panel_projects  # noqa: E402
import panel_read  # noqa: E402


class ServerTest(PanelTest):
    def setUp(self):
        super().setUp()
        there = mock.patch.dict(os.environ, {'HOME': str(self.root / 'home'), 'XDG_CONFIG_HOME': str(self.root / 'home/settings'),
                                            'PYTHONDONTWRITEBYTECODE': '1'})  # the Python of macOS writes it in the home
        there.start()
        self.addCleanup(there.stop)
        self.features(feature(1, 'store', 'in_progress'))
        self.spec('F-1-store')
        self.start()

    def listed(self, *folders):
        self.write('settings/smff/panel.json', json.dumps({'version': 1, 'projects': list(map(str, folders))}), self.root / 'home')


class ServedTest(ServerTest):
    """A server that answers, for this project alone."""

    def setUp(self):
        super().setUp()
        self.server = panel.Server(0, self.started())
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(panel_git._RUNNING.update, stopped=False)
        self.addCleanup(self.server.projects.stop)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def started(self):
        """The folder from which the panel is opened."""
        return self.project

    def ask(self, path, method='GET', secret=True, **headers):
        """(code, headers, body). A header can be given twice, with a list."""
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=20)
        self.addCleanup(connection.close)
        connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        headers = dict({'Host': self.server.address}, **({panel.SECRET: self.server.secret} if secret is True else
                                                         {panel.SECRET: secret} if secret else {}), **headers)
        for name, values in headers.items():
            for value in values if isinstance(values, list) else [values]:
                if value is not None:
                    connection.putheader(name, value)
        connection.endheaders()
        said = connection.getresponse()
        return said.status, said.headers, said.read()

    def data(self, path='/data'):
        code, _, body = self.ask(path)
        self.assertEqual(code, 200, body)
        return json.loads(body)['projects']


class AnswerTests(ServedTest):
    def test_r19_a_connection_that_never_ends_its_request_is_closed(self):
        with mock.patch.object(panel, 'SECONDS', 1):
            slow = socket.create_connection(('127.0.0.1', self.server.server_port), timeout=10)
            self.addCleanup(slow.close)
            slow.sendall(b'GET /data HTTP/1.1\r\n')
            began, closed = time.monotonic(), False
            while not closed and time.monotonic() - began < 6:
                time.sleep(0.3)
                try:
                    slow.sendall(b'X: y\r\n')  # each line arrives in time, and the request never ends
                except OSError:
                    closed = True
        self.assertTrue(closed)
        self.assertEqual(len(self.data()), 1)

    def test_r4_a_project_that_is_slow_and_fails_does_not_hold_every_answer(self):
        reads, whole = [], panel_read.read

        def slow(root):
            reads.append(root)
            time.sleep(0.5)
            return dict(whole(root), retry=True)
        with mock.patch.object(panel_read, 'read', slow):
            self.data()
            self.data()
            self.assertEqual(len(reads), 1, 'it is not read again at once')
            root, (stamp, raw, again) = next(iter(self.server.projects.known.items()))
            self.assertGreater(again - time.monotonic(), 4)
            self.server.projects.known[root] = stamp, raw, 0
            self.data()
            self.assertEqual(len(reads), 2, 'and it is when its time comes')

    def test_r4_numbers_that_cannot_be_added_up_are_not_known(self):
        self.write('.git/smff/activity.jsonl', '{{"v": 1, "at": "2025-12-21T12:00:00Z", "event": "faults finished", "caught": {0}, "missed": {0}}}\n'.format('9' * 4300))
        self.assertIn('overview', self.data()[0])
        self.assertEqual(next(one['value'] for one in self.data('/measures')[0]['measures'] if one['id'] == 'faults'), None)

    def test_r1_only_this_machine_can_reach_it(self):
        self.assertEqual(self.server.socket.getsockname()[0], '127.0.0.1')
        with mock.patch.object(socket, 'getfqdn', side_effect=AssertionError('it asks the network')):
            other = panel.Server(0, self.project)
        other.server_close()
        other.projects.wake.set()

    def test_r19_data_without_the_secret_of_this_run_is_refused(self):
        for path in ('/data', '/agents', '/line', '/measures', '/modules', '/data?x=1', '/report?id=x', '/action?id=x', '/spec?project=x&feature=F-1',
                     '/plan?project=x', '/update?project=x', '/difference?project=x&file=y'):
            for secret in (None, '', 'x', self.server.secret[:-1], self.server.secret + 'x', 'ñ'.encode('latin-1')):
                code, _, body = self.ask(path, secret=secret)
                self.assertEqual((code, body), (403, b''), (path, secret))
        self.assertEqual(self.ask('/data?secret=' + self.server.secret, secret=None)[0], 403, 'only in its header')

    def test_r19_another_host_or_origin_is_refused_for_every_address_and_method(self):
        port = self.server.server_port
        ours = 'http://' + self.server.address
        for path in ('/', '/style.css', '/data', '/nothing'):
            for method in ('GET', 'POST', 'OPTIONS', 'BREW'):
                for wrong in ({'Host': 'evil.example'}, {'Host': 'localhost:{}'.format(port)}, {'Host': '127.0.0.1'}, {'Host': None},
                              {'Host': [self.server.address, 'evil.example']}, {'Origin': 'http://evil.example'}, {'Origin': 'null'},
                              {'Origin': [ours, 'http://evil.example']}, {'Origin': 'https://' + self.server.address}):
                    code, headers, body = self.ask(path, method, **wrong)
                    self.assertEqual((code, body), (403, b''), (path, method, wrong))
                    self.assertIsNone(headers['Access-Control-Allow-Origin'])
        self.assertEqual(self.ask('/data', Origin=ours)[0], 200)

    def test_r19_it_only_answers_get_and_a_path_outside_the_table_is_nothing(self):
        for method in ('POST', 'PUT', 'DELETE', 'HEAD', 'OPTIONS'):
            self.assertEqual(self.ask('/data', method)[0], 405, method)
        for path in ('/../lib/panel.py', '/%2e%2e/lib/panel.py', '//etc/passwd', '/index.html', '/app.js/', '/data/', '/feature_list.json',
                     'http://127.0.0.1/../x', '/\\..\\x', '/app.js%00', 'http://[x'):
            code, _, body = self.ask(path)
            self.assertEqual((code, body), (404, b''), path)

    def test_r19_every_answer_lets_the_page_use_only_its_own_files(self):
        pages = self.root / 'pages'
        self.write('index.html', '<!doctype html>', pages)
        with mock.patch.dict(panel.PAGES, {'/': (pages / 'index.html', 'text/html')}):
            code, _, body = self.ask('/', secret=None)
            self.assertEqual((code, body), (200, b'<!doctype html>'), 'the page itself holds no data')
            for path in ('/', '/style.css', '/data', '/nothing'):
                headers = self.ask(path)[1]
                policy = headers['Content-Security-Policy']
                self.assertTrue(policy.startswith("default-src 'none'; script-src 'self'; style-src 'self';"), path)
                self.assertNotIn('unsafe', policy)
                self.assertEqual((headers['X-Content-Type-Options'], headers['Cache-Control'], headers['Referrer-Policy']),
                                 ('nosniff', 'no-store', 'no-referrer'))

    def test_r4_r5_the_data_has_every_project_and_one_that_fails_hides_no_other(self):
        self.listed(self.project, self.root / 'gone')
        before = picture(self.project)
        shop, gone = self.data()
        self.assertEqual((shop['name'], shop['features'][0]['key'], shop['problems']), ('project', 'F-1', []))
        self.assertEqual(shop['moments']['F-1'][-1]['stage'], 'building')
        self.assertNotIn('measures', shop)
        self.assertEqual([problem['code'] for problem in gone['problems']], ['absent'])
        self.assertEqual({'events', 'tests', 'commits'} & set(shop), set(), 'the logs stay here')
        overview = panel_projects.panel_model.overview
        with mock.patch.object(panel_projects.panel_model, 'overview', side_effect=lambda raw: overview(raw) if raw['name'] == 'gone' else {}['x']):
            self.assertEqual([[problem['code'] for problem in one['problems']] for one in self.data()], [['broken'], ['absent']])
        self.assertEqual(picture(self.project), before)

    def test_r4_a_project_is_read_again_only_when_it_changed(self):
        with mock.patch.object(panel_read, 'read', side_effect=panel_read.read) as read:
            self.data()
            self.data()
            self.data('/agents')
            self.assertEqual(read.call_count, 1)
            self.features(feature(1, 'store', 'done'))
            self.assertEqual(self.data()[0]['features'][0]['status'], 'done')
            self.assertEqual(read.call_count, 2)

    def test_r7_how_far_the_framework_is_comes_after_and_never_holds_the_rest(self):
        self.assertIsNone(self.data()[0]['framework'])
        end = time.time() + 10
        while self.data()[0]['framework'] is None and time.time() < end:
            time.sleep(0.05)
        self.assertEqual(self.data()[0]['framework']['state'], 'not known')

    def test_r8_the_history_is_asked_apart_and_the_data_says_when_it_is_another(self):
        before = self.data()[0]
        self.assertNotIn('timeline', before)
        self.assertEqual(self.data('/line'), [{'root': str(self.project), 'timeline': []}])
        self.assertEqual(self.data()[0]['past'], before['past'])
        self.worktree('fix', 'fix/x')
        self.commit('mend', folder=self.root / 'fix')
        self.git('merge', '-q', '--no-ff', '-m', "Merge branch 'fix/x'", 'fix/x')
        self.assertNotEqual(self.data()[0]['past'], before['past'])
        [merge] = self.data('/line')[0]['timeline']
        self.assertEqual((merge['kind'], merge['first'] < merge['at']), ('fix', True))

    def test_r16_the_measures_are_asked_apart_and_the_data_says_when_they_are_others(self):
        before = self.data()[0]['marks']
        [one] = self.data('/measures')
        self.assertEqual((one['root'], one['log'], len(one['measures']), one['failing']), (str(self.project), str(self.project / '.git/smff'), 12, []))
        self.assertEqual(self.data()[0]['marks'], before)
        runs = [dict(v=1, at='2025-12-21T12:0{}:00Z'.format(at), event='tests finished', feature=None, agent='x', suite=suite, tree=None, tests=3,
                     failed=len(names), skipped=0, seconds=1, slowest=[], failures=names) for at, suite, names in (
                         (1, 'unit', ['old']), (2, 'unit', ['test_a', 'test_b']), (3, 'web', []))]
        self.write('tests.jsonl', ''.join(json.dumps(run) + '\n' for run in runs), self.project / '.git/smff')
        self.assertNotEqual(self.data()[0]['marks'], before)
        self.assertEqual(self.data('/measures')[0]['failing'], [{'suite': 'unit', 'test': name} for name in ('test_a', 'test_b')], 'of the last run')

    def test_r18_what_each_project_has_of_the_framework(self):
        self.listed(self.project, self.root / 'gone')
        self.write('.agents/lib/verify.py', '')
        shop, gone = self.data('/modules')
        self.assertEqual((shop['has']['factory'][0], shop['has']['team'][0], gone['has']), (1, 0, None))

    def test_r24_two_folders_of_one_repository_count_their_agents_once(self):
        now, folder = time.time(), self.project / '.git/smff'
        self.write('activity.jsonl', ''.join(json.dumps(dict(v=1, at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now - ago)), feature=None,
                   agent='codex', session='aaaaaaaaaaaa', **said)) + '\n' for ago, said in (
                       (60, {'event': 'turn started'}), (30, {'event': 'agent started', 'id': 'b', 'type': 'worker'}))), folder)
        self.listed(self.project, self.worktree('other', 'feat/other'))
        self.assertEqual([one['overview']['working'] for one in self.data()], [2, 0])
        first, second = self.data('/agents')
        self.assertEqual((len(first['agents']), first['days'][-1], second['agents'], sum(map(bool, second['days']))), (2, 2, [], 0))

    def test_r14_the_agents_of_a_day_and_a_day_that_is_none(self):
        self.assertEqual(self.data('/agents?day=2025-12-21'), [{'root': str(self.project), 'agents': [], 'days': [None] * 14}], 'no log says that nobody was')
        for day in ('', 'x', '2025-13-01', '99999-01-01', '../x'):
            self.assertEqual(self.ask('/agents?day=' + day)[0], 400, day)


class RunTests(ServerTest):
    def begin(self, *args):
        """The command, and the lines that it says first."""
        process = subprocess.Popen([sys.executable, str(LIB / 'panel.py'), '--root', str(self.project), *args], text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
                                   preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))  # `&` leaves it ignored
        self.addCleanup(process.stderr.close)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process, process.stdout.readline()

    def address(self, line):
        self.assertRegex(line, r'^panel: http://127\.0\.0\.1:\d+/#[\w-]{43}\n$')
        return int(line.split(':')[3].split('/')[0]), line.strip().split('#')[1]

    def in_group(self, group):
        said = subprocess.run(['ps', '-A', '-o', 'pgid=,stat=,command='], capture_output=True, text=True, errors='replace').stdout
        return [line for line in said.splitlines() if line.split()[0] == str(group) and 'Z' not in line.split()[1]]

    def test_r1_an_interruption_that_python_drops_stops_it_too(self):
        code = '''import os, signal, sys, weakref
sys.path.insert(0, {!r})
import panel
class Thing: pass
before = panel.Server.service_actions
def dropped(server):
    before(server)
    if not hasattr(server, 'kept'):
        thing = Thing()
        server.kept = weakref.ref(thing, lambda _: [os.kill(os.getpid(), signal.SIGINT), sum(range(1000))])
        del thing  # what its callback raises is only printed
panel.Server.service_actions = dropped
panel.serve(0, {!r})'''.format(str(LIB), str(self.project))
        done = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=20)
        self.assertIn('Exception ignored', done.stderr)
        self.assertIn('panel: stopped', done.stdout)

    def test_r1_it_stops_when_it_is_interrupted_and_leaves_no_process(self):
        slow = self.root / 'bin/git'  # a git that never ends, to be stopped in the middle of a reading
        mark = self.root / 'reading'
        self.write('bin/git', '#!/bin/sh\necho $$ > {}\nexec sleep 300\n'.format(mark), self.root)
        slow.chmod(0o755)
        for how in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with mock.patch.dict(os.environ, {'PATH': '{}:{}'.format(slow.parent, os.environ['PATH'])}):
                process, line = self.begin('--port', '0')
            port, secret = self.address(line)
            connection = http.client.HTTPConnection('127.0.0.1', port, timeout=20)
            connection.request('GET', '/data', headers={panel.SECRET: secret})
            end = time.time() + 10
            while not (mark.exists() and mark.read_text().strip()) and time.time() < end:
                time.sleep(0.02)
            reading = int(mark.read_text())
            process.send_signal(how)
            self.assertEqual(process.wait(10), 0, how)
            connection.close()
            self.assertEqual((self.in_group(process.pid), self.in_group(reading)), ([], []), how)
            self.assertNotIn('Traceback', process.stderr.read())
            mark.unlink()

    def test_r1_the_next_port_when_it_is_taken_and_a_failure_when_it_was_asked_for(self):
        with socket.socket() as busy:
            busy.bind(('127.0.0.1', 0))
            busy.listen()
            taken = busy.getsockname()[1]
            process, line = self.begin('--port', str(taken))
            self.assertEqual((process.wait(10), line), (1, ''))
            self.assertIn('port {} is taken'.format(taken), process.stderr.read())
            with mock.patch.object(panel, 'PORT', taken):
                server = panel.opened(None, self.project)
            self.addCleanup(server.projects.wake.set)
            self.addCleanup(server.server_close)
            self.assertGreater(server.server_port, taken)

    def test_r3_a_list_that_cannot_be_read_is_said_and_nothing_is_served(self):
        self.write('settings/smff/panel.json', '{broken', self.root / 'home')
        process, line = self.begin('--port', '0')
        self.assertEqual((process.wait(10), line), (1, ''))
        self.assertIn('panel.json cannot be read', process.stderr.read())

    def test_r1_the_secret_is_another_each_time_and_is_written_nowhere(self):
        secrets = set()
        before = picture(self.root)
        for _ in range(2):
            process, line = self.begin('--port', '0')
            secrets.add(self.address(line)[1])
            process.terminate()
            process.wait(10)
        self.assertEqual(len(secrets), 2)
        self.assertEqual(picture(self.root), before)


if __name__ == '__main__':
    main()
