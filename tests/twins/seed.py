"""Write only the small private inputs shared by several kinds of project."""
import json

from .observe import Failure, run


def put(path, content, executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    if executable:
        path.chmod(0o755)


def document(path, data):
    put(path, (json.dumps(data, sort_keys=True) + '\n').encode())


def git(world, *args, data=b''):
    _, code, out, err = run(world, ['git', *args], data)
    if code:
        raise Failure(f'git {args[0]} preparing project: {err!r}')
    return out


def repository(world, project, files, child=None):
    # As in invent.Import, a fixed history with a real tree and index. No local templates or hooks.
    here = ('-C', str(project))
    git(world, *here, 'init', '-q', '--template=', '-b', 'main')
    # As `git init` writes them on a Mac, so that a project is the same on Linux and its kept answers serve there.
    for name in ('core.ignorecase', 'core.precomposeunicode'):
        git(world, *here, 'config', name, 'true')
    story = bytearray(b'commit refs/heads/main\ncommitter A <a@example.invalid> 1766318400 +0000\ndata 5\nstart\n')
    for name in files:
        body = (project / name).read_bytes()
        mode = '100755' if (project / name).stat().st_mode & 0o111 else '100644'
        story.extend(f'M {mode} inline {name}\ndata {len(body)}\n'.encode() + body + b'\n')
    if child:
        story.extend(b'M 160000 ' + child + b' child\n')
    git(world, *here, 'fast-import', '--quiet', data=bytes(story) + b'\ndone\n')
    git(world, *here, 'read-tree', 'HEAD')
