"""Where there is work, and which one is of a feature, for the proofs of its start and its end; standard library only."""
import os
from pathlib import Path
from shlex import quote

from git_state import _git, common_folder, in_verification_tree, is_ancestor
import proof_code
from proof_code import _base, _bases, _came, _inside, _plain, _said, _tips, changed, listed, main_line, waiting

SHOWN = 10  # the places that are named


def said_as(name, tip):
    """A branch as a command takes it, or its commit when the name has something that cannot be shown."""
    return quote(name) if name.isprintable() else tip


def _same(one, other):
    """Whether it is the same folder, also when it is written with other capitals where that is no difference."""
    return bool(one) and os.path.exists(one) and os.path.samefile(one, other)


def _entries(root):
    """The lines that Git gives of each worktree. Before 2.36 it cannot say where one ends when its folder has a line break."""
    whole = _git(root, 'worktree', 'list', '--porcelain', '-z')
    if not whole.returncode:
        return [entry.split('\0') for entry in whole.stdout.decode('utf-8', 'surrogateescape').split('\0\0') if entry]
    found = [entry.splitlines() for entry in _said(root, 'worktree', 'list', '--porcelain').split('\n\n')]
    known = {'worktree', 'HEAD', 'branch', 'detached', 'bare', 'locked', 'prunable'}
    if any(entry[:1] != [line for line in entry if line.startswith('worktree ')] or {line.partition(' ')[0] for line in entry} - known for entry in found):
        raise ValueError('a worktree has a line break in its folder: move it, or update Git to 2.36')
    return found


def _first(root, common):
    """The folder of the first worktree, from itself or from what its Git folder keeps, as that of a submodule does; None when nobody knows."""
    mine = os.fsencode(str(common)) + b'\n'
    said = [_git(place, 'rev-parse', '--absolute-git-dir', '--show-toplevel') for place in (root, common)]
    return next((Path(os.fsdecode(one.stdout[len(mine):-1])) for one in said if not one.returncode and one.stdout.startswith(mine)), None)


def _worktrees(root):
    """(its name, the folder of the project there, its commit, its branch or None) of each worktree but those where `verify` works, the newest first."""
    found, inside, common = [], _inside(root), common_folder(root)
    for entry in _entries(root):
        said = dict(line.partition(' ')[::2] for line in entry)
        top = Path(said['worktree'])
        top = _same(top, common) and _first(root, common) or top  # Git gives its Git folder, when that is in another place
        folder = top / inside
        # A folder without its `.git`, or with that of another repository, is no worktree any more: what it has is of nobody.
        if said.get('HEAD', '').strip('0') and folder.is_dir() and (top / '.git').exists() and _same(common_folder(top), common) \
                and not in_verification_tree(folder):
            found.append((listed([top.name]), folder, said['HEAD'], said.get('branch', '')[len('refs/heads/'):] or None))
    order = _said(root, 'rev-list', '--no-walk', *(tree[2] for tree in found)).splitlines() if found else []
    return sorted(found, key=lambda tree: order.index(tree[2]))


def _lacks(root, commit, tips, merges):
    """Whether merging it would change the code of every main line."""
    for tip in tips:
        bases = _bases(root, commit, tip)
        if bases and (any(proof_code.alike(root, base, commit) for base in bases) or merges and proof_code.joined(root, tip, tip, commit)):
            return False
    return True


def elsewhere(root):
    """Where there is work that the main line lacks, in words: the worktrees and then the branches, each the newest first."""
    line, branches, found, merges = main_line(root), _tips(root), [], proof_code.settings(root)['merged']
    tips, told = _tips(root, line).values(), {line, 'origin/' + line}
    for name, folder, head, branch in _worktrees(root):
        left = waiting(folder)
        if left or branch not in told and _lacks(root, head, tips, merges):
            found.append('the worktree {} ({}{})'.format(name, listed([branch]) if branch else 'no branch, at ' + head[:12],
                                                         ', not committed: ' + listed(left) if left else ''))
            told.add(branch if branch != line else None)
    for name, commit in branches.items():
        if len(found) < SHOWN and not told & {name, _plain(name)} and _lacks(root, commit, tips, merges):
            found.append(listed([name]))
            told.add(name)
    return found


def work(root, feature, named=None):
    """(branch, commit) of the named work or the feature's sole branch. A named commit on no such branch has branch None."""
    line, tips = main_line(root), _tips(root)
    own = sorted({_plain(name) for name in tips if _plain(name) != line and name.rpartition('/')[2] == feature})
    if named:
        here = _tips(root, _plain(named))
        if here:
            return _plain(named), here.get(named) or [*here.values()][0]
        commit = _git(root, 'rev-parse', '-q', '--verify', named + '^{commit}').stdout.decode().strip()
        if not commit:
            raise ValueError('{} is not a branch or a commit of this repository'.format(listed([named])))
        own = [name for name in own if any(is_ancestor(root, commit, tip) for tip in _tips(root, name).values())]
        return own[0] if len(own) == 1 else None, commit
    if len(own) == 1:
        return own[0], [*_tips(root, own[0]).values()][0]
    raise ValueError('{}: say which one has the work with --revision <branch or commit>. There is work that {} lacks in: {}'.format(
        'more than one branch has the name of {}: {}'.format(feature, listed(own, len(own))) if own else 'no branch has the name of ' + feature,
        line, '; '.join(elsewhere(root)) or 'no place that Git knows'))


def _joins(root, commit, mains):
    """(whether it was made in the main line, the line, the side of the work, the merge) of each one that joined them, or a first part of the work."""
    tip = next((tip for tip in mains if is_ancestor(root, commit, tip)), None)
    brought, before = _came(root, commit, tip) if tip else (None, None)
    found = [(True, before, commit, brought)] if before else []
    span = [tip, '^' + commit] if tip and not before else [commit, *('^' + one for one in ([before] if before else mains))]
    merges = ('rev-list', '--first-parent', '--merges', '--parents')
    later = set(_said(root, 'rev-list', '--ancestry-path', *span).split()) if tip and not before else set()  # descendants after a fast-forward
    for merge, first, *others in map(str.split, _said(root, *merges, *span).splitlines()):
        found += [(False, other, first, merge if tip and not before else commit) for other in others if other != commit and other not in later]
    outside = set(_said(root, 'rev-list', *mains, '^' + commit).split())  # reachable from main but not from the work
    for merge, first, *others in map(str.split, _said(root, *merges, *mains, '^' + commit).splitlines()):
        found += [(True, first, other, merge) for other in others if other != commit and other not in outside]
    return found


def left_out(root, commit, mains):
    """(files still missing, (merge, base) if a main-line merge omitted all the work without later changes to every file, else None)."""
    files = set()
    for here, onto, side, merge in _joins(root, commit, mains):
        tree, conflicts = proof_code.merging(root, onto, side)
        brings = {*conflicts, *changed(root, onto, tree)} if tree and not (here and proof_code._copied(root, side, onto)) else set()  # or a squash had it
        left = brings - set(changed(root, onto, merge)) - set(changed(root, side, commit) if here else ())
        if left:  # as one commit, for Git has the work as merged already
            base = _base(root, side, onto)
            work = _said(root, '-c', 'user.name=smff', '-c', 'user.email=smff@example.invalid', 'commit-tree', side + '^{tree}', '-p', base, '-m', 'work')
            lacks = [(tip, *proof_code.merging(root, tip, work)) for tip in mains]
            left &= set.intersection(*({*conflicts, *changed(root, tip, tree)} for tip, tree, conflicts in lacks))
        if here and left and left == brings and not any(left <= {*changed(root, merge, tip)} for tip in mains):
            return left, (merge, base)
        files |= left
    return files, None


def lost(root, commit, name, branch):
    """([what to say of the merge in the main line that left out all the code of a work, or of its first part], empty when none did; the files)."""
    line = main_line(root)
    left, whole = left_out(root, commit, [*_tips(root, line).values()])
    return ['the merge {} left out all the code of {}. Put it on {line} again: `git switch -C {} {} && git rebase --onto {line} {}`, have it reviewed and '
            'merge it; if {line} is right without it, the owner decides it: "merged": false until this feature ends. Set it under {}.'.format(
                whole[0][:12], listed([name]), branch, commit, whole[1], proof_code.SETTING, line=quote(line))] if whole else [], left


def behind(root, feature, commit, before):
    """On the main line, (why the feature branch or the last review has work missing from this commit, files omitted by a merge)."""
    line, before = main_line(root), before or {}
    mains, last, seen = [*_tips(root, line).values()], before.get('branch'), before.get('revision')
    if not any(is_ancestor(root, commit, tip) for tip in mains):
        return None, None
    named = [name for name in _tips(root) if name.rpartition('/')[2] == feature and not name.startswith('origin/')]
    own = {name: tip for name, tip in _tips(root).items() if _plain(name) != line and name in [*named, *([*_tips(root, last)][:1] if last else ())]}
    merges, files, home = proof_code.settings(root)['merged'], set(), 'feat/' + feature
    if last != line and proof_code.exists(root, seen):
        own[seen] = seen
    for name, tip in own.items():
        if (name != seen or not last and len(own) == 1) and _lacks(root, tip, mains, merges):
            enter = 'git switch ' + (quote(name) if name != seen and name.isprintable() else '-c {} {}'.format(quote(home), tip))
            return ('{0} has work that {1} lacks: merge it. If it is there with a conflict solved by hand, bring {1} into it '
                    '(`{2} && git merge {1}`) and repeat this'.format(listed([name]), quote(line), enter)), []
        why, left = lost(root, tip, name, said_as(last or home if name == seen else _plain(name), quote(home))) if merges else ([], ())
        if why:
            return why[0], []
        files.update(left)
    return None, sorted(files)


def uncommitted(root, seen, branch):
    """The worktrees that have the branch of a work, or its commit without a branch, and code that is not committed: in words."""
    found = [(name, waiting(folder)) for name, folder, head, on in _worktrees(root) if (on == branch if on else head == seen)]
    return ['the worktree {} has code that is not committed: {}'.format(name, listed(left)) for name, left in found if left]


def unseen(root, seen, branch):
    """Where the branch of a work has code that is not in `seen`, the commit that was reviewed: in words, each with its way out."""
    line, tips = main_line(root), _tips(root, branch) if branch else {}
    found = ['{} has code that nobody reviewed: look at git diff {} {}'.format(listed([name]), seen[:12], said_as(name, tip)) for name, tip in tips.items()
             if branch != line and not is_ancestor(root, tip, seen) and not proof_code.updated(root, seen, tip)]
    found += uncommitted(root, seen, branch)
    for name, tip in () if tips else _tips(root, line).items():
        if is_ancestor(root, seen, tip) and _came(root, seen, tip)[1] is None and not proof_code.alike(root, seen, tip):
            return found + ['{0} went on from the reviewed commit with more code, and its branch is gone: review {0}, or name the branch again'.format(name)]
    return found
