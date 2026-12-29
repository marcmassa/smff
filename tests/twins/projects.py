"""Small deterministic adaptations of invent.py and hostile.py in panel-rs/parity on feat/panel-rust-3."""
import errno
import json
import os
import shutil
import sys

from .observe import Failure, run

PROJECTS = {'normal', 'no-git', 'empty', 'odd-list', 'not-json', 'git-broken', 'git-names',
            'fifo', 'link', 'log-link', 'runs', 'linked-root', 'linked-folder', 'submodule',
            'worktree', 'names', 'unreadable'}


def git(world, *args, data=b''):
    _, code, out, err = run(world, ['git', *args], data)
    if code:
        raise Failure(f'git {args[0]} preparing project: {err!r}')
    return out


def repository(world, project, files, child=None):
    # As in invent.Import, a fixed history with a real tree and index. No local templates or hooks.
    here = ('-C', str(project))
    git(world, *here, 'init', '-q', '--template=', '-b', 'main')
    story = bytearray(b'commit refs/heads/main\ncommitter A <a@example.invalid> 1766318400 +0000\ndata 5\nstart\n')
    for name in files:
        body = (project / name).read_bytes()
        story.extend(f'M 100644 inline {name}\ndata {len(body)}\n'.encode() + body + b'\n')
    if child:
        story.extend(b'M 160000 ' + child + b' child\n')
    git(world, *here, 'fast-import', '--quiet', data=bytes(story) + b'\ndone\n')
    git(world, *here, 'read-tree', 'HEAD')


def names(project):
    for name in ('nfc-é'.encode(), 'nfd-e\u0301'.encode(), b'raw-\xff'):
        try:
            with open(os.path.join(os.fsencode(project), name), 'xb') as entry:
                entry.write(name)
        except OSError as error:
            if error.errno not in (errno.EILSEQ, errno.EINVAL, errno.EEXIST, errno.EPERM, errno.EACCES):
                raise
            print(f'twins: filesystem refused name {name!r}: {error.strerror}', file=sys.stderr)
        else:
            if name not in os.listdir(os.fsencode(project)):
                print(f'twins: disk did not preserve name {name!r}', file=sys.stderr)


def worktree(world, project):
    main = world / 'main'
    project.rename(main)
    project.mkdir()
    # Both pointers must survive copying. The linked checkout is the command's working tree.
    git(world, '-C', '../main', 'worktree', 'add', '--relative-paths', '--no-checkout', '-qb', 'topic', '../project')
    shutil.copytree(main, project, dirs_exist_ok=True, ignore=shutil.ignore_patterns('.git'))
    git(world, 'read-tree', 'HEAD')


def prepare(world, kind, command=None):
    """Build once. Links stay relative so neither copy points into the seed or the other copy."""
    previous = os.umask(0o022)
    try:
        build(world, kind, command)
    finally:
        os.umask(previous)


def build(world, kind, command):
    if kind not in PROJECTS:
        raise Failure(f'unknown project {kind!r}')
    project = world / 'project'
    project.mkdir(parents=True)
    (world / 'home').mkdir()
    (world / 'tmp').mkdir()
    files = []
    if command == 'on-agent':
        from .on_agent import install
        files = install(project)
    if kind == 'empty':
        return
    (project / '.agents').mkdir(exist_ok=True)
    manifest = project / '.agents/agentic.json'
    manifest.write_bytes(b'{"version":1,"target_clis":["claude-code","codex"]}\n')
    features = project / 'feature_list.json'
    rows = [dict(id='F-1', name='one', title='One', status='in_progress')]
    if kind == 'odd-list':
        odd = ['ñandú', '\u202eabc', '\n-rf', '../../etc', '\x00', 'a\u0301', None, True, 10**400, [], {}]
        rows.extend(dict(id=value, title=odd[-index-1], status='blocked') for index, value in enumerate(odd))
        rows.extend([1, None, 'x', []])
    features.write_bytes(json.dumps(dict(features=rows)).encode() + b'\n')
    (project / 'a.txt').write_bytes(b'a\n')
    if kind == 'not-json':
        manifest.write_bytes(b'{"version": 1,')
        features.write_bytes(b'\xff\xfe{')
    if kind == 'link':
        outside = world / 'outside'
        outside.mkdir()
        (outside / 'list.json').write_bytes(b'{"features":[{"id":"F-9","name":"secret"}]}')
        features.unlink()
        features.symlink_to('../outside/list.json')
        # Linux always gives a link 0777. On macOS its creation uses the umask.
        if os.chmod in os.supports_follow_symlinks:
            os.chmod(features, 0o777, follow_symlinks=False)
    if kind in {'no-git', 'link'}:
        return
    files.extend(['.agents/agentic.json', 'feature_list.json', 'a.txt'])
    child = None
    if kind == 'runs':
        (project / '.gitattributes').write_bytes(b'*.txt filter=test\n')
        files.append('.gitattributes')
        (project / 'a.txt').write_bytes(b'A\n')
    elif kind == 'submodule':
        folder = project / 'child'
        folder.mkdir()
        (folder / 'a.txt').write_bytes(b'leaf\n')
        repository(world, folder, ['a.txt'])
        child = git(world, '-C', 'child', 'rev-parse', 'HEAD').strip()
        (project / '.gitmodules').write_bytes(b'[submodule "child"]\n\tpath = child\n\turl = ./child\n')
        files.append('.gitmodules')
    repository(world, project, files, child)
    store = project / '.git'
    if kind == 'linked-root':
        project.rename(world / 'real project')
        project.symlink_to('real project')
    elif kind == 'linked-folder':
        skill = project / 'shared-skills/one'
        skill.mkdir(parents=True)
        (skill / 'SKILL.md').write_bytes(b'# Shared skill\n')
        (project / '.agents/skills').symlink_to('../shared-skills')
    elif kind == 'names':
        names(project)
    elif kind == 'unreadable':
        locked = project / 'locked'
        locked.mkdir()
        (locked / 'hidden').write_bytes(b'known\n')
        locked.chmod(0)
    elif kind == 'worktree':
        worktree(world, project)
    elif kind == 'git-broken':
        (store / 'HEAD').write_bytes(b'nonsense\n')
    elif kind == 'git-names':
        head = git(world, 'rev-parse', 'HEAD')
        for ref in ('heads/feat/one', 'heads/ünï/F-1', 'heads/heads/main', 'tags/main'):
            path = store / 'refs' / ref
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(head)
    elif kind == 'fifo':
        features.unlink()
        os.mkfifo(features)
    elif kind == 'log-link':
        (world / 'outside').mkdir()
        (store / 'smff').symlink_to('../../outside')
    elif kind == 'runs':
        # Relative paths within this copy. A filter invoked by a command must leave its trace.
        program = store / 'program'
        program.write_bytes(b'#!/bin/sh\nprintf ran >>../ran\ntr a-z A-Z\n')
        program.chmod(0o755)
        (store / 'hooks').mkdir(exist_ok=True)
        for hook in ('post-index-change', 'reference-transaction', 'pre-commit'):
            (store / 'hooks' / hook).symlink_to('../program')
        with (store / 'config').open('ab') as settings:
            settings.write(b'[filter "test"]\n\tclean = .git/program\n\tsmudge = tr A-Z a-z\n'
                           b'[diff]\n\texternal = .git/program\n')
        (project / 'a.txt').write_bytes(b'a\n')
