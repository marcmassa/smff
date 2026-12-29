"""Offline checks for rs/, over a copy in a folder that stays. Only the framework checkout runs these.

    rust_check.py [--fresh]    RUST_KEPT says where the folders that stay are; --fresh begins with an empty one
    rust_check.py --tools      only looks for what the suites need
"""
from contextlib import contextmanager, suppress
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

from program_support import ROOT, source_digest
import rust_crates
from test_rs_base_limit import group

PROGRAM_BYTES = 12_000_000
# Without tests. Each unit of FEAT-023 has 2.2 times the bytes that rs/ported.txt gave it at first, and one that needs more stops
# and asks. `changes` has the limit of its own spec.
MODULE_BYTES = {
    'base': 80_000, 'kernel': 150_000, 'log': 33_000, 'insight': 163_000, 'checks': 200_000, 'pace': 118_000, 'proofs': 130_000,
    'flow': 81_000, 'briefs': 140_000, 'factory': 140_000, 'team': 271_000, 'render': 243_000, 'gates': 109_000, 'shell': 120_000,
    'update': 203_000, 'release': 41_000, 'changes': 200_000, 'look': 83_000, 'orders': 178_000, 'create': 79_000, 'panel': 537_000}
FILE_BYTES = 20_000
SECONDS = 180  # for one command
# How many checkouts are checked at once without waiting, and what one folder may have before it begins from nothing.
FOLDERS = 3
KEPT_BYTES = 1_000_000_000
NOTES = '.rustc_info.json'  # what Cargo asked the compiler. Each command writes it, so it is asked again each time


class Refusal(Exception):
    """Report one failed check and its diagnostic."""


def handle_signals():
    # Unwind run() and ProgramTest.command() so that a cancelled suite
    # kills even a compiler or fixture in a separate process group.
    def stop(number, _frame):
        sys.exit(128 + number)

    for number in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
        signal.signal(number, stop)


def run(cwd, env, *args):
    # The lock of the folder goes to each child: one that outlives this process still holds it.
    with group(args, cwd=cwd, env=env, close_fds=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            out, err = child.communicate(timeout=SECONDS)
        except subprocess.TimeoutExpired as error:
            raise Refusal(f'{args[0]} {args[1]} timed out after {SECONDS} seconds') from error
        # A test may leave one that sleeps, and it would hold the folder: the next run would begin another from nothing.
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(child.pid, signal.SIGKILL)
    if child.returncode:
        raise Refusal(f'{args[0]} {args[1]} failed\n{(out + err).decode(errors="replace").strip()}')
    return out.decode()


def limits(rs):
    totals = {}
    for path in rs.parent.rglob('*.rs'):
        if rs not in path.parents:
            raise Refusal(f'{path.relative_to(rs.parent)} is code outside rs/, which no limit counts')
    for path in rs.rglob('*.rs'):
        size = path.stat().st_size
        name = path.relative_to(rs)
        if size > FILE_BYTES:
            raise Refusal(f'{name} has {size} bytes, exceeds {FILE_BYTES}')
        if len(name.parts) > 1 and name.parts[1] != 'tests':
            module = name.parts[0]
            totals[module] = totals.get(module, 0) + size
    for module, size in totals.items():
        if module == 'smff':  # command dispatcher, measured as the linked program
            continue
        if module not in MODULE_BYTES:
            raise Refusal(f'{module} needs a source limit in MODULE_BYTES')
        if size > MODULE_BYTES[module]:
            raise Refusal(f'{module} has {size} bytes without tests, exceeds {MODULE_BYTES[module]}')


def lints(rs):
    """A crate that does not take the lints of the workspace could have `unsafe` in what only a release compiles."""
    for path in rs.glob('*/Cargo.toml'):
        if not re.search(r'^\[lints\]\nworkspace = true$', path.read_text(), re.M):
            raise Refusal(f'{path.relative_to(rs)} does not take the lints of the workspace')


def one_language(root):
    modules = json.loads((root / '.agents/schemas/modules.json').read_text())['modules']
    needs = {'program'}
    while more := {name for name, spec in modules.items() if needs.intersection(spec.get('needs', []))} - needs:
        needs.update(more)
    for name in needs:
        for entry in modules[name]['paths']:
            path = root / entry
            files = path.rglob('*') if path.is_dir() else [path]
            for file in files:
                relative = file.relative_to(root)
                if relative.parts[0] == 'tests' or not file.is_file():
                    continue
                with file.open('rb') as stream:
                    first = stream.readline(256)
                if file.suffix == '.py' or re.match(rb'#!.*\bpython[0-9.]*\b', first):
                    raise Refusal(f'{name} uses program and contains Python in {relative}')


def crates(rs):
    allowed = set()
    for line in (rs / 'crates.txt').read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        name, *reason = line.split(maxsplit=1)
        if not reason or name in allowed:
            raise Refusal(f'crates.txt needs one entry with a reason for {name}')
        allowed.add(name)
    lock = rs / 'Cargo.lock'
    sources = re.findall(r'^source = "(.+)"', lock.read_text(), re.M)
    if any(source != 'registry+https://github.com/rust-lang/crates.io-index' for source in sources):
        raise Refusal('Cargo.lock may use only crates.io')
    difference = allowed ^ {name for name, _ in rust_crates.locked(lock)}
    if difference:
        raise Refusal(f'crates.txt and Cargo.lock disagree on {", ".join(sorted(difference))}')


def licenses(metadata):
    for package in metadata['packages']:
        if package['id'] in metadata['workspace_members']:
            continue
        if not package['source']:
            raise Refusal(f"{package['name']} is outside the workspace and crates.io")
        license_ = package['license'] or ''
        if not {'MIT', 'Apache-2.0'}.intersection(re.split(r' OR |/', license_)):
            raise Refusal(f"{package['name']} needs MIT or Apache-2.0, has {license_!r}")


def away(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        # A test may have closed a folder: each one is opened before it is listed.
        path.chmod(0o700)
        for folder, folders, _ in os.walk(path):
            for name in folders:
                if not os.path.islink(os.path.join(folder, name)):
                    os.chmod(os.path.join(folder, name), 0o700)
        shutil.rmtree(path)


def private(folder):
    """Where others can write, as in /tmp, only its sticky bit keeps them from putting another folder in the place of this one."""
    try:
        above = folder.parent.stat()
        if above.st_mode & 0o022 and not above.st_mode & stat.S_ISVTX or above.st_uid not in (0, os.getuid()):
            raise Refusal(f'Others can change what is in {folder.parent}. Set TMPDIR to a folder of yours')
        folder.mkdir(mode=0o700)
    except FileExistsError:
        pass
    except FileNotFoundError as error:
        raise Refusal(f'{folder.parent} is not there. Set TMPDIR to a folder of yours') from error
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise Refusal(f'{folder} is not a private folder of this person. Delete it')


@contextmanager
def hold(root, place):
    """One of the folders that stay, for this run alone: the one this checkout had, or the oldest that is free, or a new one."""
    place = place.parent.resolve() / place.name
    if root.resolve() in (place, *place.parents):
        raise Refusal(f'{place} is inside the checkout. Set TMPDIR to a folder outside')
    private(place)
    locks = [place / f'{number}.lock' for number in range(1, FOLDERS + 1)]

    def order(path):
        try:
            return path.read_text() != str(root), False, path.stat().st_mtime
        except FileNotFoundError:
            return True, True, 0
    waits = False
    while True:
        for path in sorted(locks, key=order):
            lock = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                os.close(lock)
                continue
            try:
                os.set_inheritable(lock, True)
                os.ftruncate(lock, 0)
                os.write(lock, str(root).encode())
                yield path.with_suffix('')
            finally:
                os.close(lock)
            return
        if not waits:
            print(f'Waiting: the {FOLDERS} folders in {place} are in use, by {", ".join(path.read_text() for path in locks)}',
                  file=sys.stderr, flush=True)
        waits = True
        time.sleep(0.3)


def mirror(root, names, source):
    """Make `source` those files and nothing else. Cargo looks at dates: what is written has the date of now."""
    source.mkdir(exist_ok=True)
    wanted, there, left, folders = set(names), set(), [], []

    def fail(error):
        raise error
    for folder, inner, files in os.walk(source, topdown=False, onerror=fail):
        for path in (Path(folder, name) for name in files + inner):
            info, name = path.lstat(), path.relative_to(source).as_posix()
            if stat.S_ISDIR(info.st_mode):
                folders.append(path)
            elif not stat.S_ISREG(info.st_mode) or info.st_nlink > 1 or name not in wanted:
                left.append(path)
            else:
                there.add(name)  # as the disk writes it: many disks find `Serve.rs` when it is `serve.rs`
    new = {name: data for name in names
           if (data := (root / name).read_bytes()) != ((source / name).read_bytes() if name in there else None)}
    # Cargo sees no file that comes to be, as a second `a/mod.rs` or a clippy.toml. So a crate with any change is built whole.
    # Before the change: if this is stopped in the middle, the next time it is still seen.
    changed = [*new, *(path.relative_to(source).as_posix() for path in left)]
    for crate in {name.split('/')[1] for name in changed if re.match('rs/[^/]+/', name)}:
        for path in (source / 'rs' / crate).rglob('*'):
            os.utime(path, follow_symlinks=False)
    for path in left:
        path.unlink()
    for path in folders:
        if not any(path.iterdir()):
            path.rmdir()
    for name, data in new.items():
        dest = source / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.unlink(missing_ok=True)
        dest.write_bytes(data)


def contents(target):
    """The sum and the date of each file: by the dates Cargo decides. Without that of the programs and the examples, which
    Cargo copies again each time. Also the bytes of all, and the last date."""
    found, size, last = {}, 0, 0

    def fail(error):
        raise error
    for folder, folders, files in os.walk(target, onerror=fail):
        for path in (Path(folder, name) for name in files + folders):
            info, name = path.lstat(), path.relative_to(target).as_posix()
            if stat.S_ISDIR(info.st_mode) or name == NOTES:
                continue
            if not stat.S_ISREG(info.st_mode):
                return None, 0, 0
            found[name] = [hashlib.sha256(path.read_bytes()).hexdigest(), 0 if re.fullmatch('[^/]+/(examples/)?[^/]+', name) else info.st_mtime_ns]
            size, last = size + info.st_size, max(last, info.st_mtime_ns)
    return found, size, last


def reusable(folder, made):
    """Why nothing that was built before can be used, or None."""
    target, record = folder / 'target', folder / 'built.json'
    if target.is_symlink() or not target.is_dir():
        return 'nothing was built here'
    try:
        kept = json.loads(record.read_text())
    except (OSError, ValueError):
        return 'the run of before did not end, or the clock went back'
    try:
        found, size, last = contents(target)
    except OSError as error:
        return f'what was built cannot be read: {error}'
    if kept.get('made') != made:
        return 'the compiler, its settings or the crates are others'
    if found is None or kept.get('files') != found:
        return 'what was built has changed since then'
    if max(last, kept['at']) > time.time_ns():
        return 'the clock went back'
    if size > KEPT_BYTES:
        return f'it had {size} bytes'
    return None


def settings(rs, env):
    """What decides how all the crates are built. Of the files of no crate, the lists and the scripts do not."""
    shared = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in rs.iterdir()
              if path.is_file() and path.suffix not in ('.txt', '.sh')}
    return [run(rs, env, 'rustc', '-vV'), env['CARGO_ENCODED_RUSTFLAGS'], shared]


def built(target, made):
    files, _, last = contents(target)
    return json.dumps(dict(made=made, files=files, at=max(last, time.time_ns())))  # the clock can go back during the build


def forget_the_future(record):
    """Dates written now would be older than those of a build from before the clock went back, and it can go forward again."""
    try:
        late = json.loads(record.read_text())['at'] > time.time_ns()
    except (OSError, ValueError, KeyError, TypeError):
        late = True
    if late:
        away(record)


def prepare(root, work):
    cargo = shutil.which('cargo')
    if not cargo or not os.path.isabs(cargo):
        raise Refusal('Rust checks need cargo in PATH')
    one_language(root)
    home, cache, source = work / 'home', work / 'cargo', work / 'src'
    if work.is_symlink():
        work.unlink()
    private(work)
    for path in work.iterdir():
        if path.name not in ('src', 'target', 'built.json') or path.is_symlink():
            away(path)
    if (work / 'target').is_dir():
        away(work / 'target' / NOTES)
    for path in (home, cache, work / 'tmp'):
        path.mkdir()
    env = dict(PATH='/usr/bin:/bin', HOME=str(home), TMPDIR=str(work / 'tmp'), CARGO_HOME=str(cache),
               CARGO_INCREMENTAL='0', CARGO_NET_OFFLINE='true', RUSTUP_HOME=os.environ['RUSTUP_HOME'], RUSTUP_AUTO_INSTALL='0',
               GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
    # Use the same input set as build.sh, including rs/inputs but never rs/target.
    names = run(root, env, 'bash', '-c', 'source rs/source.sh && source_files').splitlines()
    forget_the_future(work / 'built.json')
    try:
        mirror(root, names, source)
    except OSError:
        away(source)
        mirror(root, names, source)
    rs = source / 'rs'
    limits(rs)
    lints(rs)
    crates(rs)
    rust_crates.require(Path(os.environ['BASE_REGISTRY']), cache / 'registry', rs / 'Cargo.lock')
    for parent in (rs, *rs.parents):
        for filename in ('config', 'config.toml'):
            config = parent / '.cargo' / filename
            if config.exists() or config.is_symlink():
                raise Refusal(f'Cargo would read {config}. Use a clean source and TMPDIR')
    for parent in rs.parents:
        for filename in ('clippy.toml', '.clippy.toml'):
            config = parent / filename
            if config.exists() or config.is_symlink():
                raise Refusal(f'Clippy would read {config}. Use a clean source and TMPDIR')
    # Ask rustup outside the checkout, then use the toolchain directly.
    env['PATH'] = f'{Path(cargo).parent}:/usr/bin:/bin'
    sysroot = Path(run('/', env, 'rustc', '--print', 'sysroot').strip())
    env.update(PATH=f'{sysroot}/bin:/usr/bin:/bin', DYLD_FALLBACK_LIBRARY_PATH=str(sysroot / 'lib'),
               CARGO_TARGET_DIR=str(work / 'target'), SMFF_SOURCE=source_digest(source),
               CARGO_ENCODED_RUSTFLAGS=f'--remap-path-prefix={work}=/smff\x1f--remap-path-prefix={sysroot}=/rust')
    flags = ('--offline', '--locked')
    licenses(json.loads(run(rs, env, 'cargo', 'metadata', *flags, '--format-version', '1')))
    if sys.platform == 'darwin':
        # /usr/bin/git first starts Xcode's tool lookup in a fresh TMPDIR.
        # Finish that before base times the Git child with its two-second deadline.
        run(rs, env, 'git', '--version')
    return rs, env


def verify(rs, env):
    target = Path(env['CARGO_TARGET_DIR'])
    folder, record = target.parent, target.parent / 'built.json'
    build = ('--offline', '--locked', '--target-dir', str(target), '-j', '4')
    # fmt accepts neither flag. Its metadata lookup inherits CARGO_NET_OFFLINE.
    run(rs, env, 'cargo', 'fmt', '--all', '--check')
    made = settings(rs, env)
    if why := reusable(folder, made):
        print(f'{folder}: from nothing, {why}', file=sys.stderr, flush=True)
        away(target)
    record.unlink(missing_ok=True)
    try:
        run(rs, env, 'cargo', 'clippy', *build, '--workspace', '--all-targets', '--all-features',
            '--no-deps', '--', '-D', 'warnings', '-F', 'unsafe-code')
        run(rs, env, 'cargo', 'test', *build, '--workspace', '--all-features', '--no-run')
        run(rs, env, 'cargo', 'build', *build, '--release', '--bin', 'smff')
    finally:
        # Before any test runs: what one leaves in the target is not taken for something that was built.
        kept = built(target, made)
        record.write_text(kept)
    size = (target / 'release/smff').stat().st_size
    if size > PROGRAM_BYTES:
        raise Refusal(f'release/smff has {size} bytes, exceeds {PROGRAM_BYTES}')
    try:
        run(rs, env, 'cargo', 'test', *build, '--workspace', '--all-features')
    finally:
        away(record)
        record.write_text(kept)


def check(root, place, fresh=False):
    with hold(root, place) as folder:
        if fresh:
            away(folder)
        verify(*prepare(root, folder))


def tools():
    if not shutil.which('cargo'):
        raise Refusal('Rust checks need cargo in PATH')
    with tempfile.TemporaryDirectory() as folder:
        rust_crates.require(Path(os.environ['BASE_REGISTRY']), Path(folder))


if __name__ == '__main__':
    handle_signals()
    try:
        if sys.argv[1:] == ['--tools']:
            tools()
        elif sys.argv[1:] in ([], ['--fresh']):
            check(ROOT, Path(os.environ['RUST_KEPT']), fresh=bool(sys.argv[1:]))
        else:
            sys.exit('Usage: bash tests/test_rust_code.sh [--fresh]')
    except (Refusal, OSError) as error:
        sys.exit(str(error))
