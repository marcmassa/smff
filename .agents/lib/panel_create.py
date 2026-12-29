"""Creating a project in the panel. `create` answers from a process that can be left behind, and is asked again when each action begins."""
from contextlib import nullcontext
import sys
import threading
import time

import create  # with one that is damaged the panel leaves the module out
from panel_actions import Action
from panel_add import LEFT, SEEN, Looks, apart
from panel_hooks import CLIS
import panel_list
from panel_run import Refused

SECONDS, WAIT, AGAIN = 10, 1, 60  # for a disk to answer; for another question to end; until one that did not answer is asked again with the others
ACTIONS = {  # as those of panel_actions.py
    'create': Action({'text': 'text'}, ('create', '--root={started}', '--folder={project}'), 'panel', 2, logged=False, names='place', turn='list'),
    'create-agree': Action({'digest': 'value', 'by': 'value'}, ('create', '--agree={project}', '--digest={digest}', '--by={by}'), 'panel', 1, whys={3: 'changed'}),
    'create-finish': Action({'clis': 'value'}, ('create', '--finish={project}', '--clis={clis}'), 'panel', 5, True),
    'create-own': Action({}, ('create', '--own={project}'), 'panel', 1)}
ANY = 'order-stop', 'answer', 'remove', 'add'  # what every project lets begin
OVER = 'done', 'ended'
NONE = dict.fromkeys(create.FIELDS)


def _can(said):
    """The actions that a creation asks for now, besides those of ANY."""
    step, clean = said['step'], not said['strange']
    return ['create-own'] * (step not in (None, 'own', *OVER)) + ['create-agree'] * (step == 'agree' and clean and not said['signed']) + [
        'create-finish'] * (step == 'finish' and clean) + ['order'] * bool(said['order']) + ['order-more'] * bool(said['order'] or said['change'])


class Part(Looks):
    """The creations. `last` answers for the rest."""

    def __init__(self, projects, last):
        super().__init__(projects, last)
        self.apart = dict.fromkeys(getattr(last, 'apart', ()), self.run)  # all that takes no turn
        self.silent = {}  # a folder that did not answer -> until when it is not asked with the others
        self.turns = {}  # `place`, or the projects that are asked together -> the turns that they have left: without one that died, the others have their own
        self.whole = threading.Lock()  # one asks for all of them at a time: the next one knows who was silent

    def _create(self, who, *words):
        """What the command says. Each of `turns` has LEFT processes at most: a disk that does not answer holds nobody else."""
        turn, begun = self.turns.setdefault(who, threading.Semaphore(LEFT)), []
        if not turn.acquire(timeout=WAIT):
            return [], 'stuck'

        def rest():
            for process in begun:
                process.wait()
                with self.lock:
                    self.running.discard(process)
            turn.release()
        try:
            return apart([sys.executable, create.__file__, *words], SECONDS, lambda process: (begun.append(process), self._began(process)))[:2]
        finally:
            threading.Thread(target=rest, daemon=True).start()

    def _place(self, text):
        found, why = self._create('place', '--look=' + (text or ''))
        return found[-1] if found else {'folder': None, 'why': 'silent' if why == 'slow' else why, 'warn': None, 'left': []}

    def place(self, text):
        """What `--look` says. Only a place that was free can be confirmed, and only while the same is said of it."""
        said = self._place(text)
        if not said['why']:
            self.seen = dict([*self.seen.items()][-SEEN:], **{said['folder']: said['warn']})
        return said

    def _steps(self, *roots):
        """[what `--step` says of each one]. Without a step it is not known, but for `never`: it is no creation."""
        said, why = self._create(roots, '--step', *roots) if roots else ([], None)
        found = {one['root']: one for one in said}
        for root in roots if why != 'stuck' else ():  # with it nobody was asked
            self.silent.pop(root, None)
            if root not in found:
                self.silent[root] = time.monotonic() + AGAIN
        return [found.get(root) or dict(NONE, root=root, why='silent' if why == 'slow' else why) for root in roots]

    def all(self, project):
        """The creations, or only that of a `project`, which waits for no other disk; and how the person signs."""
        roots = [root for root in self.projects.listed('project', None) if project in (None, root)]
        with nullcontext() if project else self.whole:
            # While a process does not end, who was silent is not asked again.
            late = [] if project else [root for root in roots if root in self.silent and (self.running or self.silent[root] > time.monotonic())]
            found = self._steps(*(root for root in roots if root not in late)) + [dict(NONE, root=root, why='silent') for root in late]
        return {'projects': [dict(one, can=_can(one)) for one in found if not one.get('never')], 'programs': sorted(CLIS), 'name': panel_list.name()}

    def listed(self, kind, root):
        return list(self.seen) if kind == 'place' else self.last.listed(kind, root)

    def _allow(self, action, given, text=None):
        """Refuses what `--step` does not ask for now, in the project and in the folder where it runs, that can be another copy."""
        for root in {given['project'], given.get('folder', given['project'])}:
            [said] = self._steps(root)
            step = said['step']
            now = step and step not in OVER
            if not step and not said.get('never'):
                raise Refused('unsure')
            if (action in ACTIONS or now) and action not in _can(said):
                raise Refused('strange' if said['strange'] else 'begun')
            if given.setdefault('step of ' + root, step) != step or action == 'create-agree' and given['digest'] != said['digest']:
                raise Refused('changed')
            if now and action == 'order-more' and given['order'] != self.last.listed('order', given['project'])[0]:
                raise Refused('changed')  # another page has gone on already
            if now and text is not None and not text.startswith(tuple(filter(None, (said['order'], said['change'])))):
                raise Refused('unasked')

    def add(self, action, given):
        """An empty list gets first the project of the panel, as when one is added."""
        return super().add('add' if action == 'create' else action, given)

    def check(self, action, given):
        if action == 'create':
            folder = given['project']
            said = self._place(folder)
            if said['why'] or (said['folder'], said['warn']) != (folder, self.seen.get(folder)):
                raise Refused('gone')
        elif action not in ANY:
            self._allow(action, given)
        if action == 'create-finish' and not CLIS.issuperset(given['clis'].split(',')):
            raise Refused('value')
        return [] if action in ACTIONS else self.last.check(action, given)

    def run(self, one):
        """An action without a turn, when it begins: only then is its text known."""
        ready = one.ready
        if ready.action not in ANY:
            self._allow(ready.action, ready.given, ready.text)
        return self.last.apart[ready.action](one)

    def tell(self, path, query, said):
        """Nothing: /create says it."""

    def wait(self):
        """For nothing: `stop` ended what it asked."""


DATA = {'/create': ('create', Part.all, 'project'), '/place': ('create', Part.place, 'folder')}
