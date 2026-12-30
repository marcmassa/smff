"""A local merge queue: the main line only moves to merge commits that passed the full verification.

    integrate BRANCH [--into MAIN] [--message TEXT]   merge BRANCH on the tip of the main line in the
                                                      verification tree, verify that merge commit, and
                                                      move the main line to it
    integrate --queue BRANCH [--message TEXT]         add BRANCH to the queue
    integrate --drain                                 integrate the queued branches in order
    integrate --status                                branches with work the main line lacks, and how
                                                      far behind it each one is

The merge is built where the full verification runs (`verify.py`), so the working tree is never
touched until the result is known; the queue lives in that verification place too, so every
worktree of the repository feeds the same queue. When the main line moved while the merge was verified, the
merge is built and verified again on the new tip. A merge whose tree already passed (the branch
was verified and the main line had not moved) is not verified a second time. A branch that does not merge cleanly, or whose
merge fails, leaves the main line where it was. So does one that changes what is not saved in the worktree of the main line, and
that is said before anything is checked. The main line moves by fast-forward: in the
worktree that has it checked out (so that worktree's files follow), or as a plain ref update
when none has. It is the one that a feature is asked to be in (`proof_code.main_line`), unless --into
names another. Standard library only.
"""
import argparse
from pathlib import Path, PurePosixPath
import subprocess
import sys

import events
import git_state
import proof_code
import proof_places
import proof_runs
import verify

QUEUE = 'integrate-queue.json'
ATTEMPTS = 3


def _git(directory, *args, check=True):
    result = subprocess.run(['git'] + list(args), cwd=str(directory), env=verify.clean_env(), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, universal_newlines=True)
    if check and result.returncode:
        raise ValueError('git {}: {}'.format(' '.join(args), result.stdout.strip()))
    return result


def _rev(root, name):
    return verify.commit_of(root, name)


def checked_out(root, branch):
    """The worktree that has `branch` checked out, or None."""
    found = [entry for entry in proof_places._entries(root) if 'branch refs/heads/' + branch in entry]
    return Path(found[0][0][len('worktree '):]) if found else None


def _merge(root, tree, tip, branch_commit, message):
    """The merge commit of `branch_commit` on `tip`, built in `tree`; None when it does not merge cleanly."""
    verify.prepare(root, tip, tree)
    result = _git(tree, 'merge', '--no-ff', '--no-edit', '-m', message, branch_commit, check=False)
    if result.returncode:
        _git(tree, 'merge', '--abort', check=False)
        return None
    return _git(tree, 'rev-parse', 'HEAD').stdout.strip()


def in_the_way(holder, old, new):
    """What is not saved in `holder` and is in the way of its fast-forward from `old` to `new`, in words, or None. Git judges it,
    without touching a file; it names only the first one, so the names come from what both sides change."""
    git_state._git(holder, 'update-index', '-q', '--refresh')  # or a file with only another date would count
    judged = git_state._git(holder, '-c', 'submodule.recurse=false', 'read-tree', '--dry-run', '-m', '-u', old, new)

    def names(*args):
        return git_state._git(holder, *args).stdout.decode('utf-8', 'surrogateescape').split('\0')[:-1]
    brought = set(names('diff-tree', '-r', '-z', '--name-only', '--no-renames', old, new))
    over = brought.union(*(map(str, PurePosixPath(name).parents) for name in brought))
    unsaved = [(entry[:2], entry[3:].rstrip('/')) for entry in names('status', '--porcelain', '-z', '--no-renames', '--untracked-files=all', '--ignored')]
    # In a sparse checkout Git writes over what it does not track, whatever it is told, and it drops a new file where a folder comes.
    found = sorted({name for kind, name in unsaved if kind != ' D' and (judged.returncode or kind in ('??', '!!') or name not in brought)
                    and (name in over or any(str(one) in brought for one in PurePosixPath(name).parents))})
    return proof_code.listed(found, 10) if found else judged.returncode and ' '.join(judged.stderr.decode('utf-8', 'replace').split()) or None


def _advance(root, into, old, new):
    holder = checked_out(root, into)
    if holder is None:
        _git(root, 'update-ref', 'refs/heads/' + into, new, old)
        return 'ref updated'
    result = _git(holder, 'merge', '--ff-only', '--no-overwrite-ignore', '-q', new, check=False)  # what Git ignores is of the person too
    if result.returncode:
        raise ValueError('{} could not fast-forward in {}: {}'.format(into, holder, result.stdout.strip()))
    return 'fast-forwarded in {}'.format(holder)


def integrate(root, branch, into=None, message=None, out=sys.stdout):
    root = Path(root).resolve()
    into = into or proof_code.main_line(root)
    branch_commit = _rev(root, branch)
    if not branch_commit or not _rev(root, into):
        raise ValueError('not a branch or commit: {}'.format(branch if not branch_commit else into))
    message = message or "Merge branch '{}'".format(branch)
    with verify.holding(root) as place:
        told = {'commit': branch_commit, 'result': 'refused'}  # the commit of the merge, once there is one
        try:
            code = _attempt(root, place / 'tree', branch, branch_commit, into, message, out, told)
        except (ValueError, OSError):
            events.emit(root, 'merge finished', log=told)
            raise
        if told['result']:
            events.emit(root, 'merge finished', log=told)
        return code


def _attempt(root, tree, branch, branch_commit, into, message, out, told):
    """`integrate` with the verification tree held; leaves in `told` what became of the merge."""
    for _ in range(ATTEMPTS):
        tip = _rev(root, into)
        if _git(root, 'merge-base', '--is-ancestor', branch_commit, tip, check=False).returncode == 0:
            print('[SKIP] {} is already in {}'.format(branch, into), file=out)
            told['result'] = None  # there was nothing to merge
            return 0
        candidate = _merge(root, tree, tip, branch_commit, message)
        told['commit'] = candidate or branch_commit
        if candidate is None:
            print('[FAIL] {} does not merge cleanly into {}: rebase it on {} and queue it again'.format(
                branch, into, into), file=out)
            return 1
        holder = checked_out(root, into)
        stops = holder and in_the_way(holder, tip, candidate)
        if stops:
            print('[FAIL] nothing was checked: {} cannot move to the merge of {}, which changes what is not saved in {}: {}. '
                  'Commit it or put it away, and integrate again'.format(into, branch, holder, stops), file=out)
            return 1
        verified, why = verify.passed(root, candidate)
        # A run that did not count, or that failed later, is no proof of this merge, whatever `verify` recorded of it.
        if verified and proof_runs.runs(root).get(proof_code.code(root, candidate), {}).get('full') is True:
            print('[INFO] the merge has the tree of a verified commit ({}); not verified again'.format(why),
                  file=out)
            code, how = 0, 'verified'
        else:
            zones = tip if _git(root, 'cat-file', '-e', candidate + ':tests/zones.txt', check=False).returncode == 0 else None
            code, how = verify.run_held(root, candidate, fresh=verified, out=out, zones=zones), 'its zones verified' if zones else 'verified'
        if code:
            print('[FAIL] the merge of {} into {} failed the full verification; {} stays at {}'.format(
                branch, into, into, tip[:12]), file=out)
            return code
        if _rev(root, into) != tip:
            print('[RETRY] {} moved while the merge was verified; merging again'.format(into), file=out)
            continue
        moved = _advance(root, into, tip, candidate)
        told['result'] = 'merged'
        print('[PASS] {} moved to {} (merge of {}, {}; {})'.format(into, candidate[:12], branch, how, moved),
              file=out)
        return 0
    print('[FAIL] {} kept moving; {} was not integrated after {} attempts'.format(into, branch, ATTEMPTS), file=out)
    return 1


def _valid(items):
    return [item for item in items if isinstance(item, dict) and isinstance(item.get('branch'), str)]


def queued(root):
    return _valid(verify._read(verify.home(root) / QUEUE, []))


def queue(root, branch, message=None):
    root = Path(root).resolve()
    if not _rev(root, branch):
        raise ValueError('not a branch: {}'.format(branch))
    verify._update(root, QUEUE, lambda items: [item for item in _valid(items) if item['branch'] != branch]
                   + [{'branch': branch, 'message': message}], [])


def drain(root, into=None, out=sys.stdout):
    root = Path(root).resolve()
    into = into or proof_code.main_line(root)  # with several candidates nothing leaves the queue
    worst = 0
    while True:
        items = queued(root)
        if not items:
            return worst
        item = items[0]
        try:
            code = integrate(root, item['branch'], into, item.get('message'), out)
        except ValueError as error:
            print('[FAIL] {}: {}'.format(item['branch'], error), file=out)
            code = 1
        finally:
            verify._update(root, QUEUE, lambda items: [other for other in _valid(items)
                                                       if other['branch'] != item['branch']], [])
        worst = worst or code


def status(root, into=None, out=sys.stdout):
    root = Path(root).resolve()
    into = into or proof_code.main_line(root)
    tip = _rev(root, into)
    if not tip:
        raise ValueError('not a branch or commit: {}'.format(into))
    names = _git(root, 'for-each-ref', '--format=%(refname:lstrip=2)', 'refs/heads/').stdout.split()
    found = 0
    for name in sorted(names):
        if name == into:
            continue
        commit = _rev(root, name)
        ahead = int(_git(root, 'rev-list', '--count', '{}..{}'.format(tip, commit)).stdout.strip())
        if not ahead:
            continue
        behind = int(_git(root, 'rev-list', '--count', '{}..{}'.format(commit, tip)).stdout.strip())
        found += 1
        note = '' if not behind else '; {} behind {}: rebase before integrating'.format(behind, into)
        print('{}: {} commit(s) not in {}{}'.format(name, ahead, into, note), file=out)
    if not found:
        print('every branch is in {}'.format(into), file=out)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default='.')
    parser.add_argument('branch', nargs='?')
    parser.add_argument('--into', help='another main line than that of the project')
    parser.add_argument('--message')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--queue', action='store_true')
    action.add_argument('--drain', action='store_true')
    action.add_argument('--status', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.status:
            return status(args.root, args.into)
        if args.drain:
            return drain(args.root, args.into)
        if not args.branch:
            parser.error('a branch is required')
        if args.queue:
            queue(args.root, args.branch, args.message)
            print('[QUEUED] {}'.format(args.branch))
            return 0
        return integrate(args.root, args.branch, args.into, args.message)
    except (ValueError, OSError) as error:
        print('[FAIL] integrate: {}'.format(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
