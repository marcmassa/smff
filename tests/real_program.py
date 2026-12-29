"""The program of this checkout, built as a person does it: `rs/build.sh`, in a copy, with the crates of rust_crates.py.

A suite that needs it has BASE_REGISTRY and RUSTUP_HOME in its environment, as the `.sh` of the suite leaves them.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import rust_crates
from program_support import PROGRAM, ROOT, digest, script
from test_rs_base_limit import invoke


def build(store):
    """Put it in `store`. Whoever already did it for this suite is enough. Returns its file."""
    if not store.exists():
        with tempfile.TemporaryDirectory(prefix='real-') as folder:
            place = Path(folder).resolve()
            here = place / 'checkout'
            shutil.copytree(ROOT / 'rs', here / 'rs', ignore=shutil.ignore_patterns('target', '.DS_Store'))
            shutil.copytree(ROOT / PROGRAM, here / PROGRAM, ignore=shutil.ignore_patterns('source'))
            for name in (ROOT / 'rs/inputs').read_text().splitlines():
                (here / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(ROOT / name, here / name) if (ROOT / name).is_dir() else shutil.copy2(ROOT / name, here / name)
            rust_crates.require(Path(os.environ['BASE_REGISTRY']), place / 'cargo/registry')
            env = dict(PATH=os.environ['PATH'], HOME=str(place), TMPDIR=str(place), CARGO_HOME=str(place / 'cargo'),
                       RUSTUP_HOME=os.environ['RUSTUP_HOME'], SMFF_PROGRAMS=str(store))
            done = invoke(here, 'nice', './rs/build.sh', env=env, check=False, timeout=110)
            if done.returncode:
                raise SystemExit(done.stderr.decode(errors='replace'))
    [receipt] = store.glob('*.*')
    return store / receipt.read_text().splitlines()[2]


def home_store():
    """Where the launcher looks in a suite: its home is one of its own (isolated.sh), never that of the person."""
    assert os.environ.get('SMFF_TEST_PLACE') and Path.home() == Path(os.environ['SMFF_TEST_PLACE']) / 'home'
    return Path.home() / '.local/share/smff/programs'


def stand_in(store, source, then='exit 0', version=True):
    """A script in the place of the program of a source, with its receipt: it says its version, and does `then` for any other order."""
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = subprocess.run(['bash', '-c', '. "$1"; find_store; echo "$target"', 'bash', ROOT / PROGRAM / 'run.sh'], capture_output=True, text=True, check=True).stdout.strip()
    said = f'[ "$1" != --version ] || {{ echo "smff {source}"; exit; }}\n' * version
    new = script(store / 'new', f'#!/bin/sh\n{said}{then}\n')
    place = store / digest(new)
    new.replace(place)
    (store / f'{source}.{target}').write_text(f'{source}\n{target}\n{place.name}\n')
    return place


def asked(project):
    return (project / PROGRAM / 'source').read_text().split()[0]
