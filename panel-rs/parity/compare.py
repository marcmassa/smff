#!/usr/bin/env python3
"""Asks the panel in Python and the one in Rust the same questions of the same invented projects, and prints each answer that differs.

    compare.py [--rust PROGRAM] [--checkout FOLDER] [--seeds N] [--only NAME] [--show N]

Each address, status, header and body is compared byte by byte. What cannot be the same is left out: the date and the port, the second
in which each one read a project, and how long a verification that runs has lasted. `--checkout`: a checkout of SMFF, to compare the
framework of some projects with its release; without one, no project is.
Use --only views for just the page on an empty project, without creating any commits.
"""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

import framework
import hostile
import invent
import texts

HERE = Path(__file__).resolve().parent
PYTHON = HERE.parents[1] / '.agents/lib/panel.py'
FOUND, COUNT, WRITTEN = [], [0], []  # the last: bodies as each one wrote them, in pairs


class Panel:
    def __init__(self, name, command, env, root):
        self.name = name
        self.errors = tempfile.TemporaryFile()
        self.process = subprocess.Popen([*command, '--root', str(root), '--port', '0'], env=env, stdout=subprocess.PIPE, stderr=self.errors, text=True)
        said = self.process.stdout.readline().split()
        if not said:
            raise RuntimeError(f'{name} failed to start: {self.stop()[1]}')
        self.address, self.secret = said[1].split('/#')
        self.address = self.address.split('//')[1]

    def raw(self, said):
        """All that it answers to these bytes, with its own address and secret in the place of their names."""
        said = said.replace(b'{address}', self.address.encode()).replace(b'{secret}', self.secret.encode())
        with socket.create_connection(self.address.split(':'), timeout=60) as to:
            to.sendall(said)
            found = []
            try:
                while True:
                    part = to.recv(1 << 20)
                    if not part:
                        break
                    found.append(part)
            except ConnectionResetError:
                pass
        return re.sub(rb'\r\nDate: [^\r]*', b'', b''.join(found)).replace(self.address.encode(), b'{address}')

    def ask(self, path):
        return self.raw(b'GET ' + path.encode() + b' HTTP/1.1\r\nHost: {address}\r\nX-Panel-Secret: {secret}\r\n\r\n')

    def stop(self):
        self.process.terminate()
        code = self.process.wait(30)
        self.process.stdout.close()
        self.errors.seek(0)
        return code, self.errors.read().decode('utf-8', 'replace')


def steady(said):
    """A body without what depends on the moment in which it was asked."""
    head, _, body = said.partition(b'\r\n\r\n')
    if said.startswith(b'{"projects"'):  # HTTP/0.9 has no headers
        return re.sub(rb'"(at|seconds)": \d+', b'', said)
    if b'application/json' not in head or not head.startswith(b'HTTP/1.0 200'):
        return said
    found = json.loads(body)
    for one in found.get('projects', ()):
        if 'overview' in one:
            one['at'] = 0
            for kind in ('running', 'interrupted', 'unknown'):
                for each in one['overview']['verification'][kind]:
                    each['seconds'] = 0
    if json.dumps(found) != json.dumps(json.loads(body)):
        # The bytes as they were sent, for how each number and text is written; the length of a time does not change.
        WRITTEN.append(re.sub(rb'("at": )\d+(, "git")|("seconds": )[\d.]+', rb'\1\2\3', body))
        head = re.sub(rb'Content-Length: \d+', b'', head)
    else:
        WRITTEN.append(body)
    return head + b'\r\n\r\n' + json.dumps(found).encode()


def where(one, two, path=''):
    if type(one) is not type(two):
        return [(path, one, two)]
    if isinstance(one, dict):
        found = [] if list(one) == list(two) else [(path + ' keys', list(one), list(two))]
        return found + [each for key in one if key in two for each in where(one[key], two[key], path + '.' + str(key))]
    if isinstance(one, list) and len(one) == len(two):
        return [each for place, (a, b) in enumerate(zip(one, two)) for each in where(a, b, '{}[{}]'.format(path, place))]
    return [] if one == two or one != one and two != two else [(path, one, two)]


def same(what, one, two):
    COUNT[0] += 1
    if one == two:
        return
    try:
        bodies = [json.loads(said.partition(b'\r\n\r\n')[2]) for said in (one, two)]
        names = [each['root'].rsplit('/', 1)[-1] for each in bodies[0].get('projects', ())]
        for path, a, b in where(*bodies) or [('the bytes', one[:300], two[:300])]:
            place = re.match(r'\.projects\[(\d+)\]', path)
            told = (names[int(place[1])] if place else '') + path
            if told not in [one[1] for one in FOUND]:  # the same is seen in many addresses
                FOUND.append((what, told, a, b))
    except (ValueError, IndexError, AttributeError, KeyError):
        FOUND.append((what, '', one, two))


def raws():
    """Requests that a browser would not make."""
    head = b'Host: {address}\r\nX-Panel-Secret: {secret}\r\n'
    lines = [b'GET /data HTTP/1.0', b'GET /data HTTP/0.9', b'GET /data', b'POST /data', b'GET', b'', b'GET / HTTP/2.0', b'GET / HTTP/1', b'GET / HTTP/1.x',
             b'GET / x HTTP/1.1', b'GET / x HTTP/2.1', b'get / HTTP/1.1', b'HEAD / HTTP/1.1', b'POST /data HTTP/1.1', b'PUT / HTTP/1.1', b'OPTIONS * HTTP/1.1',
             b'GET //data HTTP/1.1', b'GET ///data HTTP/1.1', b'GET /data/ HTTP/1.1', b'GET /DATA HTTP/1.1', b'GET /../data HTTP/1.1', b'GET /%64ata HTTP/1.1',
             b'GET http://x/data HTTP/1.1', b'GET http://[::1]/ HTTP/1.1', b'GET http://[::1/ HTTP/1.1', b'GET http://[v1.a]/ HTTP/1.1', b'GET http://[1.2.3.4]/ HTTP/1.1',
             b'GET data HTTP/1.1', b'GET /#data HTTP/1.1', b'GET /?data HTTP/1.1', b'GET /style.css;a HTTP/1.1', b'GET /\xff HTTP/1.1', b'GET\t/\tHTTP/1.1',
             b'GET /\x00 HTTP/1.1', b'  GET / HTTP/1.1', b'GET / HTTP/1.1 ', b'GET /' + b'a' * 65536 + b' HTTP/1.1', b'GET / HTTP/11.1', b'GET / HTTP/01.1',
             b'GET / HTTP/1.12345678901', b'\x16\x03\x01', b'GET /index.html HTTP/1.1', b'GET /..%2fdata HTTP/1.1', b'GET x:/data HTTP/1.1', b'GET 1x:/data HTTP/1.1']
    for line in lines:
        yield line + b'\r\n' + head + b'\r\n'
    for more in (b'', b'Host: x\r\n', b'Host: {address}\r\n', b'Host:{address}\r\n', b'Host:   {address}\r\n', b'Host: {address} \r\n', b'HOST: {address}\r\n',
                 b'Host: {address}\r\nHost: {address}\r\n', b'Host: {address}\r\nOrigin: http://{address}\r\n', b'Host: {address}\r\nOrigin: null\r\n',
                 b'Host: {address}\r\nOrigin: https://{address}\r\n', b'Host: {address}\r\nOrigin: http://{address}/\r\n', b'Host: {address}\r\nOrigin:\r\n',
                 b'Host: {address}\r\nOrigin: http://{address}\r\nOrigin: http://{address}\r\n', b'Host: localhost\r\n', b'Host : {address}\r\n',
                 b' Host: {address}\r\n', b'A: b\r\n Host: {address}\r\n', b'bad line\r\nHost: {address}\r\n', b': x\r\nHost: {address}\r\n',
                 b'From x\r\nHost: {address}\r\n', b'A: b\rHost: {address}\r\n', b'Host: {address}\r\n x\r\n', b'H\xffst: x\r\nHost: {address}\r\n',
                 b'Host: {address}\r\n' + b'A: b\r\n' * 98, b'Host: {address}\r\n' + b'A: b\r\n' * 99, b'Host: {address}\r\nA: ' + b'b' * 65540 + b'\r\n'):
        for line in (b'GET / HTTP/1.1\r\n', b'GET /data-not HTTP/1.1\r\n', b'POST / HTTP/1.1\r\n'):
            yield line + more + b'\r\n'
    for secret in (b'', b'X-Panel-Secret: x\r\n', b'X-Panel-Secret: {secret}x\r\n', b'X-Panel-Secret: \xff\r\n', b'x-panel-secret: {secret}\r\n',
                   b'X-Panel-Secret: x\r\nX-Panel-Secret: {secret}\r\n', b'X-Panel-Secret: {secret} \r\n'):
        for path in (b'/modules', b'/nowhere', b'/agents?day=x'):
            yield b'GET ' + path + b' HTTP/1.1\r\nHost: {address}\r\n' + secret + b'\r\n'
    yield b'GET / HTTP/1.1\nHost: {address}\n\n'


DAYS = ['', 'x', '2025-12-21', '2025-1-1', '2025-02-30', '0001-01-01', '0000-01-01', '9999-12-31', '2025-12-21x', ' 2025-12-21', '%D9%A2025-12-21', '2025-13-01',
        '2024-02-29', '1970-01-01', '1900-01-01', '2025-12-+1', "a'b", '%ff', '2025-12-21&day=x', '3000-01-01', '2025-03-30', '2025-10-26', '20251221', '2025-012-1']


def views(panels):
    """Compare every public file, including the composed index, and the retired paths."""
    sys.path.insert(0, str(PYTHON.parent))
    import panel
    for path in (*panel.PAGES, '/index.html', '/chart.css', '/measures.js', '/text-measures.js', '/measures/../panel/app.js'):
        request = b'GET ' + path.encode() + b' HTTP/1.1\r\nHost: {address}\r\n\r\n'
        expected, actual = (side.raw(request) for side in panels)
        if path in ('/app.js', '/text-act.js'):
            from assets import with_notice
            headers, boundary, body = expected.partition(b'\r\n\r\n')
            body = with_notice(body, path)
            headers = re.sub(rb'Content-Length: \d+', b'Content-Length: %d' % len(body), headers)
            expected = headers + boundary + body
        same(path, expected, actual)
    for path in ('/reports', '/measures'):
        request = b'GET ' + path.encode() + b' HTTP/1.1\r\nHost: {address}\r\n\r\n'
        same(path + ' without secret', *(side.raw(request) for side in panels))
        same(path, *(side.ask(path) for side in panels))


def marks(panels):
    """Only these fields of /data belong to the views."""
    def fields(side):
        body = json.loads(side.ask('/data').partition(b'\r\n\r\n')[2])
        return [(p['root'], p['marks'], 'measured' in p) for p in body['projects']]
    same('marks', *(fields(side) for side in panels))


def compare(panels, roots):
    """Every address of both."""
    def each(path, change=steady):
        WRITTEN.clear()
        said = [change(panel.ask(path)) for panel in panels]
        same(path, *said)
        if len(WRITTEN) == 2:
            same(path + ' as it is written', *WRITTEN)
        return said[0]
    for panel in panels:  # the first time some may be late, and the framework is compared apart
        limit = time.monotonic() + 240
        while time.monotonic() < limit:
            body = json.loads(panel.ask('/data').partition(b'\r\n\r\n')[2])
            if all('overview' in one and 'late' not in one and one['framework'] for one in body['projects']):
                break
            time.sleep(.3)
        else:
            FOUND.append((panel.name, 'it never had every project', [one['root'] for one in body['projects'] if not one.get('framework')], ''))
    data = json.loads(each('/data').partition(b'\r\n\r\n')[2])
    codes = {one['code'] for project in data['projects'] for one in project['problems']}
    states = {project['framework']['state'] for project in data['projects'] if project.get('framework')}
    print('{} projects; problems: {}; frameworks: {}'.format(len(data['projects']), ', '.join(sorted(codes)), ', '.join(sorted(states))))
    for path in ('/line', '/measures', '/modules', '/reports', '/agents', *('/agents?day=' + day for day in DAYS)):
        each(path)
    today = time.time()
    for ago in range(14):
        each('/agents?day=' + time.strftime('%Y-%m-%d', time.localtime(today - ago * 86400)))
    for one in data['projects']:
        for item in one['reports']:
            each('/report?id=' + item['id'])
        for item in one.get('features', ())[:40]:
            each('/spec?project={}&feature={}'.format(quote(one['root']), quote(item['key'], errors='replace')))
    root = quote(str(roots[0]))
    for path in ('/report', '/report?id=', '/report?id=x', '/spec', '/spec?project=' + root, '/spec?feature=F-1', '/spec?project=/&feature=F-1',
                 '/spec?project={}&feature='.format(root), '/spec?feature=F-1&project={}%2f'.format(root), '/data?x=1', '/nowhere'):
        each(path)
    views(panels)
    for said in raws():
        same(said[:120], *(steady(panel.raw(said)) for panel in panels))


def commands(rust, env, folder, projects):
    """The commands of the list: what each one prints, its code and the file that it leaves."""
    env = dict(env, XDG_CONFIG_HOME=str(folder / 'other'))
    home, kept = Path(env['HOME']), folder / 'other/smff/panel.json'
    inner = home / 'code/shop'
    hostile.manifest(inner)
    hostile.manifest(home / 'code/node_modules/x')
    hostile.manifest(home / 'code/.hidden')
    hostile.manifest(home / 'Library/x')
    (home / 'code/link').symlink_to(inner)
    asks = [['--add', projects[0]], ['--add', projects[0], projects[1]], ['--add', inner, str(inner) + '/../shop/'], ['--add', '/'], ['--add', '/nowhere', inner],
            ['--remove', projects[1]], ['--remove', projects[1]], ['--remove', '/nowhere', '/nowhere'], ['--remove', projects[0], inner], ['--find', home],
            ['--find', folder], ['--find', '/nowhere'], ['--find', projects[0]], ['--find', home / 'code/link'], ['--find='], ['--add'], ['--port', 'x'], ['--port', '70000'],
            ['--port', '1', '--find', 'x'], ['x'], ['--fin', home], ['--rem', '/nowhere'], ['--find', 'a', 'b'], ['--add', '--find'], ['--nothing'], ['--port', '-1']]
    files = [None, '{"version": 1, "projects": []}', '{"version": 1, "other": {"a": [1.5, null, "ñ"]}, "projects": ["~/code/shop", "/nowhere"]}', '{"version": 2, "projects": []}',
             '[]', '{', '{"version": 1, "projects": ["relative"]}', '{"version": 1, "projects": [1]}', '{"version": 1, "projects": ["~"]}', '\ufeff{}', ' ' * 1000001,
             '{"version": true, "projects": ["~//code//shop", "~x"]}', '{"version": 1.0, "projects": ["/a\\u0000"]}', '{"projects": []}']
    for text in files:
        for ask in asks if text is None else asks[:12]:
            said = []
            for command in ([sys.executable, str(PYTHON)], [rust]):
                kept.unlink() if kept.exists() else None
                if text is not None:
                    hostile.write(folder / 'other/smff', 'panel.json', text)
                done = subprocess.run([*command, *map(str, ask)], env=env, cwd=str(folder), stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
                errors = re.sub(rb'(?s)^usage:.*\npanel: error', b'panel: error', done.stderr)
                said.append([done.returncode, done.stdout, errors, kept.read_bytes() if kept.exists() else None])
            same('{} with {}'.format(' '.join(map(str, ask)), text and text[:60]), *said)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--rust', default=str(HERE.parent / 'target/release/smff-panel'))
    parser.add_argument('--checkout')
    parser.add_argument('--seeds', type=int, default=6)
    parser.add_argument('--zone', help='the time zone of the machine, as Asia/Kathmandu')
    parser.add_argument('--only')
    parser.add_argument('--show', type=int, default=60)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='panel-parity-') as folder:
        folder = Path(folder).resolve()
        env = dict(os.environ, HOME=str(folder / 'home'), XDG_CONFIG_HOME=str(folder / 'config'), XDG_CACHE_HOME=str(folder / 'cache'), GIT_CONFIG_GLOBAL='/dev/null',
                   PYTHONDONTWRITEBYTECODE='1')
        if args.zone:
            env['TZ'] = os.environ['TZ'] = args.zone
            time.tzset()
        (folder / 'home').mkdir()
        now, made = int(time.time()), {}
        for number, (name, make) in enumerate(hostile.KINDS.items()):
            made[name] = make
        made.update({'text-{}'.format(seed): lambda to, seed: texts.project(to, seed, now) for seed in range(args.seeds)})
        projects = []
        if args.only == 'views':
            root = folder / 'views'
            root.mkdir()
            invent.git(root, 'init', '-q', '-b', 'main')
            projects.append(root)
        for number, (name, make) in enumerate(made.items()):
            if args.only is None or args.only in name:
                (folder / name).mkdir()
                make(folder / name, number)
                projects.append(folder / name)
        if args.only is None:
            projects += [folder / 'gone', folder / 'git-nested/inner', *invent.many(folder, 3)]
            projects += framework.projects(folder, args.checkout) if args.checkout else []
        hostile.write(folder / 'config/smff', 'panel.json', json.dumps({'version': 1, 'projects': [str(one) for one in projects]}))
        before = framework.picture(folder)
        root = args.checkout or projects[0]
        panels = []
        try:
            panels.append(Panel('python', [sys.executable, str(PYTHON)], env, root))
            panels.append(Panel('rust', [args.rust], env, root))
            if args.only == 'views':
                views(panels)
                marks(panels)
            else:
                compare(panels, projects)
        finally:
            ends = [panel.stop() for panel in panels]
        # Known: a request of HTTP/0.9 has no headers to say who asks. Python fails there and says it; both close without an answer.
        same('the end', *((code, re.sub(r"panel: AttributeError: .*'get_all'\n", '', said)) for code, said in ends))
        after = framework.picture(folder)
        for path in sorted(set(before) | set(after)):
            if before.get(path) != after.get(path):
                FOUND.append(('a panel changed', path, before.get(path), after.get(path)))
        if (folder / hostile.RAN).exists():
            FOUND.append(('a program of a project ran', '', '', ''))
        if args.only is None:
            commands(args.rust, env, folder, projects)
    print('{} answers compared, {} differences'.format(COUNT[0], len(FOUND)))
    for one in FOUND[:args.show]:
        print(' ', *(str(part)[:400] for part in one), sep='\n    ')
    return 1 if FOUND else 0


if __name__ == '__main__':
    sys.exit(main())
