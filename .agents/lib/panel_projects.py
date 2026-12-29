"""What the panel knows of the projects of its list, and what the page is given of them."""
from contextlib import suppress
import json
import os
import threading
import time
from zlib import crc32

import panel_documents
import panel_framework
from panel_files import Notes
import panel_git
import panel_list
import panel_model
import panel_modules
import panel_read
import panel_swarm

# Projects that are read at once: those that mostly wait for Git; those that are known, whose many files get in the way of each other; and
# those that were slow the last time.
READERS = 4, 1, 1
ASKED = 3  # times that Git is asked of a new one: its reading, and two looks
PATIENCE, AGAIN = 3, 1  # seconds that an answer waits for the reading of a project, and for one that was slow the last time; and that one keeps its place
SHOWN = ('root', 'name', 'at', 'git', 'main', 'cut', 'worktrees', 'features', 'specs', 'branches', 'verifications', 'skipped',
         'clis', 'problems')


class Projects:
    """What the page is given. A project is read again only when its stamp is another, in a thread of its own: a slow one is given
    as it was, with that time in `late`, or as `reading`."""

    def __init__(self, started, marked=None):
        self.started, self.marked = started, marked or {}  # name -> what another module gives of a project: `/data` has a mark of it
        self.known, self.framework = {}, {}  # folder -> (stamp, what was read, when to try again); folder -> how far it is from the release
        self.turns = {}  # folder -> how many actions ended in it
        self.held = {}  # identifier of a report -> its path, what the listing says of it, and its project
        self.shown, self.reading = {}, {}  # folder -> (what it is now or the error, when, how long that took); folder -> its thread
        self.lock, self.wake, self.stopped = threading.Lock(), threading.Event(), False
        self.worked = lambda root, raw: raw  # `raw` with what another module knows of who worked
        self.told = 0  # when `/data` was last given: a question just after takes what it read
        self.rooms, self.times = [threading.Semaphore(many) for many in READERS], {}  # `times` that each folder was read
        self.looking, self.source = threading.Lock(), None  # the checkout that gives the releases, or False
        self.comparing = threading.Thread(target=self._compare, daemon=True)
        self.comparing.start()

    def stop(self):
        """Ends the git commands that run, and waits for the rest: nothing is left behind."""
        self.stopped = True
        panel_git.stop()
        self.wake.set()
        self.comparing.join()

    def origin(self):
        """The Origin of the checkout from which the panel was opened, or None. It is looked for once."""
        with self.looking:
            if self.source is None:
                self.source = panel_framework.origin(self.started) or False
        return self.source or None

    def _compare(self):
        """Compares the framework of each project, apart: the first time it makes a release, which takes some seconds."""
        origin = self.origin()
        while self.wake.wait() and not self.stopped:
            self.wake.clear()
            if origin:
                with suppress(Exception):  # each project says why it could not be made
                    origin.release()
            for root in list(self.known):
                if self.stopped:
                    return
                turn = self.turns.get(root)
                found = origin.state(root) if origin else {
                    'state': 'not known', 'why': 'the panel was not started from a checkout of SMFF'}
                with self.lock:
                    if self.turns.get(root) == turn:
                        self.framework[root] = found

    def changed(self, root):
        """An action ended in a project: what was compared before counts no more, nor what is being compared."""
        with self.lock:
            self.turns[root] = self.turns.get(root, 0) + 1
            self.framework.pop(root, None)
        self.wake.set()

    def _raw(self, root):
        stamp = panel_read.stamp(root)
        known = self.known.get(root)
        began = time.monotonic()
        if known is None or known[0] != stamp or known[1]['retry'] and began > known[2]:
            raw, ended = dict(panel_read.read(root), told={}), time.monotonic()
            self.known[root] = stamp, raw, ended + 10 * (ended - began)  # a slow one that fails never holds the others
            return raw
        return panel_read.look(known[1])

    def _read(self, root, slow):
        os.path.isdir(root)  # a disk that does not answer stays here, and takes no place
        times = self.times[root] = self.times.get(root, 0) + 1
        room, once = self.rooms[2 if slow else times > ASKED], threading.Lock()
        room.acquire()
        leave = threading.Timer(AGAIN if times > ASKED else PATIENCE, lambda: once.acquire(blocking=False) and room.release())
        leave.daemon = True
        leave.start()  # one that stops answering gives its place
        at, began = int(time.time()), time.monotonic()
        try:
            said = self._raw(root)
        except Exception as error:  # noqa: BLE001 - it is shown with the reason
            said = error
        leave.cancel()
        leave.function()
        with self.lock:
            self.shown[root] = said, at, time.monotonic() - began
            del self.reading[root]

    def _one(self, root, raw):
        found, notes = {name: raw[name] for name in SHOWN}, Notes()
        found.update(reports=panel_documents.reports(raw['log'], notes), problems=raw['problems'] + notes.problems)
        known = raw['told']
        if known.get('by') != raw['verifications']:  # `look` changes no more of what it comes from
            past, *marks = (crc32(json.dumps(one).encode()) for one in (panel_model.timeline(raw), *(of(root, raw) for of in self.marked.values())))
            known.update(by=raw['verifications'], told=dict(
                waiting=panel_model.waiting(raw), moments=panel_model.moments(raw), past=past, marks=dict(zip(self.marked, marks))))
        tip = next((branch['tip'] for branch in raw['branches'] if branch['name'] == raw['main']), None)
        found['checks'] = tip in [one['commit'] for one in raw['verifications']['results']] if tip and os.path.isfile(
            os.path.join(root, '.agents/lib/verify.py')) else None  # whether the last commit of the main line has a result
        return dict(found, overview=panel_model.overview(raw), framework=self.framework.get(root), **known['told'])

    def _each(self, work, again=False):
        """([what `work` gives of each project], {folder: what was read of it} without those that could not be), each one read now
        unless it already was. One that fails is shown with the reason, and hides no other."""
        roots, found, raws = panel_list.projects(self.started), [], {}
        with self.lock:
            for gone in {*self.known, *self.shown} - set(roots):
                self.known.pop(gone, None), self.shown.pop(gone, None)
            for root in roots:
                if root not in self.reading and (again or root not in self.shown or time.monotonic() > self.told + 2):
                    slow = self.shown.get(root, (0, 0, 0))[2] > PATIENCE
                    self.reading[root] = threading.Thread(target=self._read, args=(root, slow), daemon=True)
                    self.reading[root].until = time.monotonic() + (AGAIN if slow else PATIENCE)
                    self.reading[root].start()
            readers = [self.reading.get(root) for root in roots]
        for root, reader in zip(roots, readers):
            if reader:
                reader.join(max(0, reader.until - time.monotonic()))
            with self.lock:
                raw, at, _ = self.shown.get(root, (None, None, 0))
                late = reader and self.reading.get(root) is reader
            one = {'root': root, 'name': panel_git.clean(os.path.basename(root)), 'problems': []}
            try:
                if isinstance(raw, Exception):
                    raise raw
                if raw:
                    one, raws[root] = work(root, raw), raw
            except Exception as error:  # noqa: BLE001
                one['problems'] = [{'code': 'broken', 'where': root, 'why': '{}: {}'.format(type(error).__name__, error)}]
            found.append(dict(one, **{'late': at} if late and raw else {'reading': True} if late else {}))
        return found, raws

    def data(self):
        (found, raws), held, now = self._each(self._one, True), {}, int(time.time())
        self.wake.set()
        for one in found:  # two folders of one repository share its reports: they are of the first
            one['reports'] = [said for said in one.get('reports', ()) if said['id'] not in held]
            held.update((said['id'], (said.pop('path'), said, one['root'])) for said in one['reports'])
        self.held, self.told = held, time.monotonic()
        at_work = panel_swarm.settle(raws, {root: [one for one in panel_swarm.swarm(self.worked(root, raw), now=now) if one['working']]
                                            for root, raw in raws.items()})
        homes = [one['home'] for all_ in at_work.values() for one in all_]
        for one in found:
            if one['root'] in raws:
                one['overview']['working'] = homes.count(one['root'])
        return {'projects': found, 'listed': bool(panel_list.listed())}

    def line(self):
        """What happened in each project. It is long and seldom changes: `past` of `/data` is another when it does."""
        return self.apart(lambda root, raw: {'root': root, 'timeline': panel_model.timeline(raw)})

    def apart(self, of):
        """What `of` gives of each project, for an address of its own."""
        return {'projects': self._each(of)[0]}

    def modules(self):
        return dict(panel_modules.drawn(), projects=[{'root': root, 'has': panel_modules.present(root), 'needs': panel_modules.needed(root),
                                                      'can': panel_modules.can(root)}
                                                     for root in panel_list.projects(self.started)])

    def agents(self, day):
        """ValueError for a day that is none."""
        if day is not None:
            panel_swarm.bounds(day)
        read, raws = self._each(lambda root, raw: {'root': root})
        told = panel_swarm.daily({root: self.worked(root, raw) for root, raw in raws.items()}, day)
        return {'projects': [dict(root=one['root'], **told.get(one['root'], {'agents': [], 'days': []})) for one in read]}

    def listed(self, kind, root):
        """The names of a kind that the page was given; none of a kind that is not here."""
        if kind == 'project':
            return panel_list.projects(self.started)
        if kind == 'report':
            return [number for number, (_, said, home) in self.held.items() if home == root and said['ask']]
        known = kind == 'feature' and self.known.get(root)
        return [item['key'] for item in known[1]['features']] if known else []

    def report(self, number):
        if number not in self.held:
            self.data()
        path, said, _ = self.held.get(number, (None, None, None))
        text = path and panel_documents.report(path)
        return None if text is None else dict(said, text=text, answer=panel_documents.answer(path))

    def spec(self, root, key):
        """The texts of a feature, as they are now, of a project of the list; or None."""
        if root not in self.known:
            self.data()
        known = self.known.get(root) if root in panel_list.projects(self.started) else None
        return known and panel_documents.spec(known[1], key)
