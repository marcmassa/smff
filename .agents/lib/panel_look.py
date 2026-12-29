"""Inspect a folder in a disposable process. Git only splits settings from stdin in `/`."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time

from git_state import RUNS
import inventory
from panel_actions import HERE, shown
from panel_files import LIST, MANIFEST, TEXT, Notes, entries, load, read_bytes, visible, why as reason
import panel_list
import pending

FIELDS = ('folder', 'shown', 'is', 'of', 'why', 'left', 'programs', 'hooks', 'command', 'can', 'place')
GIT_FILE, SAID, SECONDS = 1000000, 2000000, 2  # bytes of a file of git and of what git says of it; for git and for the list
PLACES, MANY, LONG = 20, 100, 500  # places to write, other things, and characters of a setting, that are shown
MOST = {'seconds': 20, 'folders': 100000, 'projects': 100}  # of a search
BEAT = 1  # seconds until it says again where it is
NOT_LOOKED_IN = {'node_modules', '__pycache__', 'target', 'venv'}
WHY = {  # each path that is refused, and what to do
    'empty': 'paste the whole path', 'text': 'it is not valid text: paste the whole path', 'relative': 'begin with / or ~/',
    'windows': r'in WSL, C:\ is /mnt/c/', 'gone': 'it is not there: look at the name, or whether its disk is connected',
    'file': 'it is a file: give its folder', 'closed': 'you may not read it or enter it',
    'root': 'it is the whole disk: choose one inside', 'home': 'it is your home: search in it, or choose one inside'}
TREE = re.compile(r'gitdir: (.+)/worktrees/[^/\n]+/?\n?')
HEAD = re.compile(rb'ref:\s*refs/|[0-9a-f]{40}')


def _open(text):
    """Text without the user and password of a URL; what could be a command stays."""
    text = visible(re.sub(r"""://[^\s"'\\;|&$`()<>{},]*""", lambda word: re.sub('^.*@', '://[redacted]@', word[0]), text))
    return text if len(text) <= LONG else text[:LONG] + ' [...]'


def _usable(path):
    try:
        return '\0' not in path and bool(path.encode('utf-8'))
    except UnicodeEncodeError:
        return False


def written(text):
    """(the path that a text says, None), or (None, a word of WHY). It asks the disk for nothing."""
    text = text.strip()
    if len(text) > 1 and text[0] in '"\'' and text[-1] == text[0]:
        text = text[1:-1]
    if not text.strip():
        return None, 'empty'
    if not _usable(text):
        return None, 'text'
    if re.match(r'[A-Za-z]:([\\/]|$)|\\\\', text):
        return None, 'windows'
    if text == '~' or text.startswith('~/'):
        text = os.path.expanduser('~') + text[1:]
    return (text, None) if os.path.isabs(text) else (None, 'relative')


def place(text):
    """(the real path, None), or what is known of it and a word of WHY."""
    path, why = written(text)
    if why:
        return None, why
    whole = path + text[len(text.rstrip()):]
    path = whole if text[0] in '/~' and os.path.lexists(whole) else path  # its name can end in a space
    real = os.path.realpath(path)
    if not _usable(real):
        return None, 'text'
    try:
        if not stat.S_ISDIR(os.stat(real).st_mode):
            return real, 'file'
        os.scandir(real).close()
        if not os.access(real, os.X_OK):
            return real, 'closed'
        for name, other in (('root', os.sep), ('home', os.path.expanduser('~'))):
            if os.path.exists(other) and os.path.samefile(real, other):
                return real, name
    except PermissionError:
        return real, 'closed'
    except OSError:
        return real, 'gone'
    return real, None


def _up(folder):
    return [folder, *map(str, Path(folder).parents)]


def _listed(path, folders):
    """[(name, value)] of a file of settings, without the files that it includes."""
    with tempfile.TemporaryFile() as file:
        file.write(read_bytes(path, GIT_FILE, folders))
        file.seek(0)
        try:
            process = subprocess.Popen(['git', 'config', '--file', '-', '--no-includes', '--list', '-z'], stdin=file, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       cwd=os.sep, env={name: value for name, value in os.environ.items() if not name.startswith('GIT_')})
        except FileNotFoundError:
            raise ValueError('git is not installed')
    late = threading.Timer(SECONDS, process.kill)
    late.start()
    with process:
        said = process.stdout.read(SAID)
        process.kill() if len(said) == SAID else process.wait()
        late.cancel()
    if process.returncode or len(said) == SAID:
        raise ValueError('it is too large' if len(said) == SAID else 'git takes too long' if process.returncode < 0 else 'git does not understand it')
    return [one.partition('\n')[::2] for one in said.decode('utf-8', 'replace').split('\0') if one]


def _sure(notes, where, work, *args, default):
    """What `work` gives, `default` without the file, or None when it cannot be known: `notes` says why."""
    before = len(notes.problems)
    said = notes.attempt('git', where, work, *args, default=default)
    return said if len(notes.problems) == before else None


def _repository(folder):
    try:
        return bool(HEAD.match(read_bytes(os.path.join(folder, 'HEAD'), GIT_FILE, [folder]))) and all(os.path.isdir(os.path.join(folder, name)) for name in ('objects', 'refs'))
    except (OSError, ValueError):
        return False


def _git(real, notes):
    """(the repository of which it is a worktree, its settings, its hooks, from where it was cloned). None: it is not known."""
    holder = next((one for one in _up(real) if os.path.lexists(os.path.join(one, '.git')) or _repository(one)), None)
    if holder is None:
        return None, [], [], None
    own = os.path.join(holder, '.git')
    if os.path.lexists(own) and not os.path.isdir(own):
        said = _sure(notes, '.git', read_bytes, own, GIT_FILE, [holder], default=None)
        tree = said and TREE.fullmatch(os.fsdecode(said))
        project = tree and holder == real and os.path.normpath(os.path.join(holder, tree[1])).removesuffix('/.git')
        if said is not None:
            notes.add('git', '.git', 'its settings are in another folder, and were not looked at')
        return project if project and _usable(project) else None, None, None, None
    if os.path.lexists(own + '/commondir') or not _repository(own):
        why = 'its settings are in another folder' if os.path.lexists(own + '/commondir') else 'it is not a repository' if os.path.lexists(own) else 'a repository without a folder of work'
        return notes.add('git', '.git', why + ': what git would run is not known'), None, None, None
    files = [_sure(notes, '.git/' + name, _listed, os.path.join(own, name), [holder], default=[]) for name in ('config', 'config.worktree')]
    hooks = _sure(notes, '.git/hooks', entries, own, 'hooks', [holder], default={})
    settings = None if None in files else sum(files, [])
    hooks = None if hooks is None else sorted(visible(name) for name in hooks if not name.endswith('.sample'))
    return None, settings, hooks, _origin(settings or ()) if holder == real else None


def _origin(settings):
    """From where a repository was cloned, only to compare it."""
    said = dict(settings).get('remote.origin.url', '')
    said = re.sub('^(\\w+://)[^/]*@', r'\1', said[7:] if said.startswith('file://') else said).rstrip('/')
    return (said[:-5] if said.endswith('/.git') else said[:-4] if said.endswith('.git') else said) or None


def related(one, other):
    """Whether two (folder, origin) are of one repository."""
    return bool(one[1] and one[1] == other[1] or any(a[1] and os.path.isabs(a[1]) and panel_list.same(a[1], b[0]) for a, b in ((one, other), (other, one))))


def _known():
    """What gives where the projects of the list come from. A thread asks them, which a dead disk holds."""
    found, folders = [], panel_list.listed()

    def ask():
        for folder in folders:
            found.append((folder, _git(folder, Notes())[3]))
    thread = threading.Thread(target=ask, daemon=True)
    thread.start()
    return lambda: thread.join(SECONDS) or list(found)


def _left(real, theirs, notes):
    """What is left of an installation, by the rule of `brief`; None when nothing is, or it cannot be known."""
    roles, examples = theirs.get('subagents'), theirs.get('_template_subagents_examples')
    if examples or not roles:
        return {'what': 'examples' if roles else 'roles', 'count': 0, 'places': []} if examples else None
    before = len(notes.problems)
    steering = notes.attempt('manifest', 'steering', entries, real, 'steering', [real], default=())
    for name in (*pending.SECTIONED, 'README.md', pending.FEATURES, inventory.INVENTORY, *('steering/' + name for name in sorted(steering) if name.endswith('.md'))):
        notes.attempt('manifest', name, read_bytes, os.path.join(real, name), LIST if name.endswith('.json') else TEXT, [real])
    places = notes.attempt('manifest', 'what is left to write', pending.left, real) if len(notes.problems) == before else None
    return {'what': 'places', 'count': len(places), 'places': [[visible(name), line, visible(what)] for name, line, what in places[:PLACES]]} if places else None


def _smff():
    return shown(str(HERE)) if (HERE / '.agents/skeletons').is_dir() and not os.path.lexists(str(HERE / inventory.INVENTORY)) else '<smff>'


def _kind(real, tree, manifest, notes):
    """(`is`, `of`, `left`): the first that fits."""
    if any(panel_list.same(one, real) for one in panel_list.listed()):
        return 'listed', None, None
    if tree:
        return 'worktree', tree, None
    if manifest is not None:
        if not os.path.lexists(os.path.join(real, inventory.INVENTORY)):
            return 'smff' if os.path.isdir(os.path.join(real, '.agents/skeletons')) else 'old', None, None
        left = _left(real, manifest, notes)
        return 'half' if left else 'project', None, left
    around = next(filter(panel_list.is_project, _up(real)[1:]), None)
    return 'inside' if around else 'none', around, None


def look(text):
    """FIELDS of a folder. Without `is`, `why` is a word of WHY; with it, what could not be read."""
    real, why = place(text)
    said = dict(dict.fromkeys(FIELDS), folder=real, shown=real and visible(real), why=why)
    return said if why else dict(said, **_whole(real, _known())[0])


def _whole(real, known):
    """(what is said of a folder, where it comes from). `known` gives the projects that it can be a clone of."""
    notes = Notes()
    manifest = notes.attempt('manifest', MANIFEST, load, os.path.join(real, MANIFEST), [real])
    if manifest is not None and not isinstance(manifest, dict):
        manifest = notes.add('manifest', MANIFEST, 'it is not an object of JSON')
    tree, settings, hooks, origin = _git(real, notes)
    kind, of, left = _kind(real, tree, manifest, notes)
    can = 'add' if kind in ('smff', 'old', 'half', 'project') else None
    if can:
        of = next((folder for folder, other in known() if related((real, origin), (folder, other))), None)
    command = 'bash {}/.agents/bootstrap.sh update-adopt {}'.format(_smff(), shown(real)) if kind in ('smff', 'old') else None
    if kind == 'none' and not os.path.lexists(os.path.join(real, MANIFEST)):
        command = 'Read .agents/INSTALL.md of {} and install SMFF in this project.'.format(_smff())
    if tree and kind == 'worktree' and not panel_list.is_project(tree):
        command = 'bash {}/.agents/bootstrap.sh panel --add {}'.format(shown(str(HERE)), shown(real))
    programs = settings and [{'name': _open(name), 'value': _open(value)} for name, value in settings if RUNS.fullmatch(name + '\n' + value)]
    for what, all_ in (('settings', programs or []), ('hooks', hooks or [])):
        if all_[MANY:]:
            notes.add('git', '.git', '{} more {} are not shown'.format(len(all_) - MANY, what))
        del all_[MANY:]
    return {'place': panel_list.place(real), 'is': kind, 'of': of, 'left': left, 'can': can, 'command': command, 'programs': programs, 'hooks': hooks,
            'why': '; '.join('{where}: {why}'.format(**one) for one in notes.problems) or None}, origin


def gathered(lines):
    """What a search says, by the lines that arrived. Without the last one, its `end` is `silent`."""
    said = dict(why=None, found=[], copies=[], closed=[], end='silent', last=None, seen=0)
    for line in lines:
        if 'to' in line:
            said[line['to']].append(line['one'])
        else:
            said.update(line)
    return said


def _inner(here):
    found = []
    with os.scandir(here) as inside:
        for one in inside:
            try:
                if one.is_dir(follow_symlinks=False):
                    found.append((one.name, one.stat(follow_symlinks=False)))
            except OSError as error:
                found.append((one.name, error))
    return found


def _copy(said, of):
    return dict(folder=said['folder'], shown=said['shown'], of=of, command=said['command'] if said['is'] == 'worktree' else None)


def _marked(here, sources):
    """The project of which `review-copy` wrote that a folder is a copy, while it is there and another. A thread looks, once for all
    its copies: a dead disk holds it. `sources`: {project: whether it is there}."""
    source = Notes().attempt('copy', here, load, os.path.join(here, '.harness/review-copy.json'), [here])
    if not isinstance(source, str) or not os.path.isabs(source) or not _usable(source):
        return None
    if source not in sources:
        sources[source] = False
        asked = threading.Thread(target=lambda: sources.update({source: panel_list.is_project(source)}), daemon=True)
        asked.start()
        asked.join(SECONDS)
    return source if sources[source] and not panel_list.same(source, here) else None


def _clones(found, known):
    """{folder: the project that it copies} of what was found: one of each repository is the project."""
    ours = {said['folder']: said['is'] == 'listed' for said, _ in found}  # and all of `known`
    groups, first = [], {}
    for one in [(said['folder'], origin) for said, origin in found] + [one for one in known if one[0] not in ours]:
        near = [group for group in groups if any(related(one, other) for other in group)]
        groups = [group for group in groups if group not in near] + [sum(near, [one])]
    for group in groups:
        project = min(group, key=lambda one: (not ours.get(one[0], True), os.path.isabs(one[1] or ''), one[0]))[0]
        first.update((folder, project) for folder, _ in group if not ours.get(folder, True) and folder != project)
    return first


def search(text, say=lambda line: None):
    """The projects under a folder, as `gathered` gives them. `say` is told each one, where it is each second, and the whole."""
    top, why = place(text)
    said = dict(gathered([]), why=None if why == 'home' else why, end=None)
    if said['why']:
        say(said)
        return said
    known, began, device = _known(), time.monotonic(), os.stat(top).st_dev
    now, over, left, found = {'last': visible(top), 'seen': 0}, threading.Event(), [top], []
    sources = {}
    library = os.path.join(os.path.realpath(os.path.expanduser('~')), 'Library')

    def tell(to, one):
        said[to].append(one)
        say({'to': to, 'one': one})

    def shut(folder, why):
        why = 'closed' if isinstance(why, PermissionError) else reason(why) if isinstance(why, OSError) else why
        if len(said['closed']) < MANY:
            tell('closed', {'folder': visible(folder), 'why': why})

    def beat():
        while not over.wait(BEAT):
            say(dict(now))

    threading.Thread(target=beat, daemon=True).start()
    try:
        while left:
            so_far = {'seconds': time.monotonic() - began, 'folders': now['seen'], 'projects': len(found)}
            said['end'] = next((name for name, most in MOST.items() if so_far[name] >= most), None)
            if said['end']:
                break
            here = left.pop()
            now.update(last=visible(here), seen=now['seen'] + 1)
            if os.path.lexists(os.path.join(here, MANIFEST)):
                say(dict(now))
                one, origin = _whole(here, list)
                one = dict(folder=here, shown=visible(here), **one)
                of = one['of'] if one['is'] == 'worktree' else None if one['is'] == 'listed' else _marked(here, sources)
                if one['is'] == 'worktree' or of:
                    tell('copies', _copy(one, of))
                elif one['is'] in ('none', 'inside'):
                    shut(here, one['why'])
                else:
                    found.append((one, origin))
                    tell('found', one)
                continue
            try:
                inner = sorted(_inner(here), reverse=True, key=lambda one: one[0])
            except OSError as error:
                shut(here, error)
                continue
            for name, there in inner:
                folder = os.path.join(here, name)
                if name[0] != '.' and name not in NOT_LOOKED_IN and folder != library and getattr(there, 'st_dev', device) == device:
                    shut(folder, there) if isinstance(there, OSError) else left.append(folder) if _usable(folder) else shut(folder, 'text')
    finally:
        over.set()
    first = _clones(found, known())
    said.update(now, found=[one for one, _ in found if one['folder'] not in first],
                copies=said['copies'] + [_copy(one, first[one['folder']]) for one, _ in found if one['folder'] in first])
    say(said)
    return said


def beside(said):
    return ['it ended at its limit: {} {}'.format(MOST.get(said['end']), said['end'])] * bool(said['end']) + [
        'not searched: {folder}: {why}'.format(**one) for one in said['closed']] + [
        'a copy: {} of {}'.format(one['shown'], visible(one['of'] or '?')) for one in said['copies']]


def told(said):
    left = said['left'] or {'what': None, 'places': []}
    said = dict(said, of=visible(said['of'] or ''), programs=['{name} = {value}'.format(**one) for one in said['programs'] or ()],
                left=[left['what']] + ['{}:{}: {}'.format(*one) for one in left['places']])
    return ['{}: {}'.format(name, one) for name in FIELDS[1:-1] for one in (said[name] if isinstance(said[name], list) else [said[name]]) if one]


def answer(asked, inside, as_json):
    """`--look` and, `inside` a folder, `--find`: in lines of JSON, or for a person, whose terminal is in some folder."""
    def tell(line):
        print(json.dumps(line) + '\n', end='', flush=True)  # at once: two threads tell

    if as_json:
        return search(asked, tell) if inside else tell(look(asked))
    said = (search if inside else look)(os.path.abspath(asked) if written(asked)[1] == 'relative' else asked)
    if said['why'] in WHY:
        raise ValueError('{}: {}'.format(visible(asked), WHY[said['why']]))
    sys.stdout.writelines(line + '\n' for line in ([one['shown'] for one in said['found']] if inside else told(said)))
    sys.stderr.writelines(line + '\n' for line in (beside(said) if inside else ()))
