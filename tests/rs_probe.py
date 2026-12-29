"""What the suites of `rs/kernel` share: they ask the Rust what they ask the Python. Nobody installs the probe that answers.

    import rs_probe, optional
    rs_probe.shadow(optional, 'installed', lambda module: ('optional.installed', dict(root=optional.ROOT, module=module)))
    rs_probe.run('test_modules_core')     # its tests, unchanged; every answer that is another is in rs_probe.DIFFERENT

The suite has to export RUSTUP_HOME and BASE_REGISTRY before it sources isolated.sh, as tests/test_rs_kernel.sh.
"""
import collections
import functools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import rust_crates
from test_rs_base_limit import invoke

ROOT = Path(__file__).resolve().parents[1]
ASKED, DIFFERENT = collections.Counter(), []
sys.path.insert(0, str(ROOT / '.agents/lib'))


class Raised(Exception):
    """An error of the Rust: its words, and `kind`, which is missing, late, refused or other."""

    def __init__(self, said, kind):
        super().__init__(said)
        self.kind = kind


@functools.cache
def probe():
    """Builds it once for each suite, in its temporary folder, from the crates of this computer."""
    work = Path(tempfile.mkdtemp(prefix='probe.')).resolve()
    rust_crates.require(Path(os.environ['BASE_REGISTRY']), work / 'cargo/registry')
    (work / 'home').mkdir()
    env = dict(PATH=os.environ['PATH'], HOME=str(work / 'home'), TMPDIR=str(work), CARGO_HOME=str(work / 'cargo'),
               CARGO_NET_OFFLINE='true', RUSTUP_HOME=os.environ['RUSTUP_HOME'], RUSTUP_AUTO_INSTALL='0')
    done = invoke(work, 'cargo', 'build', '--manifest-path', ROOT / 'rs/Cargo.toml', '--target-dir', work / 'target', '-p', 'kernel',
                  '--features', 'probe', '--example', 'probe', '--offline', '--locked', '-j', '4', env=env, check=False, timeout=110)
    if done.returncode:
        sys.exit(done.stderr.decode(errors='replace'))
    return work / 'target/debug/examples/probe'


def plain(value):
    """A value of Python as the probe writes it: bytes are a text with a character for each one."""
    if isinstance(value, bytes):
        return value.decode('latin-1')
    if isinstance(value, dict):
        return {key: plain(one) for key, one in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(one) for one in value]
    if isinstance(value, (set, frozenset)):
        return sorted(map(plain, value))
    return str(value) if isinstance(value, Path) else value


def start(name, **values):
    """The probe at work on one question, for a test that does something meanwhile."""
    child = subprocess.Popen([str(probe())], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    child.stdin.write(json.dumps(plain(dict(values, ask=name))).encode())
    child.stdin.close()
    child.stdin = None
    return child


def answer(child, seconds=60):
    """What it gave, in the last line that it writes; Raised for an error."""
    try:
        out, errors = child.communicate(timeout=seconds)
    except subprocess.TimeoutExpired:
        child.kill()
        child.communicate()
        raise
    if child.returncode:
        raise AssertionError(f'the probe ended with {child.returncode}: {errors.decode(errors="replace").strip()}')
    said = json.loads(out.splitlines()[-1])
    if 'raised' in said:
        raise Raised(said['raised'], said['kind'])
    return said['gave']


def ask(name, **values):
    ASKED[name] += 1
    return answer(start(name, **values))


def ended(work, *args, errors=(ValueError, OSError), **more):
    """What a call gave, or the words of its error, to compare it with another."""
    try:
        return 'gave', plain(work(*args, **more))
    except errors as error:
        return 'raised', str(error)


def same(test, mine, name, **values):
    """A test asks both: `mine` is a call without arguments to the Python."""
    one, two = ended(mine), ended(ask, name, errors=Raised, **values)
    test.assertEqual((one[0], json.dumps(one[1])), (two[0], json.dumps(two[1])), (name, values))


def shadow(module, function, question):
    """From here on each call to a function of Python is also asked to the Rust. `question` has the arguments of the function and
    gives the name and the values of what to ask, or None. It is asked before, for the function can change files; one that
    changes them needs two copies, and not this."""
    work = getattr(module, function)

    @functools.wraps(work)
    def both(*args, **more):
        asked = question(*args, **more)
        two = asked and ended(ask, asked[0], errors=(Raised, AssertionError), **asked[1])
        failed = None
        try:
            found = work(*args, **more)
            one = 'gave', plain(found)
        except (ValueError, OSError) as error:
            one, failed = ('raised', str(error)), error
        if asked and json.dumps(one) != json.dumps(two):
            DIFFERENT.append((asked, one, two))
        if failed:
            raise failed
        return found
    for known in list(sys.modules.values()):
        if getattr(known, function, None) is work:
            setattr(known, function, both)


def run(*names):
    """Runs the tests of today, with their shadows, and says whether they pass."""
    tests = unittest.defaultTestLoader.loadTestsFromNames(names)
    return unittest.TextTestRunner(verbosity=0).run(tests).wasSuccessful()
