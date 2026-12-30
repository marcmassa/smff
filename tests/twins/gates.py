"""Small gate inputs. Only the private repository and the store in this world's HOME are touched."""
import hashlib
from pathlib import Path
import platform

from . import scenarios
from .seed import document, git, put, repository

GIT = {'lfs', 'lfs-missing', 'crlf', 'skip-worktree', 'shallow', 'dirty-submodule'}
INSTALL = {'tracked', 'ignored', 'part-ignored', 'update-cut', 'store-missing', 'store-other'}
PROJECTS = GIT | INSTALL | scenarios.PROJECTS
SOURCE = 'a' * 64
POINTER = b'version https://git-lfs.github.com/spec/v1\noid sha256:' + hashlib.sha256(b'a\n').hexdigest().encode() + b'\nsize 2\n'


def install(world, kind):
    project = world / 'project'
    put(project / '.agents/bootstrap.sh',
        b'#!/bin/sh\nset -e\ntest "$1" = program\nshift\nexec ./.agents/program/run.sh "$PWD" "$@"\n', True)
    put(project / 'check.sh', b'#!/bin/sh\nexec ./.agents/bootstrap.sh program --version\n', True)
    put(project / '.agents/program/run.sh', (Path(__file__).resolve().parents[2] / '.agents/program/run.sh').read_bytes(), True)
    put(project / '.agents/program/source', (SOURCE + '\n').encode())
    owned = ['check.sh', '.agents/bootstrap.sh', '.agents/program/run.sh', '.agents/program/source']
    files = {name: dict(ownership='framework', sha256=hashlib.sha256((project / name).read_bytes()).hexdigest())
             for name in owned}
    document(project / '.harness/installed.json', dict(files=files, framework_version='0.9.0', format_version=1,
                                                       manifest_format=1, work_record_format=1))
    # A real receipt and launcher. The tiny program implements only --version.
    store = world / 'home/.local/share/smff/programs'
    store.mkdir(mode=0o700, parents=True)
    target = platform.machine().replace('arm64', 'aarch64') + '-' + platform.system().lower()
    answer = 'b' * 64 if kind == 'store-other' else SOURCE
    program = f'#!/bin/sh\ntest "$1" = --version || exit 2\necho smff {answer}\n'.encode()
    binary = hashlib.sha256(program).hexdigest()
    put(store / f'{SOURCE}.{target}', f'{SOURCE}\n{target}\n{binary}\n'.encode())
    if kind != 'store-missing':
        put(store / binary, program, True)
    if kind == 'update-cut':
        backup = project / '.harness/backups/one'
        old = (project / 'check.sh').read_bytes()
        new = old + b'# updated\n'
        put(backup / '.gitignore', b'*\n')
        put(backup / 'installed.json', (project / '.harness/installed.json').read_bytes())
        put(backup / 'before/check.sh', old, True)
        put(backup / 'before/.agents/program/source', (project / '.agents/program/source').read_bytes())
        put(project / 'check.sh', new, True)
        actions = [dict(path=name, action='replace', before=files[name]['sha256'], after=hashlib.sha256(body).hexdigest())
                   for name, body in [('check.sh', new), ('.agents/program/source', b'b' * 64 + b'\n')]]
        document(backup / 'journal.json', dict(id='one', state='started', order=1, actions=actions))
    if kind in {'ignored', 'part-ignored'}:
        put(project / '.gitignore', b'/.agents/\n/.harness/\n' + (b'/check.sh\n' if kind == 'ignored' else b''))
        return ['.gitignore'] + ([] if kind == 'ignored' else ['check.sh'])
    return ['.agents/agentic.json', *owned, '.harness/installed.json']


def check_script(project):
    put(project / 'check.sh', b'#!/bin/sh\nexit 0\n', True)
    return 'check.sh'


def build(world, kind, files):
    project = world / 'project'
    text = project / 'a.txt'
    if kind in INSTALL:
        files.remove('.agents/agentic.json')
        files.extend(install(world, kind))
    if kind in {'lfs', 'lfs-missing', 'crlf'}:
        files.append('.gitattributes')
        rules = b'a.txt text eol=crlf\n' if kind == 'crlf' else b'a.txt filter=large\none filter=large\n'
        put(project / '.gitattributes', rules)
        if kind != 'crlf':
            put(text, POINTER)
    if kind in scenarios.PROJECTS:
        files.extend(scenarios.inputs(world, kind))
    if kind in {'lfs', 'lfs-missing', 'crlf', 'shallow', 'skip-worktree', 'old-queue', 'branch-worktree',
                'tree-held'} | scenarios.protect.RECEIPTS | scenarios.protect.FACTORY:
        files.append(check_script(project))
    repository(world, project, files)
    if kind == 'kept-run':
        scenarios.protect.records(world, kind)
    if kind in {'lfs', 'lfs-missing'}:
        # Also found when a verification worktree has a .git file rather than a directory.
        for direction in ('clean', 'smudge'):
            git(world, 'config', f'filter.large.{direction}', f'"$HOME/lfs" {direction}')
        git(world, 'config', 'filter.large.required', 'true')
        # A two-way filter for just this object. Other bytes must still show as changed.
        put(world / 'home/lfs', b"""#!/bin/sh
set -eu
body=$(cat; printf .)
case "$1:$body" in
'clean:a
.') printf '%s' '""" + POINTER + b"""' ;;
'smudge:""" + POINTER + b""".') printf 'a\\n' ;;
*) printf '%s' "${body%.}" ;;
esac
""", True)
        if kind == 'lfs':
            # The topic introduces a second path to the same filtered object.
            scenarios.history(world, kind, first=POINTER.decode('ascii'))
        else:
            git(world, 'checkout-index', '-f', 'a.txt')
            (world / 'home/lfs').unlink()
    elif kind == 'crlf':
        git(world, 'checkout-index', '-f', 'a.txt')
    elif kind == 'skip-worktree':
        git(world, 'update-index', '--skip-worktree', 'a.txt')
        put(text, b'hidden edit\n')
    elif kind == 'shallow':
        scenarios.history(world, 'shallow')
        project.rename(world / 'upstream')
        project.mkdir()
        git(world, 'init', '-q', '--template=', '-b', 'main')
        git(world, 'remote', 'add', 'origin', '../upstream')
        git(world, 'fetch', '-q', '--no-write-fetch-head', '--no-auto-maintenance', '--depth=1', 'origin')
        git(world, 'update-ref', 'refs/heads/main', 'origin/main')
        git(world, 'read-tree', 'HEAD')
        git(world, 'checkout-index', '-a')
    elif kind in scenarios.HISTORY:
        scenarios.history(world, kind)
