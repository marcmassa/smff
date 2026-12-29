"""The real offline build of smff. The Python hook too, through its bootstrap branch, in a checkout that still has it."""
import json
import os
from pathlib import Path
import tempfile

import rust_crates
from .observe import Failure, run

ROOT = Path(__file__).resolve().parents[2]
BOOT = ROOT / '.agents/bootstrap.sh'
LISTENER = '.agents/lib/activity.py'
CATALOGUE = '.agents/schemas/modules.json'


def install(project):
    """The project's insight listener survives removal of the Python command at the switch."""
    listener = project / LISTENER
    listener.parent.mkdir(parents=True, exist_ok=True)
    listener.write_bytes((ROOT / LISTENER).read_bytes())
    # The framework running the command lives in the checkout. The fixture only needs
    # the module that receives this event, independent of the command's implementation.
    entry = dict(purpose='Local activity log', paths=[LISTENER], settings=['activity.enabled'],
                 listeners=[LISTENER], commands=[])
    catalog = project / CATALOGUE
    catalog.parent.mkdir(parents=True, exist_ok=True)
    catalog.write_bytes(json.dumps(dict(format_version=1, modules=dict(insight=entry))).encode())
    return [LISTENER, CATALOGUE]


def build(world):
    """A private target directory and a copy of only the crates in rs/Cargo.lock."""
    home = Path.home()
    registry = Path(os.environ.get('BASE_REGISTRY', Path(os.environ.get('CARGO_HOME', home / '.cargo')) / 'registry'))
    for folder in ('home', 'project', 'tmp'):
        (world / folder).mkdir()
    rust_crates.require(registry, world / 'cargo/registry')
    env = dict(PATH=os.environ['PATH'], HOME=str(world / 'home'), TMPDIR=str(world / 'tmp'),
               CARGO_HOME=str(world / 'cargo'), CARGO_NET_OFFLINE='true',
               RUSTUP_HOME=os.environ.get('RUSTUP_HOME', str(home / '.rustup')), RUSTUP_AUTO_INSTALL='0')
    argv = ['cargo', 'build', '--locked', '--offline', '-j', '4', '--manifest-path', ROOT / 'rs/Cargo.toml',
            '--target-dir', world / 'target', '-p', 'smff']
    _, code, _, err = run(world, argv, timeout=40, env=env)
    if code:
        raise Failure(err.decode(errors='replace'))
    return world / 'target/debug/smff'


def check(plan, mode, answers, timeout=5):
    import twins

    twins.validate(plan)
    left = None
    if mode != 'replay':
        if not (ROOT / '.agents/lib/agent_events.py').exists():
            raise Failure('the Python of this hook is gone; use replay')
        # bootstrap.sh takes its code from its own checkout and the project from ROOT_DIR.
        left = ['/bin/sh', '-c', 'ROOT_DIR="$PWD" exec "$0" on-agent "$@"', BOOT]
    with tempfile.TemporaryDirectory(prefix='twins-build-') as folder:
        program = build(Path(folder).resolve())
        twins.check(plan, python=left, rust=[program, 'on-agent', '--root', '{project}'],
                    mode=mode, answers=answers, timeout=timeout)
