"""Which code passed a whole run of check.sh, which tells this file how it begins and how it ends; standard library only.

The worktrees of a repository share what passed, on this machine only; without Git it is in `.harness/`.

    proof_runs.py begin ROOT                    `began <commit>`, or why this run will not count
    proof_runs.py end ROOT BEGAN CODE [--full]  keep how the run that began so ended; prints why it does not count, if it passed
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from git_state import MOMENT, _git
from proof_code import code, hidden, listed, shared, waiting
import safe_fs

KEPT, WAIT = 50, 10  # how many are kept, and the seconds that a run waits for the one that writes


def _place(root):
    common = shared(root)
    return (common, 'smff/checks.json') if common else (Path(root), '.harness/checks.json')


def runs(root):
    """{digest of a code that passed: {commit, at, full}}, the newest last; none when the file is broken."""
    try:
        return {digest: run for digest, run in json.loads(safe_fs.read_text(*_place(root)) or '{}').items() if isinstance(run, dict)}
    except (ValueError, AttributeError):
        return {}


def _keep(root, digest, run):
    """Leave `run` as the last one of that code; None: it does not pass."""
    folder, name = _place(root)
    (folder / name).parent.mkdir(mode=0o700, exist_ok=True)  # the activity log can be there: it is of the person only
    with safe_fs.workflow_lock(folder, WAIT, name + '.lock'):
        found = runs(root)
        before = found.pop(digest, {})
        if run:
            found[digest] = dict(run, full=run['full'] or before.get('full') is True)
        safe_fs.write_text(folder, name, json.dumps(dict(list(found.items())[-KEPT:]), indent=1) + '\n')


def begin(root):
    """`began <commit>` (without Git, the digest of the code), or why a run that begins now does not count."""
    if not shared(root):
        return 'began ' + code(root)
    head = _git(root, 'rev-parse', '-q', '--verify', 'HEAD^{commit}').stdout.decode().strip()
    left, unseen = (waiting(root), hidden(root)) if head else ([], [])
    if unseen:
        return ('Git does not look at {}: show it with git update-index --no-skip-worktree --no-assume-unchanged <file>, or with '
                'git sparse-checkout disable'.format(listed(unseen)))
    return 'not committed when it began: ' + listed(left) if left else 'began ' + head if head else 'the repository has no commit yet'


def end(root, began, passed, full=False):
    """Keep how a whole run ended; why it does not count, when it passed and does not. A run that fails takes away the
    pass of the code with which it began, whatever happened meanwhile."""
    word, _, commit = began.partition(' ')
    if word != 'began':
        return began if passed else None
    git = shared(root)
    left = waiting(root) if git and passed else []
    if left:
        return 'not committed when it ended: ' + listed(left)
    if passed and begin(root) != began:
        return 'there was another commit when it ended' if git else 'a file changed while it ran'
    return _keep(root, code(root, commit) if git else commit, passed and {
        'commit': commit if git else None, 'at': datetime.now(timezone.utc).strftime(MOMENT), 'full': full})


if __name__ == '__main__':
    try:
        said = begin(sys.argv[2]) if sys.argv[1] == 'begin' else end(sys.argv[2], sys.argv[3], sys.argv[4] == '0', '--full' in sys.argv)
    except (ValueError, OSError) as error:
        said = str(error)
    print(*(said or '').splitlines())
