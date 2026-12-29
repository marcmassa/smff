"""The personal list in $XDG_CONFIG_HOME/smff/panel.json keeps paths under home relative to it."""
import fcntl
import json
import os
import sys
import tempfile
import threading
import time
import unicodedata

from panel_files import MANIFEST, turn, visible, word

LARGEST = 1000000  # bytes of the list
WAIT, SECONDS, AGAIN = 5, 2, 60  # for another program; for the disks; until they are asked again about the same list
ASK = [sys.executable, __file__]
_LED, _ASKED = {}, {}  # folder of the list -> where it led; the last list that was asked about -> until when that serves


def path():
    base = os.environ.get('XDG_CONFIG_HOME', '')
    return os.path.join(base if os.path.isabs(base) else os.path.join(os.path.expanduser('~'), '.config'), 'smff', 'panel.json')


def _home():
    return os.path.realpath(os.path.expanduser('~'))


def _kept(folder):
    home = _home()
    if home != os.sep and os.path.commonpath([home, folder]) == home:
        return '/'.join(['~'] + [part for part in os.path.relpath(folder, home).split(os.sep) if part != '.'])
    return folder


def _written(kept):
    """The folder that an entry names, without asking the disk, which may not answer."""
    return os.path.join(_home(), *kept.split('/')[1:]) if kept.split('/')[0] == '~' else kept


def _last(folder):
    return unicodedata.normalize('NFC', os.path.basename(folder.rstrip('/'))).casefold()


def same(one, other):
    """Whether two paths are of one folder. The disk is asked only when their last names differ at most in capital letters or the form of accents."""
    if one == other or _last(one) != _last(other):
        return one == other
    try:
        return os.path.samestat(os.stat(one), os.stat(other))
    except (OSError, ValueError):
        return False


def _load():
    """The document of the list, or None without one. ValueError for one that cannot be used: it is never written over."""
    try:
        with open(path(), 'rb') as file:
            data = file.read(LARGEST + 1)
        said = json.loads(data.decode('utf-8')) if len(data) <= LARGEST else None
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise ValueError('{} cannot be read: {}'.format(path(), error))
    listed = said.get('projects') if isinstance(said, dict) and said.get('version') == 1 else None
    if not isinstance(listed, list) or not all(isinstance(one, str) and '\0' not in one and
                                               (os.path.isabs(one) or one.split('/')[0] == '~') for one in listed):
        raise ValueError('{} is not a list of projects of version 1'.format(path()))
    return said


def _save(said):
    """Writes the list whole or not at all. When it is a link, as some people keep their settings, what it points to."""
    target = os.path.realpath(path())
    os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
    handle, made = tempfile.mkstemp(dir=os.path.dirname(target), prefix='.panel-')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as file:
            file.write(json.dumps(said, indent=2, ensure_ascii=False) + '\n')
        os.replace(made, target)
    except BaseException:
        os.unlink(made)
        raise


def projects(started):
    """The folders of the list, or the one that the panel started from, each once and where its links lead. Another process asks the disks, and
    not at each refresh: it takes tens of milliseconds, and SECONDS with a dead disk, whose folder stays as it was."""
    import panel_add
    folders = tuple(listed() or [str(started)])
    if time.monotonic() >= _ASKED.get(folders, 0):
        _LED.update((folders[at], real) for at, real, _ in panel_add.apart([*ASK, *folders], SECONDS)[0])
        _ASKED.clear()
        _ASKED[folders] = time.monotonic() + AGAIN
    return list(dict.fromkeys(_LED.get(one, one) for one in folders))


def listed():
    return list(map(_written, _said()['projects']))


def _said():
    return _load() or {'version': 1, 'projects': []}


def _change(work):
    """Writes what `work` does to the list, one program at a time. It works before its turn too: there, a dead disk holds nobody else."""
    work(_said())
    os.makedirs(os.path.dirname(path()), mode=0o700, exist_ok=True)
    lock = os.open(os.path.join(os.path.dirname(path()), 'panel.lock'), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        turn(lock, fcntl.LOCK_EX, WAIT, 'another program is changing the list, which is as it was')
        said = _said()
        work(said)
        _save(said)
    finally:
        os.close(lock)
    return said['projects']


def name(given=None):
    """How the person signs, after keeping what is `given`; None when it is not known."""
    said = _said()
    if given is not None and said.get('name') != given:
        _change(lambda said: said.update(name=given))
    return given or word(said.get('name'))


def is_project(folder):
    return os.path.isfile(os.path.join(folder, MANIFEST))


def add(folders, started=None):
    """Adds every folder or none; to an empty list, first the project that the panel `started` from, which was shown. Returns the list."""
    found = [os.path.realpath(folder) for folder in folders]
    wrong = [folder for folder, real in zip(folders, found) if not is_project(real)]
    if wrong:
        raise ValueError('SMFF is not installed in {}; the list is as it was'.format(visible(', '.join(wrong))))

    def work(said):
        first = [os.path.realpath(started)] if started and not said['projects'] and is_project(started) else []
        for real in first + found:
            if not any(same(_written(kept), real) for kept in said['projects']):
                said['projects'].append(_kept(real))
    return _change(work)


def _named(folders):
    """The entries that name one of the folders, by their words or by what they are: that is asked by another process, which a dead disk can hold."""
    import panel_add  # it imports this file
    kept, first = _said()['projects'], len(folders)
    paths = [*map(os.path.abspath, folders), *map(_written, kept)]
    are = [{path} for path in paths]  # all that each one is
    for at, *what in panel_add.apart([*ASK, *paths], SECONDS)[0]:
        are[at].update(map(str, filter(None, what)))
    for folder, one in zip(folders, are):
        if not any(one & other for other in are[first:]):
            raise ValueError('{} is not in the list, which is as it was'.format(visible(folder)))
    return [one for one, other in zip(kept, are[first:]) if any(other & said for said in are[:first])]


def remove(folders, ask=lambda folder: None):
    """Takes every folder out of the list, or none, after `ask`, which can refuse, for each one: again once they are out, if it knew. Returns the list."""
    before, gone = _said()['projects'], _named(folders)
    known = [kept for kept in gone if ask(_written(kept))]
    said = _change(lambda said: said.update(projects=[kept for kept in said['projects'] if kept not in gone]))
    try:
        for kept in known:
            ask(_written(kept))
    except ValueError:
        _change(lambda said: said.update(projects=[*(kept for kept in before if kept in [*gone, *said['projects']]), *(kept for kept in said['projects'] if kept not in before)]))
        raise
    return said


def place(real):
    """What a folder is, whatever its name."""
    said = os.stat(real) if os.path.exists(real) else None
    return said and [said.st_dev, said.st_ino]


def _tell(at, path):
    real = os.path.realpath(path)
    print(json.dumps([at, real, place(real)]) + '\n', end='', flush=True)


if __name__ == '__main__':  # a thread for each: one that waits holds no other
    for number, one in enumerate(sys.argv[1:]):
        threading.Thread(target=_tell, args=(number, one)).start()
