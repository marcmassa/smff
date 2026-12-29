"""Updating from the panel: the plan of each project against what the main line of the checkout exports, the update to undo, the
files that are different and what must be true for a change to begin.

To look runs nothing of a project. Where an agent CLI was rendered, only the project's own program says what a render would change:
the plan is whole after the action `plan`. The page names only what it was given here, and a file is taken, or an update undone,
only while it is as shown.
"""
import hashlib
import os
from pathlib import Path
import tempfile
import time

import inventory
import optional
from optional import MANIFEST
import panel_actions
from panel_files import visible, why
import panel_git
import panel_modules
from panel_open import SAID, STOPS, open_in
from panel_run import Refused, recent
import safe_fs

LARGEST = 200000  # bytes of a file whose difference is shown, and characters of that difference
FILES = {'replace': 'change', 'add': 'new', 'remove': 'gone', 'conflict': 'different'}
BLOCKED = ('symlink in path', 'parent is not a directory', 'not a regular file')  # why nothing can be written there
# What each action waits for. Undoing is what repairs an unfinished update.
WAITS = {'plan': (), 'modules-plan': (), 'update': STOPS, 'modules': STOPS, 'take': STOPS, 'keep': STOPS, 'undo': tuple(what for what in STOPS if what != 'unfinished')}
NEWER = 'plan', 'modules-plan', 'update', 'modules'  # what is not done in a newer project
# Neither the settings of the person nor those of a repository around the temporary folder change a difference.
DIFF = ('-c', 'core.attributesFile=/dev/null', '-c', 'core.autocrlf=false', 'diff', '--no-index', '--no-ext-diff', '--no-textconv',
        '--no-color', '--text', '-U3', '--', 'project', 'smff')


def _file(path, **more):
    return dict({'path': path, 'shown': visible(path)}, **more)


def _modules(change, *names):
    """What a plan or a journal says of a change of modules, as it can be shown."""
    return {name: panel_actions._shown_in(change[name]) for name in names or ('come', 'leave', 'commands')}


def _said(error):
    return visible(why(error, SAID))


class Updates:
    """`projects` is what the panel knows of them (panel_projects.py)."""

    def __init__(self, projects):
        self.projects = projects
        self.given = {}  # (kind of names, project) -> those that the page was given the last time
        self.rendered = {}  # project -> (when, what the action `plan` said of it)

    def listed(self, kind, root):
        """The names of a kind that the page was given for a project."""
        if kind in ('release', 'plan', 'modules', 'before modules', 'modules plan', 'update', 'through', 'take', 'keep', 'different', 'current'):
            return self.given.get((kind, root), [])
        return self.projects.listed(kind, root)

    def _give(self, root, **names):
        self.given.update({(kind, root): listed for kind, listed in names.items()})

    def check(self, action, given):
        """What is open, before an action. Refused when it cannot begin now: to ask, and again when its turn comes."""
        if action not in WAITS:
            return []
        found = open_in(given['project'])
        for one in found:
            if one['what'] in WAITS[action]:
                raise Refused(one['what'])
        if 'release' in given:
            try:
                folder = self.projects.origin().release()[1]
            except (ValueError, AttributeError):
                raise Refused('release')
            if given['release'] != str(folder):
                raise Refused('moved')
            if action in NEWER and self.projects.origin().state(given['project'])['newer']:
                raise Refused('ahead')
        return found

    def ended(self, action, given, said):
        """What a plan said is kept until something else is done in its project; one that was cut is no plan. A command of an update says its
        result when all is done, also if its time was over just then."""
        self.rendered.pop(given['project'], None)
        if action not in ('plan', 'modules-plan'):
            self.projects.changed(given['project'])
        if action in WAITS and said['state'] == 'limit' and panel_actions.result(said['output']):
            said['state'] = 'pass'
        if action in ('plan', 'modules-plan') and said['state'] == 'pass':
            plan = panel_actions.result(said['output'])
            if plan is None:
                said.update(state='fail', why='large')
            else:
                self.rendered[given['project']] = time.time(), plan

    @staticmethod
    def _typed(root, *words):
        return panel_actions.whole('bash', str(panel_actions.HERE / '.agents/bootstrap.sh'), *words, root)

    def _begin(self, root):
        """(what every answer has, the paths of the release or None). `why`, when there is no plan: `checkout` (the panel was not opened from
        one), `folder` (it is gone), `release` (it cannot be made), `origin` (it is SMFF itself), `record` (it has none), `ahead` (it is
        newer) or `plan`. `command`, what solves `folder` or `record`."""
        found = {'project': root, 'open': open_in(root), 'why': None, 'said': None, 'commit': None, 'release': None}
        origin = self.projects.origin()
        if origin is None:
            return dict(found, why='checkout'), None
        if not os.path.isdir(root):
            return dict(found, why='folder', open=[], command=self._typed(root, 'panel', '--remove')), None
        try:
            commit, folder, shipped = origin.made()
        except ValueError as error:
            return dict(found, why='release', said=_said(error)), None
        found.update(commit=commit, release=str(folder))
        try:
            if origin.own(root):
                return dict(found, why='origin'), None
            return (found, shipped) if origin.readable(root, shipped)[0] else (
                dict(found, why='record', command=self._typed(root, 'update-adopt')), None)
        except (OSError, ValueError) as error:
            return dict(found, why='plan', said=_said(error)), None

    def _actions(self, root, found, names=None):
        """What `update-plan` says now without a render, for these modules. The page is given its different files, and what can be done with
        each one after an update."""
        said = optional.gate('fleet', 'update').plan_update(root, found['release'], modules=names)
        document = inventory.load(root)
        known = {*document['files'], *(document['conflicts'] if isinstance(document.get('conflicts'), list) else ())}  # as `update-keep` knows them
        different = [_file(item['path'], reason=item['reason'], take=item['new'] is not None and item['reason'] not in BLOCKED,
                           keep=item['path'] in known) for item in said['actions'] if item['action'] == 'conflict']
        self._give(root, release=[found['release']], **{name: [one['path'] for one in different if one.get(name, True)]
                                                        for name in ('different', 'take', 'keep') if names is None})
        return said, different

    @staticmethod
    def _wanted(root, release, put, take):
        """The modules that a project would have with those of `put` and without those of `take`, names with a comma between them, and what
        the page is told of them. One that is put brings those that it needs, and one that is taken takes those that need it."""
        modules, before = optional.catalogue(release), optional.selection(root, release)
        every = list(modules)
        come, leave = ([name for name in (text or '').split(',') if name] for text in (put, take))
        optional._valid(come + leave, dict.fromkeys(every, {}), 'the change')  # by their names alone: what they need is added here
        come += [need for name in come for need in modules[name].get('needs', ())]
        leave += [name for name in every if {*modules[name].get('needs', ())} & {*leave}]
        had = every if before is None else before
        names = [name for name in every if name in {*had, *come} - {*leave}]
        needs = [dict(panel_modules.asks(root, name, release), module=name) for name in leave if name in had]
        return names, {'list': ','.join(names) or 'none', 'can': panel_modules.can(root, release), 'needs': [one for one in needs if one['by']],
                       'about': {name: {key: entry[key] for key in ('purpose', 'commands')} for name, entry in modules.items()}}

    def plan(self, root, put=None, take=None):
        """What an update would do in a project, by files; or, with `put` or `take`, a change of its modules. Without a `why`, a `plan` that is
        None needs the action `plan` first; then it has the generated files that somebody edited. `unsure`: nobody knows whether it is newer.
        None for one that is not listed."""
        if root not in self.projects.listed('project', root):
            return None
        found, shipped = self._begin(root)
        found.update(plan=None, files={name: [] for name in FILES.values()}, clis=[], edited=None, notes=[], unsure=False, **{'from': None, 'to': None})
        change = (put, take) != (None, None)
        kind = 'modules plan' if change else 'plan'
        self._give(root, **{kind: []})
        if not shipped:
            return found
        try:
            update = optional.gate('fleet', 'update')
            newer, names = self.projects.origin().state(root)['newer'], None
            if newer:
                return dict(found, why='ahead')
            if change:
                names, found['modules'] = self._wanted(root, found['release'], put, take)
                before = {*self.listed('before modules', root), *self.listed('modules', root)}
                self._give(root, **{'modules': [found['modules']['list']], 'before modules': before})
                if found['modules']['needs']:
                    return dict(found, why='needs')
            said, different = self._actions(root, found, names)
            if change:
                found['modules'].update(_modules(said['modules']), also=sum(
                    item['action'] in ('replace', 'add', 'remove') and item['path'] != MANIFEST and not item['reason'].startswith('module ')
                    for item in said['actions']))
            for item in said['actions']:
                if item['action'] in ('replace', 'add', 'remove'):
                    found['files'][FILES[item['action']]].append(_file(item['path']))
            found['files']['different'] = different
            found.update(unsure=newer is None, clis=optional.gate('fleet', 'update_render').rendered(Path(root), quiet=True),
                         **{name: visible(said[name]) for name in ('from', 'to')})
            found['notes'] = [visible(note) for note in update.notes(
                Path(root), Path(found['release']), dict(said, render={'clis': found['clis']}))]
            at, asked = self.rendered.get(root, (0, {})) if found['clis'] else (time.time(), {'render': {'clis': [], 'edited': {}}})
            if recent(at, time.time()):
                del said['plan_digest']
                digest = update.sealed(dict(said, render=asked['render']))['plan_digest']
                if asked.get('plan_digest', digest) == digest and asked['render']['clis'] == found['clis']:  # of the project as it is
                    found.update(plan=digest, edited=[_file(path) for path in sorted(asked['render']['edited'])])
                    self._give(root, **{kind: [digest]})
        except Exception as error:  # noqa: BLE001 - a damaged project says why it has no plan
            found.update(why='plan', said=_said(error))
        return found

    def update(self, root):
        """The last update of a project, which can be undone, and its different files now."""
        if root not in self.projects.listed('project', root):
            return None
        found, shipped = self._begin(root)
        found.update(last=None, different=[])
        try:
            if found['why'] not in ('plan', 'folder'):  # its files can be read
                found['last'] = self._last(root)
            last = found['last']
            self._give(root, update=[last['id']] if last else [], through=[last['through']] if last else [])
            if shipped and not any(one['what'] == 'unfinished' for one in found['open']):
                found['different'] = self._actions(root, found)[1]
        except Exception as error:  # noqa: BLE001
            found.update(why='plan', said=_said(error))
        return found

    @staticmethod
    def _last(root):
        """What to undo: the first that is unfinished; or the newest update, with what was accepted after it; or, without one, the first
        that was accepted. `through` is the last that goes with it."""
        journals = optional.report('fleet', 'update_journal')
        found = journals._updates(Path(root)) if journals else []
        if not found:
            return None
        halfway = [place for place, (_, journal) in enumerate(found) if journal['state'] == 'started']
        first = halfway[0] if halfway else max([place for place, (folder, _) in enumerate(found) if not folder.name.startswith('accept-')] or [0])
        folder, journal = found[first]
        return {'id': folder.name, 'through': found[-1][0].name, 'shown': visible(folder.name), 'state': journal['state'],
                'at': journals._when(folder) // 10 ** 9,
                'from': visible(str(journal.get('from'))), 'to': visible(str(journal.get('to'))),
                'files': [_file(item['path']) for item in journal['actions']],
                'modules': _modules(journal['modules'], 'come', 'leave') if journal.get('modules') else None,
                'generated': [_file(item['path']) for item in journal.get('generated', ())],
                'accepted': [_file(item['path']) for _, later in found[first + 1:] for item in later['actions']]}

    def difference(self, root, path):
        """What a different file has in the project and in SMFF. `kind`: `text`, or `binary`, `large` or `blocked` (a link, below one, or no
        file). `current` says which text of the project it was, for `take`. ValueError `moved` when the main line is another."""
        if path not in self.listed('different', root) or root not in self.projects.listed('project', root):
            return None
        commit, folder = self.projects.origin().release()
        if [str(folder)] != self.listed('release', root):
            raise ValueError('moved')
        found = dict(_file(path, take=path in self.listed('take', root)), project=root, commit=commit, kind='text', text=None, cut=False,
                     ours=True, smff=True, current=None)
        try:
            sides = [safe_fs.read_bytes(where, path, LARGEST + 1) for where in (root, folder)]
        except (ValueError, IsADirectoryError):
            return dict(found, kind='blocked')
        except OSError as error:
            raise ValueError(_said(error))
        if sides[0] is not None:  # of what was read, or of all of it when that is not shown
            found['current'] = inventory.digest(Path(root, path)) if len(sides[0]) > LARGEST else hashlib.sha256(sides[0]).hexdigest()
        found.update(ours=sides[0] is not None, smff=sides[1] is not None, current=found['current'] or 'absent')
        self.given.setdefault(('current', root), {})[found['current']] = path
        sides = [side or b'' for side in sides]
        if any(len(side) > LARGEST for side in sides):
            return dict(found, kind='large')
        if any(b'\0' in side for side in sides):
            return dict(found, kind='binary')
        with tempfile.TemporaryDirectory() as aside:
            for name, side in zip(('project', 'smff'), sides):
                Path(aside, name).write_bytes(side)
            said = panel_git.run(aside, *DIFF, passes=(0, 1), GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1',
                                 GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.realpath(aside))).decode('utf-8', 'backslashreplace')
        text = visible(said[said.find('@@'):] if '@@' in said else '', True)
        return dict(found, text=text[:LARGEST], cut=len(text) > LARGEST)
