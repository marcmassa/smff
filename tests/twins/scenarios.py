"""Declarations, state records and commit graphs for the gate comparisons."""
import hashlib
from pathlib import Path

from . import machine, protection_projects as protect
from .seed import document, git, put

STATES = protect.RECEIPTS | {'tasks-edited', 'journal', 'hook-mark', 'pending', 'spec_ready', 'in_progress',
                             'blocked', 'done', 'hook-cut', 'spec-edited', 'review-stale', 'hook-fail'}
CHECKS = {'checks', 'hang', 'leftover', 'output', 'stack', 'parts', 'tool-missing', 'bad-check', 'duplicate', 'no-checks'}
HISTORY = protect.RECEIPTS | protect.FACTORY | {'two-mains', 'branch-worktree', 'review-stale', 'old-queue', 'moving-main'}
PROJECTS = protect.PROJECTS | STATES | CHECKS | HISTORY | machine.LOCKS.keys()


def checks(kind):
    def item(name, *command, **kwargs):
        return dict(id=name, command=list(command), required=True, **kwargs)

    manifest = {}
    if kind == 'checks':
        rows = [item('first', 'test', '-f', 'a.txt', paths=['a.txt']), item('second', 'true'), item('fails', 'false')]
    elif kind in ('hang', 'leftover'):
        rows = [item(kind, './wait', kind, timeout_seconds=1)]
    elif kind == 'output':
        rows = [item('output', 'head', '-c', '50000000', '/dev/zero')]
    elif kind == 'stack':
        manifest['test_stacks'] = [dict(id='service', up=['sh', '-ec', 'echo "$HARNESS_STACK_NAME" >"$HOME/up"; echo SERVICE=ready'],
                                        down=['sh', '-ec', 'test "$(cat "$HOME/up")" = "$HARNESS_STACK_NAME"; rm "$HOME/up"'])]
        rows = [item('consumer', 'sh', '-c', 'test -s "$HOME/up" && test "$SERVICE" = ready', stack='service')]
    elif kind == 'parts':
        manifest['check_plan'] = dict(enabled=True)
        rows = [item('setup', 'true', group='prep'),
                item('split', 'printf', '%s/%s', '{part}', '{parts}', parts=2, group='suite', needs=['setup'])]
    elif kind == 'tool-missing':
        rows = [item('missing', './absent-tool')]
    elif kind == 'bad-check':
        rows = [item('bad')]
    elif kind == 'duplicate':
        rows = [item('twice', 'true'), item('twice', 'true')]
    else:
        rows = []
    return dict(manifest, quality_checks=rows)


def state(project, kind, manifest):
    status = kind if kind in {'pending', 'spec_ready', 'blocked', 'done'} else 'in_progress'
    feature = dict(id='F-1', name='one', title='One', sdd=True, status=status)
    if status == 'blocked':
        feature['blocked_from'] = 'in_progress'
    if kind == 'hook-cut':
        feature['pending_hook'] = dict(event='on_review_start', target=status, state='started',
                                       recovery='human-confirmation-required')
    if kind == 'journal':
        document(project / 'progress/work/.transition-journal.json', {'feature_id': 'F-1'})
    if kind == 'hook-mark':
        protect.hook(project, manifest)
    if kind in protect.RECEIPTS | {'review-stale'}:
        feature['proofs'] = 1
    if kind in {'hook-cut', 'hook-fail'}:
        manifest['hooks'] = [dict(event='on_review_start', script='hooks/fail.sh', on_failure='error')]
        runner = Path(__file__).resolve().parents[2] / 'hooks/run-hooks.sh'
        put(project / 'hooks/run-hooks.sh', runner.read_bytes(), True)
        put(project / 'hooks/fail.sh', b'#!/bin/sh\necho "$HOOK_EVENT" >>"$HOME/called"\nexit 7\n', True)
    if status != 'pending':
        spec = project / 'specs/F-1-one'
        req, design, tasks = b'# R1\n', b'# One\n', b'- [ ] T1 One _(R1)_\n'
        put(spec / 'requirements.md', req)
        put(spec / 'design.md', design + (b'edit\n' if kind == 'spec-edited' else b''))
        finished = status == 'done' or kind in protect.RECEIPTS | {'review-stale', 'tasks-edited'}
        put(spec / 'tasks.md', tasks.replace(b'[ ]', b'[x]') if finished else tasks)
        if kind == 'tasks-edited':
            put(spec / 'tasks.md', b'- [x] T1 Replaced after approval _(R1)_\n')
        if status != 'spec_ready':
            message = b'harness-sdd-spec-v1\0' + b''.join(len(data).to_bytes(8, 'big') + data for data in (req, design))
            feature['spec_approval'] = dict(spec_digest=hashlib.sha256(message).hexdigest(),
                                            task_digest=hashlib.sha256(b'harness-sdd-tasks-v1\0' + tasks).hexdigest(),
                                            reviewer='A', evidence_ref='one', assurance='declared-unmanaged-no-roles')
    document(project / 'feature_list.json', dict(features=[feature]))


def inputs(world, kind):
    project = world / 'project'
    manifest = dict(version=1)
    if kind in protect.CHECKS:
        manifest.update(protect.checks(project, kind))
    if kind == 'stale-state':
        document(project / 'progress/work/one.json', dict(version=2))
    if kind in CHECKS:
        manifest.update(checks(kind))
    if kind in STATES:
        state(project, kind, manifest)
    if kind in {'hang', 'leftover', 'moving-main'}:
        machine.install(world, kind)
    if kind in machine.LOCKS:
        machine.prepare(world, kind)
    document(project / '.agents/agentic.json', manifest)
    return sorted(p.relative_to(project).as_posix() for p in project.rglob('*') if p.is_file()
                  and '.harness' not in p.parts and p.name not in {'agentic.json', 'feature_list.json', 'a.txt', '.workflow.lock'})


def history(world, kind, *, first='first\n'):
    """Import real parent links and patches. Keep feat/one as reviewed, even after a rewrite on main."""
    root = world / 'project'
    base = git(world, 'rev-parse', 'HEAD').decode().strip()
    story = bytearray()

    def change(branch, number, parent, **files):
        source = number - 3 if kind == 'rebased' and number in (4, 5) else number
        story.extend(f'commit refs/heads/{branch}\nmark :{number}\nauthor A <a@example.invalid> {1766318400+source} +0000\n'
                     f'committer A <a@example.invalid> {1766318400+number} +0000\n'
                     f'data 1\n{source}\nfrom {parent}\n'.encode())
        for name, value in files.items():
            story.extend(f'M 100644 inline {name}\ndata {len(value)}\n{value}\n'.encode())
        story.extend(b'\n')

    work = {'a.txt': 'topic\n'} if kind == 'resolved' else {'one': first}
    change('feat/one', 1, base, **work)
    change('feat/one', 2, ':1', two='second\n')
    if kind in ('merged', 'squashed', 'rebased', 'resolved'):
        change('main', 3, base, **({'a.txt': 'main\n'} if kind == 'resolved' else {'other': 'main\n'}))
        if kind == 'merged':
            change('main', 4, ':3\nmerge :2', **work, two='second\n')
        if kind == 'resolved':
            change('main', 4, ':3\nmerge :2', **{'a.txt': 'resolved by hand\n'}, two='second\n')
        if kind == 'squashed':
            change('main', 4, ':3', **work, two='second\n')
        if kind == 'rebased':
            change('main', 4, ':3', **work)
            change('main', 5, ':4', two='second\n')
    elif kind == 'lost':
        # An ours merge discards the first patch. The next merge brings exactly the second.
        change('main', 3, base + '\nmerge :1')
        change('main', 4, ':3\nmerge :2', two='second\n')
    elif kind in ('fast-forward', 'old-queue', 'review-stale', 'shallow'):
        story.extend(b'reset refs/heads/main\nfrom :2\n\n')
    elif kind in ('two-mains', 'moving-main'):
        change('master' if kind == 'two-mains' else 'next-tip', 3, base, other='incoming\n')
    git(world, 'fast-import', '--quiet', data=bytes(story) + b'done\n')
    git(world, 'read-tree', 'HEAD')
    git(world, 'checkout-index', '-af')
    if kind == 'branch-worktree':
        git(world, 'worktree', 'add', '--relative-paths', '--no-checkout', '-q', '../topic', 'feat/one')
        git(world, '-C', '../topic', 'read-tree', 'HEAD')
        git(world, '-C', '../topic', 'checkout-index', '-a')
    if kind == 'old-queue':
        commits = git(world, 'rev-list', '--reverse', 'HEAD').decode().splitlines()
        document(world / 'verify/queue.json', [dict(commit=oid, root='.') for oid in commits])
    protect.records(world, kind, base)
