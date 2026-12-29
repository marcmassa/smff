"""The crates of rs/Cargo.lock for the suites that build with the real Cargo: a copy, with nothing else of the person.

    rust_crates.py REGISTRY DESTINATION    copies them; without one of them it says which `cargo fetch` to run, and fails
"""
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]


def archives(lock):
    """Cargo's generated registry records, including target-specific versions."""
    for package in lock.read_text().split('[[package]]')[1:]:
        fields = dict(re.findall(r'^(name|version|source|checksum) = "([^"]+)"', package, re.M))
        if fields.get('source', '').startswith('registry+'):
            yield fields['name'], fields['version'], fields['checksum']


def locked(lock=ROOT / 'rs/Cargo.lock'):
    """The name and the version of each crate that is downloaded."""
    return [(name, version) for name, version, _ in archives(lock)]


def place(name):
    """Where an index has a crate."""
    name = name.lower()
    return f'{len(name)}/{name}' if len(name) < 3 else f'3/{name[0]}/{name}' if len(name) == 3 else f'{name[:2]}/{name[2:4]}/{name}'


def copy(registry, destination, lock=ROOT / 'rs/Cargo.lock'):
    """Copies `cache` and `index` of those crates; returns the ones that are not there."""
    absent = []
    for name, version, checksum in archives(lock):
        if not re.fullmatch(r'[a-zA-Z0-9._+-]+', name + version):
            sys.exit('Cargo.lock contains an invalid crate name or version')
        found = False
        for crate in registry.glob(f'cache/index.crates.io-*/{name}-{version}.crate'):
            index = registry / 'index' / crate.parent.name
            files = [crate, index / '.cache' / place(name), index / 'config.json']
            if not all(path.is_file() for path in files):
                continue
            for path in files:
                target = destination / path.relative_to(registry)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
            if hashlib.sha256((destination / crate.relative_to(registry)).read_bytes()).hexdigest() != checksum:
                sys.exit(f'{crate} does not match Cargo.lock')
            found = True
        if not found:
            absent.append(f'{name} {version}')
    return absent


def require(registry, destination, lock=ROOT / 'rs/Cargo.lock'):
    missing = copy(registry, destination, lock)
    if missing:
        sys.exit(f'This suite needs crates from crates.io ({", ".join(missing)}). Download them: '
                 f'cargo fetch --locked --manifest-path={shlex.quote(str(ROOT / "rs/Cargo.toml"))}')


def local_registry(cargo_home, folder):
    """The same crates as Cargo reads a registry from a folder; the settings that put it in the place of crates.io."""
    for name, _version in locked():
        [entry] = (cargo_home / 'registry/index').glob(f'*/.cache/{place(name)}')
        lines = [part for part in entry.read_bytes().split(b'\0') if part.startswith(b'{')]
        target = folder / 'index' / place(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b'\n'.join(lines) + b'\n')
    for crate in (cargo_home / 'registry/cache').glob('*/*.crate'):
        shutil.copyfile(crate, folder / crate.name)
    return f'[source.crates-io]\nreplace-with = "local"\n[source.local]\nlocal-registry = {json.dumps(str(folder))}\n'


if __name__ == '__main__':
    require(Path(sys.argv[1]), Path(sys.argv[2]))
