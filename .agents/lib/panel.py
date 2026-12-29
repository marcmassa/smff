#!/usr/bin/env python3
"""The panel: a page on this machine that shows the projects of a person; standard library only.

    panel [--port N]                 serve it on 127.0.0.1 until it is interrupted
    panel --add <folder>...          add projects to the list, or take them out with --remove
    panel --look <folder>            say what a folder is
    panel --find <folder>            print the projects under a folder, and add none

The data needs a secret that is made at each start, goes in the address that is printed and is written nowhere.
"""
import argparse
from contextlib import suppress
import errno
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import signal
import socket
import socketserver
import sys
import time
from urllib.parse import parse_qs, urlsplit

import optional
import panel_actions
import panel_add
from panel_decide import Decisions
from panel_files import visible
import panel_list
import panel_look
from panel_projects import Projects
from panel_update import Updates

HOST, PORT, TRIES = '127.0.0.1', 4747, 50
SECRET = 'X-Panel-Secret'
SECONDS = 10  # for a request to arrive whole
FILES = Path(__file__).resolve().parents[1]


def pieces(folder):
    """The files of the page besides index.html: no link, nothing hidden."""
    return sorted(path.name for path in folder.iterdir() if path.suffix in ('.css', '.js') and path.name[0] != '.' and path.is_file() and not path.is_symlink())


def plugged():
    """{name: what its panel_<name>.py has} of the installed modules with one: each adds a view, with its files in .agents/<name>/, and `DATA`, its
    addresses. With `of`, what it gives of a project, a mark in `/data` says when that is another. `Part` and `ACTIONS` add actions, and
    more to other addresses. One that is older or damaged is left out, and the terminal says why."""
    found = {}
    for name in [name for name, entry in optional.catalogue().items() if '.agents/lib/panel_{}.py'.format(name) in entry['paths']]:
        try:
            if (FILES / name).is_symlink():
                raise ValueError('.agents/{} is a link'.format(name))
            one = optional.report(name, 'panel_' + name)
            if one and not isinstance(getattr(one, 'DATA', None), dict):
                raise ValueError('panel_{}.py has no DATA: it is of another version'.format(name))
            found.update({name: one} if one else {})
        except (Exception, SystemExit) as error:  # noqa: BLE001 - whatever its file does when it is read
            print('panel: the module {!r} is left out: {}'.format(name, error), file=sys.stderr, flush=True)
    return found


def served(names):
    """Each address, with its file and its kind: nothing of a request is ever part of a path."""
    found = {'/': (FILES / 'panel/index.html', 'text/html')}
    for start, folder in [('/', FILES / 'panel')] + [('/{}/'.format(name), FILES / name) for name in names]:
        found.update((start + name, (folder / name, 'text/css' if name.endswith('css') else 'text/javascript')) for name in pieces(folder))
    return found


def whole(page, pages):
    """index.html with the files of the other modules, before app.js: it takes the views that they have added by then."""
    more = [('<link rel="stylesheet" href="{}">' if kind == 'text/css' else '<script type="module" src="{}"></script>').format(name)
            for name, (_, kind) in sorted(pages.items(), key=lambda one: one[1][1]) if name.count('/') > 1]
    return page.replace(b'<script', ''.join(one + '\n' for one in more).encode() + b'<script', 1)


PLUGGED = plugged()
PAGES = served(PLUGGED)
for added in PLUGGED.values():
    panel_actions.ACTIONS.update(getattr(added, 'ACTIONS', {}))
HEADERS = {
    'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
                               "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    'X-Content-Type-Options': 'nosniff', 'X-DNS-Prefetch-Control': 'off', 'Referrer-Policy': 'no-referrer', 'Cache-Control': 'no-store',
    'Cross-Origin-Resource-Policy': 'same-origin', 'Cross-Origin-Opener-Policy': 'same-origin'}

# Each address of the data: what gives it, of which part of the server, and the values of the request it takes. None is 404.
DATA = {'/data': ('projects', Projects.data), '/agents': ('projects', Projects.agents, 'day'), '/line': ('projects', Projects.line),
        '/modules': ('projects', Projects.modules),
        '/report': ('projects', Projects.report, 'id'), '/spec': ('decisions', Decisions.spec, 'project', 'feature'), '/tip': ('decisions', Decisions.main, 'project'),
        '/plan': ('updates', Updates.plan, 'project', 'put', 'take'), '/update': ('updates', Updates.update, 'project'),
        '/difference': ('updates', Updates.difference, 'project', 'file'), '/action': ('actions', panel_actions.Actions.one, 'id'),
        **{address: row for one in PLUGGED.values() for address, row in one.DATA.items()}}


class Handler(BaseHTTPRequestHandler):
    timeout = 30  # for each read or write
    server_version, sys_version = 'panel', ''

    def log_message(self, *_):
        """Nothing: an address can hold the name of a project."""

    def setup(self):
        super().setup()
        self.server.arriving[self.connection] = time.monotonic()

    def _arrived(self):
        self.server.arriving.pop(self.connection, None)

    def parse_request(self):
        try:
            return super().parse_request()
        finally:
            self._arrived()

    def finish(self):
        self._arrived()
        super().finish()

    def _ours(self, acts=False):
        """Whether it comes from this page, by its host and its origin. To read, it can say none."""
        hosts, origins = self.headers.get_all('Host') or [], self.headers.get_all('Origin') or []
        return hosts == [self.server.address] and (origins == ['http://' + self.server.address] or not origins and not acts)

    def _secret(self):
        return hmac.compare_digest((self.headers.get(SECRET) or '').encode('utf-8', 'replace'), self.server.secret.encode())

    def _said(self, code, said):
        self._send(code, json.dumps(said, allow_nan=False).encode('ascii'), 'application/json')

    def _send(self, code, data=b'', kind='text/plain'):
        self.send_response(code)
        for name, value in dict(HEADERS, **{'Content-Type': kind + '; charset=utf-8', 'Content-Length': len(data)}).items():
            self.send_header(name, str(value))
        self.end_headers()
        self.wfile.write(data)

    def send_error(self, code, message=None, explain=None):
        """What http.server refuses by itself: a method without an answer, or a broken request."""
        self.close_connection = True
        if getattr(self, 'headers', None) is not None and not self._ours():
            code = 403
        self._send(405 if code == 501 else code)

    def do_GET(self):
        if not self._ours():
            return self._send(403)
        try:
            asked = urlsplit(self.path)
            query = {name: said[0] for name, said in parse_qs(asked.query, keep_blank_values=True).items()}
        except ValueError:
            return self._send(404)
        if asked.path in PAGES:
            path, kind = PAGES[asked.path]
            try:
                return self._send(200, whole(path.read_bytes(), PAGES) if asked.path == '/' else path.read_bytes(), kind)
            except OSError:
                return self._send(404)
        if asked.path not in DATA:
            return self._send(404)
        if not self._secret():
            return self._send(403)
        try:
            part, work, *names = DATA[asked.path]
            said = work(getattr(self.server, part), *map(query.get, names))
            if asked.path == '/data':
                said['actions'] = self.server.actions.told()
            for one in self.server.parts:
                one.tell(asked.path, query, said)
        except (ValueError, OverflowError) as error:
            return self._said(400, {'why': str(error)})
        return self._send(404) if said is None else self._said(200, said)

    def do_POST(self):
        """`/act`, to ask for an action or to run some with their codes, and `/look`. Its body has SECONDS too."""
        work = {'/act': self.server.actions, '/look': self.server.looks}.get(self.path)
        if work is None:
            return self.send_error(501)
        if not self._ours(acts=True) or not self._secret():
            return self._send(403)
        self.server.arriving[self.connection] = time.monotonic()
        asked, wrong = panel_actions.asked(self.headers, self.rfile)
        self._arrived()
        return self._send(wrong) if wrong else self._said(*work.answer(asked))


class Server(ThreadingHTTPServer):
    over = False  # it was interrupted
    daemon_threads = True
    request_queue_size = 128  # a tab asks for twenty files at once; with 5, some were refused

    def __init__(self, port, started):
        super().__init__((HOST, port), Handler)
        self.arriving = {}  # connection -> when it opened, until its request is whole
        self.address, self.secret = '{}:{}'.format(HOST, self.server_port), secrets.token_urlsafe(32)
        self.projects = Projects(started, {name: one.of for name, one in PLUGGED.items() if hasattr(one, 'of')})
        self.updates = Updates(self.projects)
        self.decisions = Decisions(self.projects, self.updates)
        self.parts, last = [], self.decisions  # each one answers for its own actions, and asks the one before for the rest
        for name, one in PLUGGED.items():
            if hasattr(one, 'Part'):
                last = one.Part(self.projects, last)
                setattr(self, name, last)
                self.parts.append(last)
        self.looks = last = panel_add.Looks(self.projects, last)
        self.actions = panel_actions.Actions(last.listed, lambda *asked: last.check(*asked), last.ended, last.add)
        for one in self.parts:
            self.actions.apart.update(one.apart)

    def server_bind(self):
        """Without the name of the host, which http.server would ask the network for."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def service_actions(self):
        """Closes, twice a second, those that take too long: they would use up what the machine lets open."""
        if self.over:
            raise KeyboardInterrupt
        for connection, opened in list(self.arriving.items()):
            if time.monotonic() - opened > SECONDS:
                self.arriving.pop(connection, None)
                with suppress(OSError):
                    connection.shutdown(socket.SHUT_RDWR)

    def handle_error(self, request, client_address):
        """A browser that goes away is no error; anything else is said, without what the request held."""
        error = sys.exc_info()[1]
        if not isinstance(error, (ConnectionError, TimeoutError)):
            panel_actions._tell(error)


def opened(port, started):
    """The server at `port`, which must be free; without one, at the first free from PORT."""
    for tried in [port] if port is not None else range(PORT, PORT + TRIES):
        try:
            return Server(tried, started)
        except OSError as error:
            if error.errno != errno.EADDRINUSE:
                raise ValueError('port {}: {}'.format(tried, error.strerror))
    raise ValueError('port {} is taken'.format(port) if port is not None else
                     'the ports from {} to {} are taken'.format(PORT, PORT + TRIES - 1))


def _interrupt(*_):
    """Python drops what is raised while it frees an object: `service_actions` raises it again."""
    Server.over = True
    raise KeyboardInterrupt


def serve(port, started):
    for name in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):  # the same way out, also when a shell left the first one ignored
        signal.signal(name, _interrupt)
    panel_list.projects(started)  # a list that cannot be read is said here, and not by an empty page
    server = opened(port, started)
    try:
        print('panel: http://{}/#{}\nOnly this machine can open it. Interrupt it (Ctrl-C) to stop.'.format(
            server.address, server.secret), flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        print('\npanel: stopped')
    finally:
        server.server_close()
        server.looks.stop()
        for one in server.parts:
            one.stop()
        try:
            server.actions.stop()
            for one in server.parts:
                one.wait()
        finally:
            server.projects.stop()


def main(argv=None):
    parser = argparse.ArgumentParser(prog='panel', description='A local page that shows your projects.')
    parser.add_argument('--root', default='.', help=argparse.SUPPRESS)
    what = parser.add_mutually_exclusive_group()
    what.add_argument('--port', type=int, help='serve at this port, or fail when it is taken (default: from {})'.format(PORT))
    what.add_argument('--add', nargs='+', metavar='FOLDER', help='add projects to the list')
    what.add_argument('--remove', nargs='+', metavar='FOLDER', help='take projects out of the list')
    what.add_argument('--find', metavar='FOLDER', help='print the projects under a folder')
    what.add_argument('--look', metavar='FOLDER', help='say what a folder is')
    parser.add_argument('--json', action='store_true', help='the same for a program')
    args = parser.parse_args(argv)
    if args.json and args.look is args.find:
        parser.error('--json goes with --look or --find')
    if args.port is not None and not 0 <= args.port <= 65535:
        parser.error('--port goes from 0 to 65535')
    try:
        if args.look is not None or args.find is not None:
            panel_look.answer(args.find if args.look is None else args.look, args.look is None, args.json)
        elif args.add or args.remove:
            listed = panel_list.add(args.add, args.root) if args.add else panel_add.leave(args.remove)
            print('\n'.join(['{}: {} project{}'.format(panel_list.path(), len(listed), '' if len(listed) == 1 else 's')] +
                            ['  ' + visible(kept) for kept in listed]))
        else:
            serve(args.port, args.root)
    except (ValueError, OSError) as error:
        print('[FAIL] panel: {}'.format(error), file=sys.stderr)
        return 3 if isinstance(error, panel_add.Ordered) else 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == '__main__':
    sys.exit(main())
