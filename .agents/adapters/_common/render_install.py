"""Where an export goes: it is built in a temporary folder and copied here to its destination, which may have files.

Nothing there is replaced and no link is followed. If something is in the way, nothing is written; if the copy stops,
what it wrote is removed. Part of the renderer; the entry point and CLI are in render.py.
"""
from pathlib import Path
import contextlib
import errno
import fcntl
import json
import os
import re
import shutil
import signal
import stat
import sys
import tempfile

# What a destination may have already: its README stays, and its .gitignore receives the lines it lacks.
README, IGNORE = "README.md", ".gitignore"
INVENTORY = ".harness/installed.json"
FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def destination(root: Path, dest: Path) -> Path:
    """The real path of the destination of an export; ValueError when it cannot be one."""
    dest = Path(os.path.realpath(dest.expanduser()))
    # Compared as folders and not by name: a disk may not distinguish case.
    if any(folder.exists() and folder.samefile(root) for folder in (dest, *dest.parents)):
        raise ValueError("destination must not be inside the source repository")
    if not dest.parent.is_dir():
        raise ValueError(f"destination parent {dest.parent} does not exist")
    if os.path.lexists(dest) and not dest.is_dir():
        raise ValueError(f"destination {dest} is not a folder")
    return dest


def begin_export(root: Path, dest: Path) -> int:
    """Check the destination, and print a new temporary folder beside it, where the project will be built."""
    try:
        dest = destination(root, dest)
        try:
            folder = tempfile.mkdtemp(prefix=".smff-export-", dir=dest.parent)
        except OSError:  # nothing new can be made there, as above the folder of a container: in the system's own
            folder = tempfile.mkdtemp(prefix=".smff-export-")
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(folder)
    return 0


def _rule(line: bytes) -> bytes:
    """A line of a .gitignore as Git reads it: without its ending, nor the spaces before it that are not escaped."""
    return re.sub(rb"(?<!\\) +$", b"", line.rstrip(b"\r"))


def lines_it_lacks(theirs: bytes, ours: bytes) -> bytes:
    """What to add at the end of a .gitignore: each rule of ours that it lacks, below the comments of that rule."""
    have = {_rule(line) for line in theirs.removeprefix(b"\xef\xbb\xbf").split(b"\n")}
    lacks, comments = [], []
    for line in map(_rule, ours.split(b"\n")):
        if not line:
            comments = []
        elif line not in have:
            comments.append(line)
            if not line.startswith(b"#"):
                have.add(line)
                lacks += comments
                comments = []
    end = b"\r\n" if b"\r\n" in theirs else b"\n"
    start = end if lacks and theirs and not theirs.endswith(b"\n") else b""
    return start + b"".join(line + end for line in lacks)


def _refuses_lines(theirs: Path, ours: Path) -> str | None:
    """Why a .gitignore cannot receive the lines it lacks."""
    if not stat.S_ISREG(theirs.lstat().st_mode):
        return "a link, or no regular file"
    if not os.access(theirs, os.R_OK):
        return "no permission to read it"
    text = theirs.read_bytes()
    if b"\0" in text:
        return "not plain text"
    if lines_it_lacks(text, ours.read_bytes()) and not os.access(theirs, os.W_OK):
        return "no permission to write in it"
    return None


def _in_the_way(theirs: Path, ours: Path, path: str) -> str | None:
    """Why something of the destination is in the way of our `path`, "" for a file in the place of ours; None when it is
    not: it can stay and the export goes on."""
    folder = stat.S_ISDIR(theirs.lstat().st_mode)
    if folder != ours.is_dir():
        return "a folder where a file goes" if folder else "a link or a file where a folder goes"
    if path == README:
        return None
    if theirs.name != ours.name:
        return f"the same as {ours.name} on a disk that ignores case"
    if folder:
        return "another Git repository" if os.path.lexists(theirs / ".git") else None
    return _refuses_lines(theirs, ours) if path == IGNORE else ""


def _compare(built: Path, dest: Path) -> tuple[list[str], dict[str, str]]:
    """What is in the way, each with its reason, and what stays: {README or .gitignore: its name there}."""
    taken, stays, places = [], {}, [""]
    declared = dest / ".gitmodules"  # a submodule that nobody has fetched is an empty folder
    submodules = re.findall(r"(?m)^\s*path\s*=\s*(.+?)\s*$",
                            declared.read_text(errors="replace") if declared.is_file() else "")
    for place in places:  # it grows: each folder that is in both
        if not os.access(dest / place, os.R_OK | os.W_OK | os.X_OK):
            taken.append(f"{place or '.'} (no permission to read and write in it)")
            continue
        there = os.listdir(dest / place)
        for ours in sorted((built / place).iterdir()):
            path = os.path.join(place, ours.name)
            same = [name for name in there if name.casefold() == ours.name.casefold()]
            if not same:
                continue
            found = ours.name if ours.name in same else same[0]
            why = "another Git repository" if path in submodules else _in_the_way(dest / place / found, ours, path)
            if why is not None:
                taken.append(os.path.join(place, found) + (f" ({why})" if why else ""))
            elif ours.is_dir():
                places.append(path)
            else:
                stays[path] = found
    return sorted(taken), stays


@contextlib.contextmanager
def _folder(top: int, place: str):
    """A folder below `top`, opened one part at a time: a link in its path is an error, never followed."""
    handle = os.dup(top)
    try:
        for part in Path(place).parts:
            inner = os.open(part, FOLDER, dir_fd=handle)
            os.close(handle)
            handle = inner
        yield handle
    finally:
        os.close(handle)


def _copy(built: Path, top: int, stays, made: list, signals: list) -> None:
    """Create each file and folder below `top`, and note it in `made`. One that exists by now is an error."""
    for folder, names, files in os.walk(built):
        names.sort()
        place = os.path.relpath(folder, built)
        with _folder(top, place) as here:
            for name in names:
                try:
                    os.mkdir(name, dir_fd=here)
                except FileExistsError:
                    continue
                made.append((place, name, os.rmdir))
                mode = os.stat(name, dir_fd=here).st_mode & 0o7000 | os.stat(os.path.join(folder, name)).st_mode & 0o777
                os.chmod(name, mode, dir_fd=here)
            for name in sorted(files):
                if signals:
                    raise InterruptedError("stopped by a signal")
                if place == "." and name in stays:
                    continue
                handle = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=here)
                made.append((place, name, os.unlink))
                with open(handle, "wb") as target, open(os.path.join(folder, name), "rb") as source:
                    target.write(source.read())
                    target.flush()
                    status = os.fstat(source.fileno())
                    os.fchmod(handle, stat.S_IMODE(status.st_mode))
                    os.utime(handle, ns=(status.st_atime_ns, status.st_mtime_ns))


def _add_lines(top: int, ours: bytes) -> int:
    """Add to the .gitignore in `top` the lines it lacks, all or none. What it had is never written again."""
    with open(os.open(IGNORE, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=top), "rb") as file:
        lines = lines_it_lacks(file.read(), ours)
    if not lines:
        return 0
    handle = os.open(IGNORE, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW, dir_fd=top)
    try:
        size = os.fstat(handle).st_size
        try:
            if os.write(handle, lines) < len(lines):
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), IGNORE)
        except BaseException:
            os.ftruncate(handle, size)
            raise
    finally:
        os.close(handle)
    return len(lines.split(b"\n")) - 1 - lines.startswith((b"\n", b"\r"))


def _undo(top: int, made: list) -> list[str]:
    """Remove what this run created, the last first. Returns what is left: a folder where someone else wrote stays."""
    left = []
    for place, name, remove in reversed(made):
        try:
            with _folder(top, place) as here:
                remove(name, dir_fd=here)
        except FileNotFoundError:
            pass
        except OSError:
            left.append(os.path.normpath(os.path.join(place, name)))
    return left


def install_export(built: Path, root: Path, dest: Path) -> int:
    """Copy a built project to its destination: all of it, or nothing when something there is in the way."""
    made, signals, handlers, created, top, done = [], [], {}, False, None, False
    try:
        dest = destination(root, dest)
        with contextlib.suppress(FileExistsError):
            dest.mkdir()
            created = True
        top = os.open(dest, FOLDER)
        with contextlib.suppress(OSError):  # not every disk has locks, and _copy replaces nothing without one either
            fcntl.flock(top, fcntl.LOCK_EX)
        taken, stays = _compare(built, dest)
        if taken:
            print(f"ERROR: nothing was written in {dest}. In the way there:", *taken, sep="\n  ", file=sys.stderr)
            return 1
        if stays:  # not the framework's
            document = json.loads((built / INVENTORY).read_text(encoding="utf-8"))
            document["files"] = {name: entry for name, entry in document["files"].items() if name not in stays}
            (built / INVENTORY).write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        disk = shutil.disk_usage(dest)  # one that is full to the last block may not even delete
        if disk.total and disk.free < sum(path.stat().st_size + 8192 for path in built.rglob("*")):
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):  # noted, so that none stops the cleaning
            if signal.getsignal(number) != signal.SIG_IGN:
                handlers[number] = signal.signal(number, lambda *_: signals.append(True))
        _copy(built, top, stays, made, signals)
        added = _add_lines(top, (built / IGNORE).read_bytes()) if IGNORE in stays else 0
        done = True
    except BaseException as exc:
        left = _undo(top, made) if made else []
        result = f"this could not be removed: {', '.join(left)}" if left else "nothing was written"
        print(f"ERROR: the export to {dest} stopped, {result}: {exc}", file=sys.stderr)
        return 1
    finally:
        for number, handler in handlers.items():
            signal.signal(number, handler)
        if top is not None:
            os.close(top)
        if created and not done:
            with contextlib.suppress(OSError):
                dest.rmdir()
    print(f"Exported portable template to {dest}")
    if README in stays:
        print(f"Kept as it was: {stays[README]}")
    if added:
        print(f"Added to {IGNORE}: {added} lines")
    return 0
