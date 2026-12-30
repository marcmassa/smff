"""Projects with a start and a store for the tests of verify, and the program that asks for one commit (FEAT-024 phase 20)."""
from contextlib import ExitStack
import functools
import hashlib
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess as sp
import sys
import tempfile
import unittest

import rs_probe
from program_support import ROOT
from twins import observe, projects, rules
from twins.on_agent import CATALOGUE, install as listener
from twins.seed import document, git, put

A, B = 'a' * 64, 'b' * 64
SOURCE, RUN, BOOT = '.agents/program/source', '.agents/program/run.sh', '.agents/bootstrap.sh'
RECORD, SCRIPT, VERSIONS = '.harness/installed.json', '.agents/lib/checks/options.sh', '.agents/schemas/versions.json'
START = ['check.sh', BOOT, RUN, SOURCE, SCRIPT]
TARGET = platform.machine().replace('arm64', 'aarch64') + '-' + platform.system().lower()
PYTHON = [sys.executable, '-B', str(ROOT / '.agents/lib/verify.py'), '--root', '.']
LAUNCH = b'#!/bin/sh\nset -e\ntest "$1" = program\nshift\nexec ./.agents/program/run.sh "${ROOT_DIR:-$PWD}" "$@"\n'
# It says which program would run the checks, and whether the tree looks changed to it.
CHECK = b'#!/bin/sh\necho "args $*"\n./.agents/bootstrap.sh program --version\ngit status --porcelain\ncat a.txt one 2>/dev/null\nexit 0\n'


@functools.cache
def driver(name='factory'):
    """The program that asks, built in a private copy."""
    work, env = rs_probe._workspace()
    rs = work / 'rs'
    shutil.copytree(ROOT / 'rs', rs, ignore=shutil.ignore_patterns('target'))
    (rs / 'smff/examples').mkdir()
    shutil.copyfile(ROOT / 'tests/test_rs_factory_verify.rs', rs / 'smff/examples/factory.rs')
    if sys.platform == 'darwin':
        env['SDKROOT'] = sp.check_output(['/usr/bin/xcrun', '--show-sdk-path'], text=True, stderr=sp.PIPE).strip()
    rs_probe.invoke(rs, 'cargo', 'build', '--offline', '--locked', '-j2', '-p', 'smff', '--example', name, env=env, timeout=110)
    return str(rs / 'target/debug/examples' / name)


def store(world, *sources):
    """A program for each source, that only says which one it is."""
    folder = world / 'home/.local/share/smff/programs'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for source in sources:
        program = f'#!/bin/sh\ntest "$1" = --version || exit 2\necho smff {source}\n'.encode()
        binary = hashlib.sha256(program).hexdigest()
        put(folder / f'{source}.{TARGET}', f'{source}\n{TARGET}\n{binary}\n'.encode())
        put(folder / binary, program, True)


def forget(world, source):
    folder = world / 'home/.local/share/smff/programs'
    (folder / f'{source}.{TARGET}').unlink()


def start(project, source=A, check=CHECK):
    """What an installation writes. The names that it has."""
    if check:
        put(project / 'check.sh', check, True)
    put(project / BOOT, LAUNCH, True)
    put(project / RUN, (ROOT / RUN).read_bytes(), True)
    put(project / SOURCE, source.encode() + b'\n')
    put(project / SCRIPT, b'true\n')
    put(project / VERSIONS, (ROOT / VERSIONS).read_bytes())
    listener(project)
    record(project)
    return [*START, VERSIONS, '.agents/lib/activity.py', CATALOGUE, RECORD]


def record(project):
    """The inventory of what is there now."""
    files = {name: dict(ownership='framework', sha256=hashlib.sha256((project / name).read_bytes()).hexdigest()) for name in START}
    document(project / RECORD, dict(files=files, framework_version='0.9.0', format_version=1, manifest_format=1, work_record_format=1))


def quiet(world, *args):
    # The hooks and filters of a project leave their marks: these ones only prepare it.
    return git(world, '-c', 'core.hooksPath=/dev/null', '-c', 'filter.large.clean=cat', *args).decode().strip()


def commit(world, *names, says='start'):
    if names:
        quiet(world, 'add', '-f', '--', *names)
    quiet(world, 'commit', '-q', '--allow-empty', '-m', says)
    return head(world)


def head(world, rev='HEAD'):
    return quiet(world, 'rev-parse', rev)


def ignore(world):
    """Git ignores the whole of SMFF, and follows nothing of it."""
    put(world / 'project/.git/info/exclude', b'/.agents/\n/.harness/\n/check.sh\n/specs/\n')
    quiet(world, 'rm', '-rq', '--cached', '--ignore-unmatch', '.agents', '.harness', 'check.sh')
    return commit(world, says='without SMFF')


def prepare(world, kind, command=None, *, how='commit', check=CHECK, real=projects.prepare):
    """A project of the twins, with a start in its last commit or in an installation that Git ignores."""
    real(world, kind, command)
    names = start(world / 'project', check=None if kind == 'moving-main' else check)
    store(world, A)
    if how == 'commit':
        commit(world, *names)
        if kind == 'moving-main':  # what the main line moves to comes after the start
            quiet(world, 'update-ref', 'refs/heads/next-tip', quiet(world, 'commit-tree', '-p', 'HEAD', '-m', 'next', 'HEAD^{tree}'))
    else:
        put(world / 'project/specs/one/tasks.md', b'a spec that Git ignores\n')
        ignore(world)


def text(fields, name, change):
    if isinstance(fields.get(name), str):
        fields[name] = change(fields[name])


def plain(fields):
    """Without what is of one run: the folder, the times, the numbers and what the index keeps of the disk."""
    fields = {name: re.sub(r'/\S*?/twins \w+/(?:one|two)', '<root>', value) if isinstance(value, str) else value
              for name, value in fields.items() if not name.endswith(':verify/tree.note')}  # Python has none
    text(fields, 'stdout', lambda said: re.sub(r'(exit -?\d+ in )\d+ s', r'\1<seconds> s', said))
    text(fields, 'file:verify/verified.json', lambda said: re.sub(r'("(?:started|finished)": ")\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00"', r'\1<time>"', said))
    text(fields, 'file:project/.git/smff/activity.jsonl', lambda said: re.sub(
        r'"(at|since|run)": "[^"]+"|"(pid|seconds)": \d+(?:\.\d)?(?=[,}])', lambda found: f'"{found[1] or found[2]}": <one>', said))
    for index in ('file:project/.git/index', 'file:project/.git/worktrees/tree/index'):
        text(fields, index, lambda said: rules.index_stat(said.encode('utf-8', 'surrogateescape')).hex())
    return fields


def translate(fields, kind):
    """The answer that the Rust has to give where Python gave this one: it also says who judged."""
    judged = dict(commit=f'judged by the commit, with its own program {A}', installation='judged by the installation of this computer, '
                  f'not by the commit, with the program {A}')[kind]
    if str(fields['stdout']).startswith('[INFO] full verification'):
        first, rest = fields['stdout'].split('\n', 1)
        fields['stdout'] = f'{first}\n[INFO] {judged}\n{rest}'

    def more(said):
        found = json.loads(said)
        for one in found.values():
            if 'started' in one:
                one.update(judge=kind, program=A)
        return json.dumps(found, indent=1, sort_keys=True) + '\n'
    text(fields, 'file:verify/verified.json', more)
    if kind == 'installation' and 'file:verify/tree/check.sh' in fields:
        # Python does not copy the inventory, which the launcher looks at.
        for channel in ('file:', 'mode:'):
            fields[f'{channel}verify/tree/{RECORD}'] = fields[f'{channel}project/{RECORD}']
    return fields


def ask(world, argv, *, timeout=20, **env):
    """What a command answered: its code and what it said."""
    done = sp.run(argv, cwd=world / 'project', env=dict(observe.environment(world), **env), capture_output=True, text=True, timeout=timeout)
    return done.returncode, done.stdout, done.stderr


def results(world):
    file = Path(world) / 'verify/verified.json'
    return json.loads(file.read_text()) if file.exists() else {}


class One(unittest.TestCase):
    kind = 'merged'

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.world = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix='one '))).resolve() / 'case'
        prepare(self.world, self.kind)
        self.root, self.tree = self.world / 'project', self.world / 'verify/tree'
        self.head = head(self.world)

    def verify(self, *args, code=0, **env):
        found = ask(self.world, [driver(), 'run', *args], **env)
        self.assertEqual(found[0], code, found)
        return found[1] + found[2]

    def passed(self, *args, code=0, **env):
        found = ask(self.world, [driver(), 'passed', *args], **env)
        self.assertEqual(found[0], code, found)
        return found[1] + found[2]

    def refused(self, *words, **env):
        """Exit 2 with these words. Nothing is recorded, and the tree is neither made nor changed."""
        before = results(self.world), (self.tree / '.git').exists() and head(self.world, 'HEAD')
        said = self.verify(code=2, **env)
        for word in words:
            self.assertIn(word, said)
        self.assertEqual((results(self.world), (self.tree / '.git').exists() and head(self.world, 'HEAD')), before)
        self.assertEqual(self.passed(code=2, **env).count('[FAIL]'), 1)
        return said

    def log(self, rev='HEAD'):
        return (self.world / f'verify/logs/{head(self.world, rev)}.log').read_text()

    def record(self, rev='HEAD'):
        return results(self.world)[head(self.world, rev)]
