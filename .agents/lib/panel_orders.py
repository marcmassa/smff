"""The orders in the panel: what is known of each one, the actions that begin, continue and stop them.

An order takes the lock of its folder, never the turn of its project. The panel keeps the other end of a pipe: when it closes, also by a kill, `order`
ends its CLI.
"""
from contextlib import suppress
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

import git_state
import order_clis
import order_left
import order_new
import order_record
from order_follow import PIPE
from order_shown import Clis, asked, orders_in, read
from orders import LONGEST, MINUTES, _minutes
from panel_actions import Action, environment
from panel_decide import entry_of
from panel_files import visible
from panel_open import open_in
from panel_run import Refused

FOLLOWER = str(Path(__file__).with_name('order_follow.py'))
JOINED = '--until-closed={}'.format(PIPE), '--json'
TAIL = 20000  # bytes, from its end, of what a CLI printed

NEW = {'cli': 'cli', 'folder': 'folder', 'minutes': 'value', 'text': 'text'}
WHERE = '--folder={folder}', '--minutes={minutes}'
ACTIONS = {  # as those of panel_actions.py
    'order': Action(dict(NEW, may='may', feature='about'), (
        'order', '--cli={cli}', '--may={may}', *WHERE, '--feature={feature}', *JOINED), 'panel', None),
    'order-new': Action(NEW, (
        'order', '--cli={cli}', '--may=write', *WHERE, '--new-feature', *JOINED), 'panel', None,
        shown=lambda ready: order_new.whole(ready.text.encode(), order_new.brief(ready.given['folder'])).decode()),
    'order-more': Action({'order': 'order', 'may': 'may', 'minutes': 'value', 'text': 'text'}, (
        'order', '--resume={order}', '--folder={folder}', '--may={may}', '--minutes={minutes}', *JOINED), 'panel', None),
    'order-stop': Action({'order': 'order'}, ('order', '--stop={order}', '--folder={project}', '--json'), 'panel', 1)}


class Part:
    """The orders of the projects of the panel. `last` answers for the actions that are not of here."""

    def __init__(self, projects, last):
        self.projects, self.last = projects, last
        projects.worked = self.worked
        self.apart = dict.fromkeys(ACTIONS, self.run)
        self.clis = Clis()
        self.lock, self.closed, self.running = threading.Lock(), False, {}  # its follower -> our end of its pipe

    def _place(self, root):
        """(the folder of the orders of a project, its main copy), or None."""
        known = self.projects.known.get(root)
        if not known or not all(known[1][name] for name in ('git', 'log', 'worktrees')):
            return None
        with suppress(ValueError):
            common = Path(known[1]['log']).parent
            return order_record.place(common), git_state.repository(None, common)

    def orders(self, root):
        there = self._place(root)
        return orders_in(*there) if there else []

    def folders(self, root):
        """Where an order of a project can run, its own folder first."""
        known = self.projects.known.get(root)
        trees = known[1]['worktrees'] if known and known[1]['git'] else []
        return sorted([dict(path=os.path.realpath(tree['path']), name=tree['name'], branch=tree['branch']) for tree in trees if tree['there']],
                      key=lambda one: one['path'] != os.path.realpath(root))

    def all(self):
        """What the page of the orders is given. Two folders of one repository share its orders: they are of the first."""
        if not self.projects.known:
            self.projects.data()
        found, seen = [], set()
        for root in self.projects.listed('project', None):
            there = self._place(root)
            mine = [] if there and there[0] in seen else self.orders(root)
            seen.update(there[:1] if there else ())
            found.append({'root': root, 'folders': self.folders(root), 'orders': mine})
        return {'projects': found, 'clis': self.clis.known(), 'minutes': MINUTES, 'longest': LONGEST}

    def one(self, root, name):
        said = next((one for one in self.orders(root) if one['id'] == name), None) if root in self.projects.listed('project', None) else None
        if said is None:
            return None
        folder = self._place(root)[0] / name
        return dict(said, text=asked(folder, said['new']), reply=read(folder, 'answer.md') if said['answer'] else None,
                    output=read(folder, 'output', TAIL) if said['state'] not in ('running', 'pass') else None)

    def tell(self, path, query, said):
        for one in said['projects'] if said and path in ('/data', '/agents') else ():
            orders = self.orders(one['root']) if one['root'] in self.projects.known else []
            if not orders:
                continue
            if path == '/agents':
                for each in one['agents']:  # by their start
                    each['orders'] = [[its['from'], {'order': its['id'], 'title': its['title'], 'feature': its['feature']}, its['to']] for its in reversed(orders) if its['session'] == each['session']]
            elif one.get('overview'):
                self._left(one, orders)
                later = {each['continues'] for each in orders} - {None}  # its question was answered by going on with it
                titles, own = {each['id']: each['title'] for each in orders}, {(each['id'], each['report']) for each in orders}
                one['reports'] = [dict(each, own=(each['order'], os.path.basename(self.projects.held.get(each['id'], ('',))[0])) in own,
                                       answered=each['answered'] or each['order'] in later, title=titles.get(each['order']) or each['title']
                                       if each['title'].startswith('Answer of ') else each['title']) for each in one['reports']]

    def worked(self, root, raw):
        """`raw`, with a turn for each order whose session its log does not have, and with the end that only the record of an order has."""
        seen, more = {}, []
        for event in raw['events']:
            seen.setdefault(event.get('session'), []).append(event)
        seen.pop(None, None)
        for one in self.orders(root):
            if one['session'] in seen:
                last = [event for event in seen[one['session']] if event['at'] <= (one['to'] or 0) and event['event'] in ('turn started', 'turn finished', 'session finished')][-1:]
                more += [dict(event, event=name, at=one['to']) for event in last if event['event'] == 'turn started' for name in ('turn finished', 'session finished')]
            elif one['session'] and one['from']:
                turn = {'session': one['session'], 'agent': {'claude': 'claude-code'}.get(one['cli'], one['cli']), 'id': None}
                more += [dict(turn, event='session started', at=one['from'])] * (not one['continues']) + [dict(turn, event='turn started', at=one['from'])]
                if one['state'] != 'running':
                    more.append(dict(turn, event='turn finished', at=one['to'] or one['from']))
        return dict(raw, events=sorted(raw['events'] + more, key=lambda event: event['at'])) if more else raw

    def _left(self, one, orders):
        """A feature that an order approved or began waits for the person, whatever its list says."""
        moved = {each['id']: order['to'] for order in reversed(orders) for each in order['moved'] or ()}
        known, features, waiting = self.projects.known[one['root']][1], [], list(one['waiting'])
        for item in one['features']:
            if item['approval'] or item['status'] not in order_left.BEFORE:
                with suppress(OSError, ValueError):
                    entry = entry_of(item['worktree'], item['id'], [os.path.realpath(item['worktree'])])
                    if order_left.left(os.path.dirname(known['log']), item['worktree'], entry) == 'moved':
                        item = dict(item, approval=item['approval'] and dict(item['approval'], stale=True))
                        waiting = [each for each in waiting if (each['kind'], each['feature']) != ('approval', item['key'])] + [
                            {'kind': 'moved', 'feature': item['key'], 'title': item['title'] or item['name'] or item['id'], 'since': moved.get(item['id']),
                             'source': 'log', 'branch': None, 'commit': None}]
            features.append(item)
        one.update(features=features, waiting=waiting)

    def listed(self, kind, root):
        of = {'folder': lambda: [one['path'] for one in self.folders(root)], 'cli': lambda: list(order_clis.CLIS), 'may': lambda: ['read', 'write'],
              'about': lambda: ['', *self.last.listed('feature', root)], 'order': lambda: [one['id'] for one in self.orders(root)]}
        return of[kind]() if kind in of else self.last.listed(kind, root)

    def add(self, action, given):
        if action == 'order':  # the command and the log know a feature by its identifier
            return {'feature': next((item['id'] for item in self.projects.known[given['project']][1]['features'] if item['key'] == given['feature']), '')}
        if action == 'order-more':
            return {'folder': next(one['folder'] for one in self.orders(given['project']) if one['id'] == given['order'])}
        return self.last.add(action, given)

    def check(self, action, given):
        """What the person must know before; `Refused` when it cannot begin."""
        if action not in ACTIONS:
            return self.last.check(action, given)
        orders = self.orders(given['project'])
        one = next((one for one in orders if one['id'] == given.get('order')), {})
        if action == 'order-stop':
            if one.get('state') != 'running' and not one.get('left'):
                raise Refused('over')
            return []
        try:
            _minutes(given['minutes'])
        except ValueError:
            raise Refused('minutes')
        cli, may, folder = one.get('cli') or given['cli'], given.get('may', 'write'), one.get('folder') or given['folder']
        if ('new' if may == 'write' and (action == 'order-new' or one.get('new')) else may) not in self.clis.known()[cli]['may']:
            raise Refused('cli')
        if action == 'order-more' and (one['state'] == 'running' or not one['session']):
            raise Refused('session')
        if any(each['folder'] == folder and (each['state'] == 'running' or each['left']) for each in orders):
            raise Refused('order')
        found = open_in(given['project']) if may == 'write' else []
        if any(each['what'] == 'unfinished' for each in found):
            raise Refused('unfinished')
        return [each for each in found if each['what'] == 'session']

    def ended(self, action, given, said):
        return self.last.ended(action, given, said)

    def run(self, one):
        """What is told of a command: of an order, once its CLI began; of `--stop`, when nothing runs."""
        ready = one.ready
        self.check(ready.action, ready.given)
        with self.lock:
            if self.closed:
                raise Refused('closing')
            pipe = () if ready.action == 'order-stop' else os.pipe()
            try:  # a process of its own follows it
                process = subprocess.Popen([sys.executable, FOLLOWER], env=environment(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                           start_new_session=True, pass_fds=pipe[:1])
                self.running[process] = pipe[1] if pipe else None
            except BaseException:
                for handle in pipe[1:]:
                    os.close(handle)
                raise
            finally:
                for handle in pipe[:1]:
                    os.close(handle)
        with process.stdin, suppress(OSError):
            process.stdin.write(json.dumps(dict({name: getattr(ready, name) for name in ('command', 'folder', 'text', 'action', 'project', 'feature')},
                                                pipe=pipe[0] if pipe else None)).encode())
        said = {'state': 'lost'}  # it ended without a line
        with suppress(ValueError):
            said = json.loads(process.stdout.readline())
            said['output'] = visible(said['output'], True)
        threading.Thread(target=self._rest, args=(process, ready.project), daemon=True).start()
        return said

    def _rest(self, process, project):
        with process.stdout, suppress(OSError):
            process.stdout.read()
        process.wait()
        with self.lock:
            handle = self.running.pop(process, None)
        if handle is not None:
            os.close(handle)
        self.projects.changed(project)  # its files may be others

    def stop(self):
        """Every order that the panel began ends."""
        with self.lock:
            self.closed = True
            for process, handle in self.running.items():
                self.running[process] = None
                if handle is not None:
                    os.close(handle)

    def wait(self):
        """Until they have ended. If it is interrupted, they end all the same."""
        if self.running:
            with suppress(OSError):
                print('panel: stopping the orders that run.', flush=True)
        for process in list(self.running):
            process.wait()


DATA = {'/orders': ('orders', Part.all), '/order': ('orders', Part.one, 'project', 'id')}
