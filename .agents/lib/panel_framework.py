"""Whether the framework of a project is what the main line of the checkout exports.

Each commit of that line is exported once, with `git archive` and its own `export`, into a private folder of the person's cache
that every panel shares: used only while it holds what its panel left, and gone after a day without use. A project is compared
with it by the rules of `update-plan`: a file to add, replace or remove is behind; a conflict is changed by the project; one
without a digest is not known. When the main line never had what a file says, the project is ahead: it comes from another
version. Only files of the checkout run; of a project nothing runs or is written, and its files have a limit.
"""
from contextlib import suppress
import fcntl
import hashlib
import io
import os
from pathlib import Path
import secrets
import shutil
import stat
import tarfile
import tempfile
import threading
import time

import inventory
import optional
from panel_files import MANIFEST, load, why
import panel_files
import panel_git
import panel_run

LARGEST = 20000000  # bytes of a file of a project that is compared
LISTED = 100  # paths that are named for each count
JOURNAL = 1000000  # bytes of the journal of an update
RETRY = 60  # seconds after an export that failed
UNUSED = 24 * 3600  # seconds that a release is kept after its last use
BEHIND = ('add', 'replace', 'remove')


def origin(checkout):
    """The Origin of a checkout of SMFF: a repository with a main line, every module and no record of an installation of
    its own. None for any other folder."""
    checkout = os.path.realpath(str(checkout))
    try:
        found = panel_git.repository(checkout)
        main = found and not found[1] and panel_git.main_line(panel_git.tips(checkout))
        whole = all(os.path.exists(os.path.join(checkout, path))
                    for entry in optional.catalogue(checkout).values() for path in entry['paths'])
    except (OSError, ValueError):
        return None
    if main and whole and not os.path.lexists(os.path.join(checkout, inventory.INVENTORY)):
        return Origin(checkout, main, found[0])
    return None


def record(root):
    """The record of the installation of a project, after the files that `update-plan` reads are known to be regular
    files of a size that can be read. None without a record."""
    load(os.path.join(root, MANIFEST), [root]) if os.path.lexists(os.path.join(root, MANIFEST)) else None
    backups = Path(root, inventory.INVENTORY).parent / 'backups'
    for name in backups.glob('*/journal.json') if backups.is_dir() and not backups.is_symlink() else ():
        panel_files.read_bytes(str(name), JOURNAL, [root])  # update-plan reads it whole
    try:
        found = load(os.path.join(root, inventory.INVENTORY), [root])
    except FileNotFoundError:
        return None
    return found if isinstance(found, dict) and isinstance(found.get('files'), dict) else {'files': {}}


def _marks(root, paths):
    """What tells that the files of a project changed. ValueError for one that is too large to compare."""
    found = []
    for path in sorted(paths):
        try:
            said = os.lstat(os.path.join(root, path))
        except (OSError, ValueError):
            found.append(None)
            continue
        if said.st_size > LARGEST:
            raise ValueError('{} is larger than {:g} MB'.format(panel_git.clean(path), LARGEST / 1000000))
        found.append((said.st_mode, said.st_ino, said.st_size, said.st_mtime_ns, said.st_ctime_ns))
    return tuple(found)


def _each(folder):
    """The files and the links below a folder."""
    for here, names, files in os.walk(str(folder)):
        names.sort()
        for name in sorted(files + [name for name in names if os.path.islink(os.path.join(here, name))]):
            yield os.path.join(here, name)


def _seal(folder):
    """A digest of all that a release holds: names, permissions and contents."""
    found = []
    for path in _each(folder):
        mode = os.lstat(path).st_mode
        said = os.readlink(path) if stat.S_ISLNK(mode) else inventory.digest(Path(path)) if stat.S_ISREG(mode) else None
        found.append((os.path.relpath(path, str(folder)), mode, said))
    return hashlib.sha256(repr(found).encode('utf-8', 'surrogateescape')).hexdigest()


def _private(folder):
    os.makedirs(str(folder), mode=0o700, exist_ok=True)
    said = os.lstat(str(folder))
    if not stat.S_ISDIR(said.st_mode) or said.st_uid != os.getuid():
        raise ValueError('{} is not a folder of yours'.format(folder))
    os.chmod(str(folder), 0o700)


def _take_away(folder):
    """Out of its place at once, and then deleted."""
    aside = '{}.{}'.format(folder.with_name('.old'), secrets.token_hex(8))
    with suppress(OSError):
        os.rename(str(folder), aside)
        shutil.rmtree(aside, ignore_errors=True)


def _clean(base, commit):
    """Deletes what nobody has used in a day, but for the release of this commit, and nothing while any action runs."""
    if not panel_run.running():
        for name in sorted(os.listdir(str(base))):
            with suppress(OSError):
                if name != commit and time.time() - os.lstat(str(base / name)).st_mtime > UNUSED:
                    _take_away(base / name)


class Origin:
    """The release of the main line of a checkout, and how far each project is from it."""

    def __init__(self, checkout, main, common):
        self.checkout, self.main, self.common = checkout, main, common
        self.lock, self.last, self.retry, self.known, self.mine = threading.Lock(), None, 0, {}, {}
        cache = os.environ.get('XDG_CACHE_HOME', '')  # one that is not whole counts for nothing, as its standard says
        self.base = Path(cache if os.path.isabs(cache) else Path.home() / '.cache') / 'smff/releases'
        self.seals, self.looks = {}, {}  # commit -> what its release holds; as it was when that was read
        self.had = None, set()  # a commit, and every file content of its history

    def _look(self, commit):
        """What tells that the files of a release changed: more files, fewer, or another one."""
        release = self.base / commit / 'release'
        return _marks(release, {os.path.relpath(path, str(release)) for path in _each(release)})

    def _whole(self, commit):
        """Whether the release of a commit is there as a panel of this person left it. It is read whole only when something changed."""
        folder = self.base / commit
        try:
            looks = self._look(commit)
            if looks != self.looks.get(commit):
                seal = self.seals.get(commit) or panel_files.read_bytes(str(folder / 'seal'), 100, [os.path.realpath(str(folder))]).decode()
                if _seal(folder / 'release') != seal:
                    return False
                self.seals[commit], self.looks[commit] = seal, looks
            os.utime(str(folder))  # it is in use
            return True
        except (OSError, ValueError):
            return False

    def _make(self, commit):
        """Exports a commit apart and puts it in its place whole."""
        there, making = self.base / commit, Path(tempfile.mkdtemp(prefix='.new-', dir=str(self.base)))
        try:
            archive = panel_git.run(self.checkout, 'archive', '--format=tar', commit)
            with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                tar.extractall(str(making / 'source'), **({'filter': 'data'} if hasattr(tarfile, 'data_filter') else {}))
            optional.gate('fleet', 'update').build_release(making / 'source', making / 'release')
            shutil.rmtree(str(making / 'source'))
            (making / 'seal').write_text(_seal(making / 'release'))
            _take_away(there)
            self.seals.pop(commit, None)
            os.rename(str(making), str(there))
            if not self._whole(commit):
                raise ValueError('its release changes while it is made')
        finally:
            shutil.rmtree(str(making), ignore_errors=True)

    def _export(self, commit):
        """(the paths of the release of a commit, None), or (None, why it could not be made)."""
        try:
            _private(self.base)
            handle = os.open(str(self.base), os.O_RDONLY | os.O_CLOEXEC)
            try:
                with suppress(OSError):  # a disk without locks
                    fcntl.flock(handle, fcntl.LOCK_EX)  # another panel may be making it
                if not self._whole(commit):
                    self._make(commit)
                _clean(self.base, commit)
            finally:
                os.close(handle)
            return set(inventory.load(self.base / commit / 'release')['files']), None
        except (OSError, ValueError, KeyError, tarfile.TarError) as error:
            return None, why(error)

    def release(self, again=True):
        """(commit, folder of its release) of the main line: made once for each commit, and again when somebody altered it or a minute
        after it failed; ValueError when it cannot be. Without `again`, the last one, if there is one."""
        return self.made(again)[:2]

    def made(self, again=True):
        """The same, with the paths of the release."""
        with self.lock:
            if again or not self.last:
                commit = panel_git.tips(self.checkout).get(self.main)
                if commit is None:
                    raise ValueError('the checkout has no main line')
                if not self.last or self.last[0] != commit or (time.monotonic() > self.retry if self.last[2] else not self._whole(commit)):
                    self.last = (commit,) + self._export(commit)
                    self.retry = time.monotonic() + RETRY
            commit, paths, failed = self.last
        if failed:
            raise ValueError(failed)
        return commit, self.base / commit / 'release', paths

    def own(self, root):
        """Whether a folder is of the repository of the checkout."""
        if root not in self.mine:
            self.mine[root] = (panel_git.repository(root) or (None,))[0] == self.common
        return self.mine[root]

    def state(self, root):
        """How far a project is from the last release, which is made if there is none. {state: origin, current, behind, ahead,
        not known or no record; newer: whether it is ahead, None when nobody knows; behind, changed, unknown: how many files;
        files: their paths, by count; version: of the record; commit: of the release; why: what could not be read}."""
        root = os.path.realpath(str(root))
        found = dict(state='not known', newer=None, behind=None, changed=None, unknown=None, files=None, version=None, commit=None, why=None)
        try:
            if self.own(root):
                return dict(found, state='origin')
            commit, folder, paths = self.made(again=False)
            return dict(found, commit=commit, **self._compare(root, commit, folder, paths))
        except Exception as error:  # noqa: BLE001 - one project never hides the others
            return dict(found, why=why(error))

    @staticmethod
    def readable(root, shipped):
        """(the record of the installation of a project, what tells that its files changed), or (None, None) without a record.
        ValueError when a file that an update would read is none, or is too large."""
        installed = record(root)
        return (None, None) if installed is None else (installed, _marks(root, {*installed['files'], *shipped, MANIFEST, inventory.INVENTORY}))

    def _ahead(self, root, commit, release, paths):
        """Whether one of these files of a project, to replace or remove, says what the main line never said; None when its history is cut."""
        had, cut = self.had, self._shallow()
        if had[0] != (commit, cut):
            had = self.had = (commit, cut), {line[:len(commit)] for line in panel_git.run(self.checkout, 'rev-list', '--objects', commit).decode(
                'utf-8', 'replace').splitlines()}

        def said(path):
            data = path.read_bytes()
            return hashlib.new('sha256' if len(commit) == 64 else 'sha1', b'blob %d\0' % len(data) + data).hexdigest() in had[1]
        # An export writes some file in its own way: its release has not what the main line says either.
        strange = any(not said(Path(root, path)) and (not (release / path).is_file() or said(release / path)) for path in paths)
        return None if strange and cut else strange

    def _shallow(self):
        return os.path.lexists(os.path.join(self.common, 'shallow'))

    def _compare(self, root, commit, release, shipped):
        installed, marks = self.readable(root, shipped)
        if installed is None:
            return {'state': 'no record'}
        key = commit, marks, self._shallow()
        if self.known.get(root, (None,))[0] != key:
            actions = optional.gate('fleet', 'update').plan_update(root, release)['actions']
            listed = {'behind': [item['path'] for item in actions if item['action'] in BEHIND], 'changed': [], 'unknown': []}
            for item in (item for item in actions if item['action'] == 'conflict'):
                entry = installed['files'].get(item['path'])
                baseless = isinstance(entry, dict) and entry.get('sha256', 0) is None  # adopted without a digest
                listed['unknown' if baseless else 'changed'].append(item['path'])
            found = {name: len(paths) for name, paths in listed.items()}
            version = installed.get('framework_version')
            newer = self._ahead(root, commit, release, [item['path'] for item in actions if item['action'] in ('replace', 'remove')])
            found.update(files={name: [panel_git.clean(path) for path in paths[:LISTED]] for name, paths in listed.items()},
                         version=panel_git.clean(version) if isinstance(version, str) else None,
                         newer=newer, state='ahead' if newer else 'not known' if newer is None else 'behind' if found['behind'] else
                         'not known' if found['unknown'] else 'current')
            self.known[root] = key, found
        return self.known[root][1]
