"""A small repository with a main line and a branch, and what `rs/changes` says of it. An `origin` is a folder of the test."""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time

from m1_support import ROOT, RepositoryTest
import proof_code
import rust_crates
from test_rs_base_limit import invoke

FEATURES = {'features': [{'id': 'F-1', 'name': 'total', 'status': 'in_progress', 'proofs': 1}]}
if 'SMFF_TEST_PLACE' not in os.environ:
    sys.exit('run it with its suite, tests/test_changes.sh, which gives it a home of its own')


def build():
    """The program and the probe, once for all of the suite, from the crates of this computer. CHANGES_PROBE is another that is built already."""
    if 'CHANGES_PROBE' in os.environ:
        return Path(os.environ['CHANGES_PROBE'])
    work = Path(os.environ['SMFF_TEST_PLACE']).resolve() / 'probe'
    made = work / 'target/debug/examples/probe'
    if made.is_file():
        return made
    rust_crates.require(Path(os.environ['BASE_REGISTRY']), work / 'cargo/registry')
    env = dict(PATH=os.environ['PATH'], HOME=os.environ['HOME'], TMPDIR=os.environ['TMPDIR'], CARGO_HOME=str(work / 'cargo'),
               CARGO_NET_OFFLINE='true', RUSTUP_HOME=os.environ['RUSTUP_HOME'], RUSTUP_AUTO_INSTALL='0')
    done = invoke(work, 'cargo', 'build', '--manifest-path', ROOT / 'rs/Cargo.toml', '--target-dir', work / 'target', '-p', 'changes', '-p', 'smff',
                  '--features', 'changes/probe', '--example', 'probe', '--bin', 'smff', '--offline', '--locked', '-j', '4', env=env, check=False, timeout=110)
    if done.returncode:
        sys.exit(done.stderr.decode(errors='replace'))
    return made


class ChangesTest(RepositoryTest):
    @classmethod
    def setUpClass(cls):
        cls.probe = build()

    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.shop, self.home, self.tmp = (self.root / name for name in ('shop', 'home', 'tmp'))
        for folder in (self.shop, self.home, self.tmp):
            folder.mkdir()
        self.git('init', '-q', '-b', 'main')
        self.write('a.txt', 'one\ntwo\nthree\nfour\n')
        self.write('b.txt', 'other\n')
        self.first = self.save('start')

    def git(self, *args, cwd=None, ok=True):
        return self.command('git', '-c', 'user.name=T', '-c', 'user.email=t@example.com', '-c', 'commit.gpgSign=false', '-c',
                            'core.hooksPath=/dev/null', *args, cwd=cwd or self.shop, ok=ok).stdout

    def write(self, name, text, folder=None):
        path = (folder or self.shop) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
        return path

    def save(self, message='work', cwd=None):
        self.git('add', '-A', cwd=cwd)
        self.git('commit', '-q', '--allow-empty', '-m', message, cwd=cwd)
        return self.commit(cwd=cwd)

    def commit(self, name='HEAD', cwd=None):
        return self.git('rev-parse', name, cwd=cwd).strip()

    def branch(self, name, files, start='main'):
        """The commit of a new branch with these files; the folder goes back to the main line."""
        self.git('switch', '-q', '-c', name, start)
        for file, text in files.items():
            self.write(file, text)
        made = self.save(name)
        self.git('switch', '-q', 'main')
        return made

    def tree(self, name, branch, start='main'):
        """The folder of a new worktree."""
        self.git('worktree', 'add', '-q', '-b', branch, str(self.root / name), start)
        return self.root / name

    def review(self, commit, folder=None, **more):
        """The record of a review of a commit."""
        self.write('feature_list.json', json.dumps(FEATURES), folder)
        said = dict(dict(decision='approved', reviewer='Eva', evidence_ref='chat', at='2026-12-28T10:00:00Z', revision=commit, branch='feat/total',
                         code=proof_code.code(self.shop, commit)), **more)
        self.write('progress/proofs/total.json', json.dumps({'format_version': 1, 'feature_id': 'F-1', 'review': said}), folder)

    def line(self, word, name='total'):
        """The lines of a change that begin with a word."""
        return [line.strip() for line in self.changes(name).splitlines() if line.startswith((f'  {word}: ', f'  {word} with ', f'  {word} of '))]

    def ask(self, **question):
        """What the Rust gives; ValueError for its error. The settings of the person are those of a home of the test."""
        env = dict(PATH=self.env['PATH'], HOME=str(self.home), TMPDIR=str(self.tmp), **question.pop('env', {}))
        done = invoke(self.root, self.probe, env=env, data=json.dumps(dict({'root': str(self.shop)}, **question)).encode(), check=False)
        self.assertEqual(done.returncode, 0, done.stderr.decode(errors='replace'))
        self.assertEqual([*self.tmp.glob('smff-changes-*')], [], 'the temporary folder goes at the end')
        said = json.loads(done.stdout)
        if 'raised' in said:
            raise ValueError(said['raised'])
        return said['gave']

    def changes(self, *args, root=None, code=0, env={}, text=None):
        """What the command prints, as a person gives it; of one that fails, its error."""
        env = dict(dict(PATH=self.env['PATH'], HOME=str(self.home), TMPDIR=str(self.tmp)), **env)
        done = invoke(self.root, self.probe.parents[1] / 'smff', 'changes', '--root', root or self.shop, *args, env=env, check=False,
                      data=None if text is None else text if isinstance(text, bytes) else text.encode())
        said = (done.stderr if code else done.stdout).decode()
        self.assertEqual(done.returncode, code, done.stderr.decode() + said)
        self.assertEqual([*self.tmp.glob('smff-changes-*')], [], 'the temporary folder goes at the end')
        return said

    def listed(self, **more):
        """{name of a change: its lines} of what waits, and the notes, which begin at the margin, under ''."""
        found = {}
        for part in self.changes(**more).strip().split('\n\n')[1:]:
            head, *lines = part.splitlines()
            found.update({head: '\n'.join(lines)} if lines else {'': found.get('', '') + head + '\n'})
        return found

    def read(self, folder=None, **more):
        """What a folder has over its commit; `files` by their names."""
        folder = folder or self.shop
        head = self.commit(cwd=folder)
        found = self.ask(**dict(dict(folder=str(folder), head=head, before=head), **more))
        return dict(found, files={one['name']: one for one in found['files']})

    def merged(self, onto, commit, **more):
        """[tree, files in conflict], or why it is not known."""
        found = self.ask(onto=onto, commit=commit, **more)
        return found.get('merged') or found['not known']

    def bytes(self, folder):
        """Every file of a folder, with what it has and when it was written."""
        return {str(path.relative_to(folder)): path.is_file() and (path.read_bytes(), path.stat().st_mtime_ns)
                for path in sorted(folder.rglob('*'))}

    def alive(self):
        """[number, that of its parent, its words] of each process of this test."""
        said = subprocess.run(['ps', '-axo', 'pid=,ppid=,command='], capture_output=True, text=True, errors='replace', timeout=20).stdout
        return [line.split(None, 2) for line in said.splitlines() if str(self.root) in line]

    def left(self):
        return [*self.tmp.glob('smff-changes-*')]

    def until(self, what, seconds=10):
        end = time.monotonic() + seconds
        while not what() and time.monotonic() < end:
            time.sleep(0.05)
        return what()

    def begin(self, *args, **more):
        env = dict(PATH=self.env['PATH'], HOME=str(self.home), TMPDIR=str(self.tmp))
        child = subprocess.Popen([self.probe.parents[1] / 'smff', 'changes', '--root', self.shop, *args], env=env, start_new_session=True, **more)
        self.addCleanup(self.end, child)
        return child

    def end(self, child=None):
        """Nothing stays, also of a test that fails: each Git is in a group of its own, and one that waits for a file has no other end."""
        def none():
            left = self.alive()
            for pid, _, _ in left:
                try:
                    os.kill(int(pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
            return not left
        self.until(none)
        if child:
            child.wait(timeout=10)

    def waits(self):
        """From here on Git waits for a file that nobody writes."""
        self.addCleanup(self.end)
        os.mkfifo(self.root / 'waits')  # who opens it waits for somebody who writes
        self.git('config', 'core.excludesFile', str(self.root / 'waits'))


class SavingTest(ChangesTest):
    """The same with a worktree of the branch, `work`, whose files can be saved."""

    def setUp(self):
        super().setUp()
        self.git('config', 'user.name', 'Eva')
        self.git('config', 'user.email', 'eva@example.com')
        self.git('config', 'commit.gpgSign', 'false')
        self.work = self.tree('work', 'feat/total')

    def told(self, *args, name='total', **more):
        """The tree that --diff gives to be saved."""
        found = re.findall(r'--save=([0-9a-f]{40})$', self.changes(name, '--diff', *args, **more), re.M)
        self.assertEqual(len(found), 1)
        return found[0]

    def keep(self, tree, *args, name='total', text='Sums\n', **more):
        return self.changes(name, '--save=' + tree, *args, text=text, **more)

    def index(self, folder=None):
        return self.own(folder).joinpath('index').read_bytes()

    def own(self, folder=None):
        return self.shop / self.git('rev-parse', '--absolute-git-dir', cwd=folder or self.work).strip()

    def files(self, commit='HEAD', folder=None):
        """The files that a commit changes."""
        return self.git('diff-tree', '-r', '--no-commit-id', '--name-only', '-z', commit, cwd=folder or self.work).split('\0')[:-1]

    def status(self, folder=None):
        return self.git('status', '--porcelain', '-uall', cwd=folder or self.work).splitlines()

    def hook(self, name, text):
        place = self.write('.git/hooks/' + name, '#!/bin/sh\n' + text)
        place.chmod(0o755)

    def refuse(self, *args, tree=None, code=1, folder=None, **more):
        """Nothing changes: neither the commit, nor what is prepared, nor the files, nor what is left in the Git folder."""
        folder = folder or self.work
        tree = tree or self.told()
        def names():  # Git keeps there the message of a commit that failed
            return {one.name for one in self.own(folder).iterdir()} - {'COMMIT_EDITMSG'}

        was = self.commit(cwd=folder), self.index(folder), self.bytes(folder), names()
        said = self.keep(tree, *args, code=code, **more)
        self.assertEqual(was[0], self.commit(cwd=folder))
        self.assertEqual(was[1], self.index(folder))
        self.assertEqual(was[2], self.bytes(folder))
        self.assertEqual(was[3], names())
        return said

    def fake(self, when, then):
        """The variables of a Git that does something once, when a command of it is asked for: `git` in `then` is the real one."""
        real = self.command('/usr/bin/which', 'git').stdout.strip()
        shutil.rmtree(self.root / 'once', ignore_errors=True)
        place = self.write('bin/git', f'''#!/bin/sh
export PATH='{self.env["PATH"]}'
real='{real}'
case "$*" in {when}) if mkdir '{self.root}/once' 2>/dev/null; then
{then}
fi ;; esac
exec "$real" "$@"
''', self.root)
        place.chmod(0o755)
        return {'PATH': f'{place.parent}:{self.env["PATH"]}'}

    def recover(self, left):
        """The command that `changes` gives for a save that was cut after its commit, as it is."""
        said = self.changes()
        [command] = re.findall(r'To go on:\n  (git .*)', said, re.M)
        self.assertIn('was made, and what is prepared does not have it yet', said)
        self.assertIn('was cut', self.refuse(tree='0' * 40))
        self.command('sh', '-c', command, cwd=self.root)
        self.assertEqual(self.status(), left)
        self.assertNotIn('was cut', self.changes())

    def cut(self, hook):
        """It is killed while a hook waits; what it says is that of the next one."""
        self.write('a.txt', 'mine\n', self.work)
        self.write('.env', 'KEY=1\n', self.work)
        self.git('add', '.env', cwd=self.work)
        tree = self.told()
        self.hook(hook, f"touch '{self.root}/waiting'; sleep 60\n")
        message = self.write('message', 'Sums\n', self.root)
        with message.open() as text:
            child = self.begin('total', '--save=' + tree, stdin=text)
            self.assertTrue(self.until((self.root / 'waiting').exists))
            os.kill(child.pid, signal.SIGKILL)
        self.assertTrue(self.until(lambda: not self.alive() and not self.left()), f'neither the hook nor its Git stay: {self.alive()} {[(one, sorted(one.rglob("*"))) for one in self.left()]}')
        (self.shop / '.git/hooks' / hook).unlink()
