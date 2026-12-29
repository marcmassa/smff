"""What Git says of the work of a feature, for the proofs that its start and its end ask for; standard library only.

A proof is of the code, not of the name of a commit. The code is every file of the project but its records:
`feature_list.json`, `progress/`, `.harness/` and the three files of each spec. So a record that is written after a
review or after a run of the checks changes nothing, and a line of code does. The project can be a folder of a larger
repository: the other folders are not its code. Nothing is guessed: ValueError says what to write or to run.
"""
import hashlib
from itertools import takewhile
import os
from pathlib import Path
import re

from git_state import _git, common_folder, is_ancestor
import optional

GATES, MAIN_LINES = ('approval', 'checks', 'merged', 'review'), ('main', 'master', 'trunk', 'develop')
SETTING = '"proofs" in ' + optional.MANIFEST
SPEC = re.compile(r'(?:\.kiro/)?specs/(?!templates/)[^/]+/(?:requirements|design|tasks)\.md\Z')
ABSENT = 'this clone does not have the reviewed commit: run git fetch origin {}, or review the main line, if it has that work'
LOOKED = 200  # the commits of the main line that can have received a work


def settings(root):
    """`proofs` of the manifest: each gate, which is on unless it is false, and `main_line`, None when it is not said."""
    manifest = optional._manifest(root)
    said, full = manifest.get('proofs', {}), manifest.get('verification')
    if not isinstance(said, dict):
        raise ValueError(SETTING + ' must be an object')
    for name, value in said.items():
        if name not in GATES + ('main_line',):
            raise ValueError('{} has no {!r}: it takes {} and main_line'.format(SETTING, name, ', '.join(GATES)))
        if not (isinstance(value, bool) if name in GATES else isinstance(value, str) and value.strip()):
            raise ValueError('{}: {} must be {}'.format(SETTING, name, 'true or false' if name in GATES else 'the name of a branch'))
    if said.get('checks') is False and isinstance(full, dict) and full.get('require_full_before_done'):
        raise ValueError(SETTING + ' turns "checks" off, and verification.require_full_before_done asks for them: take one out')
    return {**dict.fromkeys(GATES, True), 'main_line': None, **said}


def _said(root, *args):
    """What a command of Git prints; ValueError with its own words when it fails."""
    done = _git(root, *args)
    if done.returncode:
        words = done.stderr.decode('utf-8', 'replace').strip().splitlines() or ['exit {}'.format(done.returncode)]
        raise ValueError('git {}: {}'.format(args[0], words[0]))
    return done.stdout.decode('utf-8', 'surrogateescape').rstrip('\n')


def shared(root):
    """The Git folder that the worktrees of the project share; None without Git. One that Git does not read is an error."""
    found = common_folder(root)
    if found is None and any((folder / '.git').exists() for folder in (Path(root), *Path(root).resolve().parents)):
        _said(root, 'rev-parse', '--git-dir')
    return found


def _is_code(name):
    return not (name == 'feature_list.json' or name.startswith(('progress/', '.harness/')) or SPEC.match(name))


def code(root, commit=None):
    """A digest of the code of a commit, or of the files that are there, for a project without Git."""
    if commit:
        entries = [entry for entry in _said(root, 'ls-tree', '-r', '-z', commit).split('\0') if _is_code(entry.partition('\t')[2])]
    else:
        from quality import file_digest, source_files  # what a check depends on, without Git
        names = [path.relative_to(root).as_posix() for path in source_files(Path(root))]
        entries = [name + '\0' + file_digest(Path(root) / name) for name in names if _is_code(name)]
    return hashlib.sha256('\0'.join(entries).encode('utf-8', 'surrogateescape')).hexdigest()


def changed(root, before, after):
    """The files of code that differ between two commits, or trees."""
    names = _said(root, 'diff-tree', '-r', '-z', '--name-only', '--no-renames', '--ignore-submodules=none', '--relative', before, after)
    return [name for name in names.split('\0') if name and _is_code(name)]


def alike(root, first, second):
    return not changed(root, first, second)


def _inside(root):
    """The folder of the project in its repository, with `/` at its end; empty when it is the whole repository."""
    return _said(root, 'rev-parse', '--show-prefix')


def waiting(root):
    """The files of code of a folder that are not committed as they are, the new ones too; of a submodule, not what a build leaves in it."""
    inside = len(_inside(root))
    names = _said(root, '--no-optional-locks', 'status', '--porcelain=v1', '-z', '--untracked-files=all', '--no-renames',
                  '--ignore-submodules=untracked', '--', '.').split('\0')
    return [name[3 + inside:] for name in names if name and _is_code(name[3 + inside:])]


def hidden(root):
    """The files of code that Git was told not to look at: `git status` says nothing of them, whatever they have."""
    said = _said(root, 'ls-files', '-v', '-z', '--', '.').split('\0')
    return [name[2:] for name in said if name and (name[0] == 'S' or name[0].islower()) and _is_code(name[2:])]


def listed(names, most=3):
    """Some names in one line: a file can have any character in its name."""
    shown = [''.join(letter if letter.isprintable() else '?' for letter in name) for name in names[:most]]
    return ', '.join(shown) + (' and {} more'.format(len(names) - most) if len(names) > most else '')


def _plain(name):
    return name[len('origin/'):] if name.startswith('origin/') else name


def _tips(root, branch=None):
    """{name: last commit} of the branches, here and in `origin` as last fetched, the newest first; of one, the one here first."""
    said = _said(root, 'for-each-ref', '--sort=-committerdate', '--format=%(objectname) %(refname)', 'refs/heads', 'refs/remotes/origin')
    found = {ref.partition('/')[2].partition('/')[2]: commit for commit, _, ref in (line.partition(' ') for line in said.splitlines())}
    found.pop('origin/HEAD', None)
    return found if branch is None else {name: found[name] for name in (branch, 'origin/' + branch) if name in found}


def main_line(root):
    """The branch that receives finished work: the one of the settings, or else the only one that can be."""
    said = _plain(settings(root)['main_line'] or os.environ.get('HARNESS_MAIN_BRANCH') or '')
    there = [name for name in ((said,) if said else MAIN_LINES) if _tips(root, name)]
    if len(there) == 1:
        return there[0]
    if not _tips(root):
        raise ValueError('this repository has no commit yet: make the first one')
    raise ValueError('{}: write "main_line", the branch that receives finished work, in {}'.format(
        'there is no branch ' + said if said else 'more than one branch can be the main line: ' + ', '.join(there) if there
        else 'no branch is called ' + ', '.join(MAIN_LINES), SETTING))


def _bases(root, commit, *tips):
    """Where a work and the main line parted, the best one first: when each has had the other there are several, all as good for Git, and the
    work began in the one that the line itself had."""
    found = _git(root, 'merge-base', '--all', commit, *tips).stdout.decode().split()
    line = _said(root, 'rev-list', '--first-parent', *tips).splitlines() if len(found) > 1 else []
    return sorted(found, key=lambda base: line.index(base) if base in line else len(line))


def _base(root, commit, *tips):
    return next(iter(_bases(root, commit, *tips)), None)


def merging(root, onto, commit):
    """(the files, as a tree, of `onto` with `commit` merged into it, the files of code that are in conflict there). Git works it out
    without touching a file. The tree is None when they have nothing in common, or one is not here."""
    done = _git(root, 'merge-tree', '--write-tree', '-z', '--name-only', '--messages', onto, commit)
    if done.returncode == 129:
        raise ValueError('this needs Git 2.38 or later: update it, or write "merged": false in ' + SETTING)
    tree, *said = done.stdout.decode('utf-8', 'surrogateescape').split('\0')
    names = []
    if done.returncode == 1:
        names, inside = said[:said.index('')], _inside(root)
        said = said[len(names) + 1:]
        while said[0].isdigit():  # a message: how many files, each one, its kind and its text
            many = int(said[0]) + 1
            names += said[1:many] if said[many].startswith('CONFLICT') else []
            said = said[many + 2:]
        names = [name[len(inside):] for name in names if inside.startswith(name + '/') or name.startswith(inside) and _is_code(name[len(inside):])
                 ] if names else ['a conflict that Git does not name']
    return tree if done.returncode in (0, 1) else None, names


def joined(root, result, onto, commit):
    """Whether `result` has exactly the code of `onto` with `commit` merged into it, without a conflict in the code."""
    tree, conflicts = merging(root, onto, commit)
    return bool(tree) and not conflicts and alike(root, result, tree)


def _came(root, commit, tip):
    """The commit of a main line that brought `commit` with a merge, and the one just before it; (commit, None) when it is itself in the line."""
    line = [one.split() for one in _said(root, 'rev-list', '--first-parent', '--parents', '--reverse', tip, '^' + commit).splitlines()]
    if not line or line[0][1:2] == [commit]:
        return commit, None
    low, high = 0, len(line) - 1
    while low < high:
        middle = (low + high) // 2
        low, high = (low, middle) if is_ancestor(root, commit, line[middle][0]) else (middle + 1, high)
    return line[low][0], line[low][1]


def _merged(root, commit, tip):
    """`received`, for a commit that is in the history of the main line."""
    brought, before = _came(root, commit, tip)
    if before and alike(root, before, brought):
        return _copied(root, commit, before)  # the merge brought nothing: the code came before, with other commits
    if before:
        return brought if joined(root, brought, before, commit) else None
    # A fast-forward put it there. One to a merge of the main line into the branch looks the same, and that merge can have lost work.
    for one in _said(root, 'rev-list', '--first-parent', '--merges', '--parents', tip, '^' + commit).splitlines():
        merge, first, *others = one.split()
        lines = [other for other in others if not is_ancestor(root, commit, other)]
        if lines and (len(others) > 1 or not joined(root, merge, first, lines[0])):
            return None
    return commit


def _copied(root, commit, tip):
    """`received`, for a commit that is not in the history of the main line: a squash, or the commits of a rebase, which count as one."""
    base = _base(root, commit, tip)
    names, row, broken = set(changed(root, base, commit)) if base else set(), [], False
    if not names:
        return tip if base else None  # it has no code of its own
    form = '%at %ae %an %s'  # what a rebase keeps of a commit
    own = set(_said(root, 'log', '--no-merges', '--no-show-signature', '--format=' + form, base + '..' + commit).splitlines())
    line = _said(root, 'log', '--first-parent', '--diff-merges=first-parent', '-n', str(LOOKED), '-M', '-z', '--name-status', '--relative', '--no-color',
                 '--no-ext-diff', '--no-show-signature', '--ignore-submodules=none', '--format=%x01%H %P%n' + form, base + '..' + tip)
    for one in reversed(('\0' + line).split('\0\1')[1:]):
        head, *said = filter(None, one.replace('\0\n', '\0', 1).split('\0'))
        (this, before, *_), key, files = (head.split('\n')[0] + ' -').split(), head.split('\n')[1], set()
        while said:  # a letter and a file; of a rename or a copy, both names
            many = 3 if said[0][0] in 'RC' else 2
            files.update(filter(_is_code, said[1:many]))
            names.update(said[2:many] if said[0][0] == 'R' and said[1] in names else ())
            said = said[many:]
        if not files:
            continue
        broken, row = broken or bool(row) and key not in own, [*row, before] if key in own else []
        # With a part of the rebase before other work, a conflict that was solved in that part would not be seen.
        if (row or files <= names) and (not broken or len(row) == len(own)) and joined(root, this, row[0] if row else before, commit):
            return this
    return None


def exists(root, commit):
    return bool(commit) and _git(root, 'cat-file', '-e', commit + '^{commit}').returncode == 0


def _settled(root, found, tip):
    """The first commit of a main line that this line surely had, from `found`, which has a work. After a fast-forward to a branch, the commits
    of that branch look like its own. From the newest merge with something that `found` lacks on, nothing is lacking; before it, the log of the
    main line says which ones it had, on this machine."""
    line = [one.split() for one in _said(root, 'rev-list', '--first-parent', '--parents', found + '..' + tip).splitlines()]
    last = next((at for at, one in enumerate(line) if any(not is_ancestor(root, found, other) for other in one[2:])), None)
    if last is None:
        return found
    logs = [_git(root, 'log', '-g', '--format=%H', ref + main_line(root)) for ref in ('refs/heads/', 'refs/remotes/origin/')]
    here = {found, *(one[0] for one in line)}  # what this line had before a commit that is not here, it lost
    had = {one for log in logs for one in takewhile(here.__contains__, log.stdout.decode().split())}
    return next((one for one in [found, *(one[0] for one in reversed(line[last:]))] if one in had), line[last][0])


def received(root, commit):
    """{commit, into, commits_after_it}: the first commit that the main line had with a work, when this work is there with exactly the code of
    the line before it and `commit` merged, without a conflict in the code. None when it is not, or in doubt, for a mistake loses work."""
    if not exists(root, commit):
        raise ValueError(ABSENT.format(commit))
    joined(root, commit, commit, commit)  # a Git that cannot say it is said first
    if _said(root, 'rev-parse', '--is-shallow-repository') != 'false':
        raise ValueError('this clone has only a part of the history: run git fetch --unshallow')
    for name, tip in _tips(root, main_line(root)).items():
        found = (_merged if is_ancestor(root, commit, tip) else _copied)(root, commit, tip)
        if found:
            found = _settled(root, found, tip)
            return {'commit': found, 'into': name, 'commits_after_it': int(_said(root, 'rev-list', '--count', '--first-parent', found + '..' + tip))}
    return None


def line_from(root, got):
    """The commits of the main line from the one that received a work: that one, and then the last ones that came after it, the newest first."""
    return [got['commit'], *_said(root, 'rev-list', '--first-parent', '-n', str(LOOKED), got['commit'] + '..' + _tips(root)[got['into']]).split()]


def _left(root, commit):
    """The last commits of the main line that the work was made on; none when the work is itself in that line, where Git does not say it."""
    tips = _tips(root, main_line(root)).values()
    sides = [side for side in (_came(root, commit, tip)[1] if is_ancestor(root, commit, tip) else tip for tip in tips) if side]
    return _bases(root, commit, *sides) if sides else []


def left_at(root, commit):
    return next(iter(_left(root, commit)), None)


def updated(root, seen, commit):
    """Whether `commit` has the code of `seen` and nothing else but the main line, brought into it or put under it without a conflict;
    without the gate `merged` nothing is worked out, and the main line is other code too."""
    if alike(root, seen, commit) or not settings(root)['merged']:
        return alike(root, seen, commit)
    bases = _left(root, commit)
    if not bases and not is_ancestor(root, seen, commit):  # rebased, and in the main line
        found = _copied(root, seen, commit)
        return bool(found) and alike(root, found, commit)
    if not bases:
        bases = _said(root, 'rev-list', '--first-parent', '--merges', '--parents', '-n', '1', commit, '^' + seen).split()[2:3]
    return any(joined(root, commit, base, seen) for base in bases)
