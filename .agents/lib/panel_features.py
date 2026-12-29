"""The features of a project for the panel, from the lists of all its worktrees, each with its spec. What a text does not say is None."""
from collections import Counter
import os
import re
import time

from approval import spec_digest, task_structure_digest
from panel_files import ENTRIES, TEXT, entries, inside, load, mark, read_bytes, text_of, word
from panel_git import clean
from spec_paths import SPEC_BASES, dir_names
from work_brief import cited, closing, phases, requirements

FEATURE_LIST = 'feature_list.json'
SECONDS = 15  # for all the specs of a project
NOT_A_FEATURE = {'templates'}
KEPT, _FOUND = 20000, {}  # path of a text -> its mark, and what was found in it
# A text names a test, and not only the word: `test_reads`, `tests/a.sh`, `a.test.ts`, `src/a.rs::reads`, `ReadTests`.
TEST = re.compile(r'::|(?<![A-Za-z])tests?[_/]\w|\w_test\b|\.(?:test|spec)\.\w|[a-z]Tests?\b')
CITING = re.compile(r'^[|>*+#_ -]*((?:R\d+\b[\s,/&:+*_–-]*)+)')
NEW_ITEM = re.compile(r'\s*(?:[-*+|#>]|\d+[.)]|R\d|$)')


def _approval(said):
    """The approval of a spec; where it was committed comes from git."""
    if not isinstance(said, dict):
        return None
    digest = said.get('spec_digest')
    return {'by': word(said.get('reviewer')), 'reference': word(said.get('evidence_ref'), 500), 'commit': None, 'at': None,
            'digest': digest if isinstance(digest, str) and re.fullmatch('[0-9a-f]{64}', digest) else None, 'tasks': said.get('task_digest')}


def listed(folder, folders):
    """({(id, name): feature}, how many entries were left out) of the list of a worktree."""
    said = load(os.path.join(folder, FEATURE_LIST), folders)
    items = said.get('features') if isinstance(said, dict) else None
    if not isinstance(items, list):
        raise ValueError('it has no list of features')
    found = {}
    for item in (item for item in items[:ENTRIES] if isinstance(item, dict)):
        named = word(item.get('id')), word(item.get('name'))
        if named != (None, None):
            found.setdefault(named, {'key': None, 'id': named[0], 'name': named[1], 'title': word(item.get('title'), 300),
                'status': word(item.get('status'), 50), 'type': word(item.get('type'), 50), 'sdd': item.get('sdd') is not False,
                'blocked_from': word(item.get('blocked_from'), 50), 'approval': _approval(item.get('spec_approval'))})
    return found, len(items) - len(found)


class Names:
    """Which features a branch or a text names, by their keys. A text names one only by an identifier with letters and
    numbers, as FEAT-013: any other is also a word."""

    def __init__(self, features):
        self.whole, self.ids = {}, {}
        for item in features:
            for name in {item['id'], item['name'], '{}-{}'.format(item['id'], item['name'])} - {None}:
                self.whole.setdefault(name.lower(), set()).add(item['key'])
            if item['id'] and re.search(r'\d', item['id']) and re.search('[A-Za-z]', item['id']):
                self.ids.setdefault(item['id'].lower(), set()).add(item['key'])
        shapes = Counter(re.sub(r'\d+', lambda _: r'\d+', re.escape(name)) for name in self.ids).most_common(20)
        self.shape = re.compile(r'(?<![a-z0-9])(?:{})(?![a-z0-9])'.format('|'.join(shape for shape, _ in shapes) or r'(?!)'), re.A)

    def text(self, text):
        return sorted(set().union(*(self.ids.get(name, ()) for name in self.shape.findall(text.lower()))))

    def branch(self, name):
        """`feat/<name>`, `<id>`, `x/<id>-<anything>`."""
        name = (name or '').lower()
        return sorted(self.whole.get(name.rsplit('/', 1)[-1]) or self.whole.get(name) or ()) or self.text(name)


def merge(lists, main, stale):
    """One feature of the several lists of the worktrees: `lists` has (worktree, features), the first one that of the
    main line. For each one the worktree on its own branch wins; one in `stale` leaves the word to the main line."""
    found = {}
    for tree, features in lists:
        for named, item in features.items():
            found.setdefault(named, []).append((tree, item))
    repeated, keys = Counter(number for number, _ in found), set()
    for (number, name), places in found.items():
        key = number if number and repeated[number] == 1 else '-'.join(filter(None, (number, name)))
        while key in keys:
            key += '+'
        keys.add(key)
        for _, item in places:
            item['key'] = key
    names, features = Names([places[0][1] for places in found.values()]), []
    for places in found.values():
        own = [(tree, item) for tree, item in places if tree['branch'] != main and names.branch(tree['branch']) == [item['key']]
               and not (tree['path'] in stale and places[0][0]['branch'] == main)]
        tree, item = (own or places)[0]
        features.append(dict(item, worktree=tree['path'], own=bool(own), elsewhere=[
            {'worktree': other['path'], 'status': entry['status']} for other, entry in places if entry['status'] != item['status']]))
    return features, names


def stale(trees, branches, main):
    """The worktrees whose list of features is older than the one of the main line, which already has all their commits."""
    merged = {branch['name'] for branch in branches if branch['commits'] == 0}
    times = {tree['path']: (mark(os.path.join(tree['path'], FEATURE_LIST)) or (0, 0, 0))[2] for tree in trees if tree['there']}
    last = max((times[tree['path']] for tree in trees if tree['there'] and main and tree['branch'] == main), default=0)
    return {tree['path'] for tree in trees if tree['there'] and tree['branch'] in merged and not tree['listed'] and
            times[tree['path']] < last}


def _phases(text):
    found = []
    for title, tasks in phases(text):
        left = [closing(title, task) for done, _, task in tasks if not done]
        found.append({'title': clean(title), 'tasks': len(tasks), 'done': len(tasks) - len(left),
                      'open': left.count(False), 'closing': left.count(True)})
    return found


def _required(text):
    return sorted(number for number in requirements(text) if number < 10000)


def _tested(text):
    """The requirements that a log joins to a test by its name. What cites them begins an item, or comes after `; `."""
    items = []
    for line in text.split('\n'):
        if items and not NEW_ITEM.match(line):
            items[-1].append(line)
        else:
            items.append([line])
    found = set()
    for part in (part for item in items for part in re.split(r'[;.] (?=R\d)', ' '.join(item))):
        cites = CITING.match(part)
        if cites and TEST.search(part, cites.end()):
            found.update(cited(cites.group(1)))
    return found


def _found(work, path, folders):
    """What `work` finds in a text. The last answer stands while the file is the same."""
    now = mark(inside(path, folders))
    if path not in _FOUND or _FOUND[path][0] != now:
        if len(_FOUND) > KEPT:
            _FOUND.clear()
        _FOUND[path] = now, work(text_of(path, folders))
    return _FOUND[path][1]


def _stale(approval, spec, folders):
    """Whether a spec that waits to begin was approved by nobody as it is now: it changed, or only a program wrote its digests."""
    try:
        texts = [read_bytes('{}/{}.md'.format(spec, name), TEXT, folders) for name in ('requirements', 'design', 'tasks')]
    except (OSError, ValueError):
        return True
    return not approval['by'] or (approval['digest'], approval['tasks']) != (spec_digest(*texts[:2]), task_structure_digest(texts[2]))


def _spec(item, folders, held, notes):
    """The phases and the requirements of a feature, from its folder in its worktree or else in another. Gives its names."""
    item.update(spec=None, spec_in=None, phases=None, requirements=None, tested=None)
    names, used = [base + '/' + name for name in dir_names(item) for base in SPEC_BASES], set()
    log = None
    for folder, specs, logs in sorted(held, key=lambda one: one[0] != item['worktree']):
        name = next((name for name in names if name in specs), None)
        used.add(name)
        if name and not item['spec']:
            item.update(spec=name, spec_in=folder)
            if item['approval'] and item['status'] == 'spec_ready' and _stale(item['approval'], specs[name], folders):
                item['approval']['stale'] = True
            for key, work, path in (('phases', _phases, '/tasks.md'), ('requirements', _required, '/requirements.md')):
                item[key] = notes.attempt('spec', specs[name] + path, _found, work, specs[name] + path, folders)
        log = log or logs.get('impl_{}.md'.format(item['name']))
    said = notes.attempt('spec', log, _found, _tested, log, folders) if log and item['requirements'] else None
    if said is not None:
        item['tested'] = sorted(said & set(item['requirements']))
    return used


def add_specs(features, trees, folders, notes):
    """Adds its spec to each feature. Gives the folders of specs that are of no feature."""
    held, used, late = [], set(), time.monotonic() + SECONDS
    for tree, folder in zip([tree for tree in trees if tree['there']], folders):
        specs = {base + '/' + name: path for base in SPEC_BASES for name, path in notes.attempt(
            'spec', os.path.join(folder, base), entries, folder, base, folders, default={}).items()}
        held.append((tree['path'], specs, notes.attempt(
            'spec', os.path.join(folder, 'progress'), entries, folder, 'progress', folders, default={})))
    for number, item in enumerate(features):
        if time.monotonic() > late:
            notes.add('spec', '', 'the specs of {} features take too long to read'.format(len(features) - number))
            held = []
            late = float('inf')
        used |= _spec(item, folders, held, notes)
    return sorted({name.rsplit('/', 1)[1] for _, specs, _ in held for name, path in specs.items()
                   if name not in used and os.path.isdir(path)} - NOT_A_FEATURE)
