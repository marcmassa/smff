"""Offline checks for rs/. Only the framework checkout runs these."""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile

from program_support import ROOT, source_digest
import rust_crates
from test_rs_base_limit import invoke

PROGRAM_BYTES = 12_000_000
# Without tests. Each unit of FEAT-023 has 2.2 times the bytes that rs/ported.txt gave it at first, and one that needs more stops
# and asks. `changes` has the limit of its own spec.
MODULE_BYTES = {
    'base': 80_000, 'kernel': 146_000, 'log': 33_000, 'insight': 163_000, 'checks': 145_000, 'pace': 118_000, 'proofs': 106_000,
    'flow': 81_000, 'briefs': 140_000, 'factory': 69_000, 'team': 271_000, 'render': 243_000, 'gates': 109_000, 'shell': 120_000,
    'update': 203_000, 'release': 41_000, 'changes': 200_000, 'look': 83_000, 'orders': 178_000, 'create': 79_000, 'panel': 537_000}
FILE_BYTES = 20_000


class Refusal(Exception):
    """Report one failed check and its diagnostic."""


def handle_signals():
    # Unwind invoke() and ProgramTest.command() so that a cancelled suite
    # kills even a compiler or fixture in a separate process group.
    def stop(number, _frame):
        sys.exit(128 + number)

    for number in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
        signal.signal(number, stop)


def run(cwd, env, *args):
    try:
        done = invoke(cwd, *args, env=env, check=False, timeout=60)
    except subprocess.TimeoutExpired as error:
        raise Refusal(f'{args[0]} {args[1]} timed out after 60 seconds') from error
    if done.returncode:
        said = (done.stdout + done.stderr).decode(errors='replace').strip()
        raise Refusal(f'{args[0]} {args[1]} failed\n{said}')
    return done.stdout.decode()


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
        if not {'MIT', 'Apache-2.0'}.intersection(license_.split(' OR ')):
            raise Refusal(f"{package['name']} needs MIT or Apache-2.0, has {license_!r}")


def prepare(root, work):
    cargo = shutil.which('cargo')
    if not cargo or not os.path.isabs(cargo):
        raise Refusal('Rust checks need cargo in PATH')
    one_language(root)
    home, cache, source = work / 'home', work / 'cargo', work / 'src'
    home.mkdir()
    cache.mkdir()
    env = dict(PATH='/usr/bin:/bin', HOME=str(home), TMPDIR=str(work), CARGO_HOME=str(cache),
               CARGO_NET_OFFLINE='true', RUSTUP_HOME=os.environ['RUSTUP_HOME'], RUSTUP_AUTO_INSTALL='0',
               GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
    # Use the same input set as build.sh, including rs/inputs but never rs/target.
    names = run(root, env, 'bash', '-c', 'source rs/source.sh && source_files')
    for name in names.splitlines():
        dest = source / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, dest)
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
    # Ask rustup outside the checkout, then use the toolchain directly.
    env['PATH'] = f'{Path(cargo).parent}:/usr/bin:/bin'
    sysroot = Path(run('/', env, 'rustc', '--print', 'sysroot').strip())
    target = root / 'rs/target'
    env.update(PATH=f'{sysroot}/bin:/usr/bin:/bin', DYLD_FALLBACK_LIBRARY_PATH=str(sysroot / 'lib'),
               CARGO_TARGET_DIR=str(target), SMFF_SOURCE=source_digest(source),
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
    build = ('--offline', '--locked', '--target-dir', str(target), '-j', '4')
    # fmt accepts neither flag. Its metadata lookup inherits CARGO_NET_OFFLINE.
    run(rs, env, 'cargo', 'fmt', '--all', '--check')
    run(rs, env, 'cargo', 'clippy', *build, '--workspace', '--all-targets', '--all-features',
        '--no-deps', '--', '-D', 'warnings', '-F', 'unsafe-code')
    run(rs, env, 'cargo', 'test', *build, '--workspace', '--all-features')
    run(rs, env, 'cargo', 'build', *build, '--release', '--bin', 'smff')
    size = (target / 'release/smff').stat().st_size
    if size > PROGRAM_BYTES:
        raise Refusal(f'release/smff has {size} bytes, exceeds {PROGRAM_BYTES}')


def check(root):
    with tempfile.TemporaryDirectory() as folder:
        verify(*prepare(root, Path(folder).resolve()))


if __name__ == '__main__':
    handle_signals()
    try:
        check(ROOT)
    except (Refusal, OSError) as error:
        sys.exit(str(error))
