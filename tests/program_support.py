"""What the suites of the program share: a checkout with its history, a Cargo that is only a script, and a private store."""
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = Path('.agents/program')
BOOT = './.agents/bootstrap.sh'
# It leaves a line for each build, and its program answers as the real one. $DURING is a script to run in the middle.
CARGO = '''#!/bin/sh
echo built >> "${0%/*}/built"
[ ! -x "${0%/*}/during" ] || "${0%/*}/during" || exit 1
while [ "$1" != --target-dir ]; do shift; done
mkdir -p "$2/release"
{ printf '#!/bin/sh\\n# %s\\n' "$(cksum < smff/src/main.rs)"; echo "echo smff $SMFF_SOURCE"; } > "$2/release/smff"
chmod 755 "$2/release/smff"
'''


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_digest(root):
    """Compute the expected request independently of the launcher and the build."""
    inputs = ['rs'] + (root / 'rs/inputs').read_text().splitlines()
    files = set()
    for name in inputs:
        path = root / name
        for item in path.rglob('*') if path.is_dir() else [path]:
            if item.is_file() and root / 'rs/target' not in item.parents and item.name != '.DS_Store':
                files.add(item.relative_to(root).as_posix())
    listing = ''.join(f'{name} {digest(root / name)}\n' for name in sorted(files))
    return hashlib.sha256(listing.encode()).hexdigest()


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)
    return path


def false_tool(folder, name, before='', after=''):
    """A tool that does something else around its work. The real one has its whole path: by name it would find this again."""
    real = shutil.which(name)
    return script(folder / name, f'#!/bin/sh\n{before}\n{shlex.quote(real)} "$@"\n{after}\n')


def start(where, args, env):
    return subprocess.Popen([str(arg) for arg in args], cwd=where, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, start_new_session=True)


def finish(process, seconds=90):
    """What it said. After that time, all that it started is killed with it."""
    try:
        return process.communicate(timeout=seconds)
    except BaseException:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise


class ProgramTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        # Every folder of the tests has a space in its name: the home, the store, the checkout, the project and the tools.
        self.root = Path(directory.name).resolve() / 'a person'
        self.root.mkdir()
        self.data = self.root / 'data'
        self.store = self.data / 'programs'
        self.home = self.root / 'home'
        self.home.mkdir()
        self.env = dict(PATH=os.environ['PATH'], RUSTUP_HOME=os.environ['RUSTUP_HOME'], HOME=str(self.home),
                        TMPDIR=str(self.root), SMFF_PROGRAMS=str(self.store), GIT_CONFIG_GLOBAL='/dev/null',
                        GIT_CONFIG_NOSYSTEM='1', CARGO_NET_OFFLINE='true', PYTHONDONTWRITEBYTECODE='1')

    def share_crates(self, cargo_home):
        """A Cargo home with the crates that the suite copied, and nothing else."""
        (cargo_home / 'registry').mkdir(parents=True)
        for name in ('cache', 'index'):
            (cargo_home / 'registry' / name).symlink_to(Path(os.environ['SMFF_TEST_CRATES']) / name)
        return cargo_home

    def command(self, where, *args, code=0, **more):
        process = start(where, args, dict(self.env, **more))
        said = finish(process)
        self.assertEqual(process.returncode, code, (args, *said))
        return subprocess.CompletedProcess(args, process.returncode, *said)

    def git(self, where, *args):
        return self.command(where, 'git', '-c', 'user.name=Example', '-c', 'user.email=person@example.com', *args).stdout.strip()

    def commit(self, where):
        self.git(where, 'add', '-A')
        self.git(where, 'commit', '-qm', 'A version')

    def script_cargo(self):
        """From here on Cargo is the script, in a folder that is returned: `built` counts its builds."""
        folder = self.root / 'tools/bin'
        script(folder / 'cargo', CARGO)
        script(folder / 'rustc', '#!/bin/sh\n[ "$RUSTUP_AUTO_INSTALL" = 0 ] && cd "${0%/*}/.." && pwd\n')
        self.env['PATH'] = f'{folder}:{self.env["PATH"]}'
        return folder

    def builds(self):
        path = self.root / 'tools/bin/built'
        return len(path.read_text().splitlines()) if path.exists() else 0

    def checkout(self, name='checkout'):
        """The source and the launcher, with no history yet."""
        here = self.root / name
        shutil.copytree(ROOT / 'rs', here / 'rs', ignore=shutil.ignore_patterns('target', '.DS_Store'))
        shutil.copytree(ROOT / PROGRAM, here / PROGRAM, ignore=shutil.ignore_patterns('source'))
        for name in (ROOT / 'rs/inputs').read_text().splitlines():
            path = ROOT / name
            if path.is_dir():
                shutil.copytree(path, here / name)
            else:
                (here / name).parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(path, here / name)
        return here

    def history(self, name='checkout'):
        here = self.checkout(name)
        (here / '.gitignore').write_text('/.agents/program/source\n')
        self.git(here, 'init', '-q')
        self.commit(here)
        return here

    def edit(self, checkout, text='another version'):
        """Another version of the source; its digest."""
        with (checkout / 'rs/smff/src/main.rs').open('a') as code:
            code.write(f'// {text}\n')
        return source_digest(checkout)

    def template(self, name='template'):
        """The whole checkout, without tests, in a commit of its own."""
        here = self.root / name
        shutil.copytree(ROOT, here, symlinks=True, ignore=lambda folder, names: [
            item for item in names if item in ('.git', '.DS_Store', '__pycache__', 'target', '.harness')
            or Path(folder) == ROOT and item in ('tests', '.claude', '.codex', '.cursor', '.gemini')
            or Path(folder) == ROOT / PROGRAM and item == 'source'])
        self.git(here, 'init', '-q')
        self.commit(here)
        return here

    def project(self, source, name='project', uncommitted=False):
        """The two files that a project has, with no inventory: what the launcher looks at by itself."""
        here = self.root / name
        (here / PROGRAM).mkdir(parents=True)
        shutil.copy2(ROOT / PROGRAM / 'run.sh', here / PROGRAM)
        (here / PROGRAM / 'source').write_text(source + '\n' + 'uncommitted\n' * uncommitted)
        return here

    def launch(self, project, code=0, **more):
        return self.command(project, 'bash', PROGRAM / 'run.sh', project, '--version', code=code, **more)

    def refused(self, project, reason, **more):
        """The launcher ran nothing, exited 2 and said why."""
        said = self.launch(project, code=2, **more)
        self.assertEqual(said.stdout, '')
        self.assertIn('No program was run: ', said.stderr)
        self.assertRegex(said.stderr, reason)
        return said.stderr

    def receipt(self, source):
        [path] = self.store.glob(source + '.*')
        return path

    def installed(self, source):
        return self.store / self.receipt(source).read_text().splitlines()[2]
