"""Projects that have the framework of a checkout, whole, changed and broken, and a picture of a folder to see that nothing changes."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import hostile

RECORD = '.harness/installed.json'


def picture(folder):
    """{path: its times, its size and where it leads} of all that a folder holds; not when it was last read."""
    found = {}
    for here, inner, names in os.walk(str(folder)):
        for name in inner + names:
            said = os.lstat(os.path.join(here, name))
            found[os.path.relpath(os.path.join(here, name), str(folder))] = (said.st_mode, said.st_ino, said.st_size, said.st_mtime_ns)
    return found


def _change(folder, change):
    path = Path(folder) / RECORD
    said = json.loads(path.read_text())
    change(said)
    path.write_text(json.dumps(said))


def _version(value):
    return lambda folder: _change(folder, lambda said: said.update(framework_version=value))


def _entry(name, value):
    return lambda folder: _change(folder, lambda said: said['files'].update({name: value}))


def _stale(folder):
    """A file that nobody changed since an older release, one that is no longer shipped, one that was, and one without a digest."""
    import hashlib
    for name, text in (('AGENTS.md', 'old\n'), ('docs/gone.md', 'gone\n'), ('docs/odd\n name.md', 'x')):
        hostile.write(folder, name, text)
        _entry(name, {'sha256': hashlib.sha256(text.encode()).hexdigest(), 'ownership': 'framework'})(folder)
    hostile.write(folder, 'docs/kept.md', 'changed')
    _entry('docs/kept.md', {'sha256': 'a' * 64, 'ownership': 'framework'})(folder)
    _entry('check.sh', {'sha256': None, 'ownership': 'framework'})(folder)
    hostile.write(folder, 'check.sh', 'mine')


def _remove(folder):
    (Path(folder) / 'AGENTS.md').unlink()
    _change(folder, lambda said: said['files'].pop('check.sh'))


def _linked(folder):
    (Path(folder) / 'AGENTS.md').unlink()
    (Path(folder) / 'AGENTS.md').symlink_to('/etc/hosts')
    shutil.rmtree(str(Path(folder) / 'docs'))
    (Path(folder) / 'docs').symlink_to('/etc')


def _modules(value):
    def change(folder):
        path = Path(folder) / hostile.MANIFEST
        said = json.loads(path.read_text())
        path.write_text(json.dumps(dict(said, modules=value)))
    return change


def _started(folder):
    hostile.write(folder, '.harness/backups/b/journal.json', '{"state": "started"}')
    hostile.write(folder, '.harness/backups/a/journal.json', '{"state": "done"}')


CHANGES = {'whole': lambda folder: None, 'stale': _stale, 'remove': _remove, 'linked': _linked, 'started': _started,
           'large': lambda folder: hostile.write(folder, 'AGENTS.md', b'x' * 20000001),
           'journal': lambda folder: hostile.write(folder, '.harness/backups/a/journal.json', b' ' * 1000001),
           'newer': _version('99.0.0'), 'older': _version('0.0.1'), 'legacy': _version('legacy'), 'odd-version': _version('x'), 'no-version': _version(None),
           'escapes': _entry('../x', {'sha256': 'a' * 64, 'ownership': 'framework'}), 'absolute': _entry('/etc/hosts', {'sha256': None, 'ownership': 'framework'}),
           'malformed': _entry('a', 1), 'bad-digest': _entry('a', {'sha256': 'x', 'ownership': 'framework'}),
           'format': lambda folder: _change(folder, lambda said: said.update(format_version=2)), 'files': lambda folder: _change(folder, lambda said: said.update(files=[])),
           'no-record': lambda folder: (Path(folder) / RECORD).unlink(), 'broken': lambda folder: hostile.write(folder, RECORD, '{'),
           'some-modules': _modules(['factory']), 'no-modules': _modules([]), 'bad-modules': _modules(['nothing', 1]), 'twice': _modules(['factory', 'factory']),
           'one-module': _modules('factory')}


def projects(folder, checkout):
    release = Path(folder) / 'installed'
    subprocess.run([str(Path(checkout) / '.agents/bootstrap.sh'), 'export', str(release)], check=True, stdout=subprocess.DEVNULL)
    found = []
    for name, change in CHANGES.items():
        there = Path(folder) / ('framework-' + name)
        shutil.copytree(str(release), str(there), symlinks=True)
        change(there)
        found.append(there)
    return found
