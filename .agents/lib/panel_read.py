"""Reads one project for the panel, and changes nothing of it.

`stamp` says in milliseconds whether it has changed; `read` reads it whole, only with another stamp; `look` brings up to date what
changes without one. A project can be of any version: what cannot be read is in `problems`. Times are those of panel_git.py.
"""
import os
from pathlib import Path
import time

import events
import git_state
from panel_features import FEATURE_LIST, add_specs, listed, merge, stale
from panel_files import ENTRIES, LOGS, MANIFEST, Notes, entries, events_of, load, mark, moment, word
import panel_files
import panel_git
from panel_git import clean
import panel_hooks
from spec_paths import SPEC_BASES

OPEN = 5  # the last verifications without an end whose process is looked for
LOST = 500  # commits that no branch holds and whose parents are asked for
RESULTS, QUEUE, MERGES = 'verified.json', 'queue.json', 'integrate-queue.json'  # as verify.py and integrate.py name them


def _alone(root):
    return {'path': root, 'name': clean(os.path.basename(root)), 'branch': None, 'head': None, 'there': True}


def _state(root):
    """{git folder or None, whether it is of a repository around the project, last commit of each branch, worktrees, the
    commits they have}. The worktree of the main line goes first. One where commits are verified is left out, but
    what it has can be a merge on its way."""
    found, branches, trees = panel_git.facts(root)
    if found is None or found[1]:
        return {'common': found and found[0], 'nested': bool(found), 'branches': {}, 'trees': [_alone(root)], 'heads': []}
    if trees and root not in [tree['path'] for tree in trees]:
        # git names the worktree of a submodule by its git folder
        trees[0].update(_alone(root), branch=trees[0]['branch'], head=trees[0]['head'])
    main, place = panel_git.main_line(branches), git_state.verification_place(root, found[0])
    work = [tree for tree in trees if tree['path'] == root or
            not (git_state.in_verification_tree(tree['path']) or tree['path'] == str(place / 'tree'))]
    first = lambda tree: (main is None or tree['branch'] != main, tree['path'] != root, tree['path'])  # noqa: E731
    return {'common': found[0], 'nested': False, 'branches': branches, 'trees': sorted(work, key=first),
            'heads': sorted({tree['head'] for tree in trees if tree['head']})}


def folders_of(trees):
    """Where the worktrees that are there are, up to a limit."""
    return [os.path.realpath(tree['path']) for tree in trees if tree['there']][:panel_git.WORKTREES]


def _place(root, common):
    return str(git_state.verification_place(root, common or Path(root) / '.git'))


def _log_folder(root, common):
    return os.path.join(str(common), 'smff') if common else os.path.join(root, '.harness')


def stamp(root):
    """What tells that a project has changed: the last commit of each branch and worktree, and the times of its lists of
    features, specs, logs and verifications. Take it before `read`. It never fails."""
    root = os.path.realpath(str(root))
    try:
        state = _state(root)
    except Exception as error:  # noqa: BLE001 - `read` says it
        return str(error), mark(root)
    folders = folders_of(state['trees'])
    marks = [mark(os.path.join(root, MANIFEST))] + panel_hooks.marks(root)
    for folder in folders:
        marks.append(mark(os.path.join(folder, FEATURE_LIST)))
        for base in SPEC_BASES + ('progress',):
            try:
                held = entries(folder, base, folders)
            except (OSError, ValueError):
                continue
            for name, path in sorted(held.items()):
                if base != 'progress':
                    marks += [name, *(mark(path + said) for said in ('/tasks.md', '/requirements.md', '/design.md'))]
                elif name.startswith('impl_'):
                    marks += [name, mark(path)]
    marks += [mark(os.path.join(_place(root, state['common']), name)) for name in (RESULTS, QUEUE, MERGES)]
    marks += [mark(os.path.join(_log_folder(root, state['common']), name)) for name in LOGS] + [mark(os.path.join(str(state['common']), 'shallow'))]
    trees = tuple((tree['path'], tree['branch'], tree['head'], tree['there']) for tree in state['trees'])
    return str(state['common']), tuple(sorted(state['branches'].items())), tuple(state['heads']), trees, tuple(marks)


def begun(told):
    """The full verifications without an end in the log."""
    ended = {event['run'] for event in told if event['event'] == 'verification finished'}
    return [event for event in told if event['event'] == 'verification started' and event['run'] not in ended]


def _verifications(place, told, lines, notes):
    """What the full verification has left. Our record has the last result of each commit, and the log the ones before."""
    results, queue, merges = [notes.attempt('verifications', os.path.join(place, name), load, os.path.join(place, name),
                                            [os.path.realpath(place)], default=[]) for name in (RESULTS, QUEUE, MERGES)]
    results = [{'commit': commit, 'result': said['result'], 'from': moment(said.get('started')),
                'to': moment(said.get('finished')), 'tree': said.get('tree') if events.KINDS['commit'](said.get('tree')) else None}
               for commit, said in (results.items() if isinstance(results, dict) else ())
               if events.KINDS['commit'](commit) and isinstance(said, dict) and said.get('result') in ('pass', 'fail')]
    opened = [{'run': event['run'], 'commit': event['commit'], 'from': event['at'], 'pid': event['pid'], 'since': event['since'], 'alive': None}
              for event in begun(told) if event['run']]
    began = {one['commit']: one['from'] or 0 for one in results}
    results += [{'commit': said['commit'], 'result': said['result'], 'from': None if said['seconds'] is None else said['at'] - said['seconds'],
                 'to': said['at'], 'tree': None} for said in told if said['event'] == 'verification finished' and said['commit']
                and said['result'] in ('pass', 'fail') and said['at'] < began.get(said['commit'], float('inf'))]
    queue, merges = [[item.get(name) for item in items if isinstance(item, dict)] if isinstance(items, list) else []
                     for items, name in ((queue, 'commit'), (merges, 'branch'))]
    queued = [{'commit': commit} for commit in queue if events.KINDS['commit'](commit)]
    all_ = results + opened + queued
    names = lines([one['commit'] for one in all_])
    for one in all_:
        one['branch'] = names[one['commit']]
    return {'results': sorted(results, key=lambda one: one['to'] or 0), 'open': opened, 'queued': queued,
            'merging': [name for name in map(word, merges) if name]}


def _alive(one):
    """Whether the process that began a verification is still the same; None when the log does not say which it is."""
    if one['alive'] is False or not one['pid'] or one['since'] is None:
        return one['alive']
    began = moment(git_state.process_start(one['pid']))
    if began is None and git_state.process_start(os.getpid()) is None:
        return None  # this machine does not say it of any process
    return began is not None and abs(began - one['since']) <= 2


def _creating(raw):
    """Whether the project is being created: git would run a filter that an order put in its settings. A commit after it was handed over is of the person."""
    try:
        said = load(os.path.join(raw['log'], 'create.json'), [os.path.realpath(raw['log'])])
        return not (said.get('over') or said.get('own') and any(tree['head'] for tree in raw['worktrees']))
    except (FileNotFoundError, NotADirectoryError):
        return False
    except Exception:  # noqa: BLE001 - a record that cannot be used may be of one
        return True


def _edited(raw, notes):
    """The worktrees with what is not committed in them; None where it is not known."""
    found, paths, asks = [], [tree['path'] for tree in raw['worktrees']], raw['git'] and not _creating(raw)
    for tree in raw['worktrees']:
        others = [path for path in paths if path != tree['path']]
        names, edited = notes.attempt('changes', tree['path'], panel_git.changes, tree['path'], others, tree['head'], default=(
            None, None)) if asks and tree['there'] else (None, None)
        found.append(dict(tree, uncommitted=None if names is None else len(names), edited=edited,
                          listed=names is not None and FEATURE_LIST in names))
    return found


def _running(verifications):
    last = verifications['open'][-OPEN:]
    return dict(verifications, open=verifications['open'][:-OPEN] + [dict(one, alive=_alive(one)) for one in last])


def look(raw):
    """What was read, brought up to date in what changes without a new stamp: the uncommitted files and the last edit of
    each worktree, and which verifications still run. `raw` stays as it was."""
    notes = Notes()
    notes.problems = [problem for problem in raw['problems'] if problem['code'] != 'changes']
    return dict(raw, worktrees=_edited(raw, notes), verifications=_running(raw['verifications']), problems=notes.problems,
                retry=raw['retry'] or notes.retry)


def read(root):
    """All that the panel knows of a project; it never fails. Its keys:
    root, name, at (when it was read); git: True, False (no repository) or None (not known); main: `main`, `master` or
    None; cut: the history lacks the parents of some commits.
    worktrees [{path, name, branch, head, there, features (how many it lists; None: not read), uncommitted, edited (the
    newest time among them), listed (its feature list is not committed)}], the one of the main line first.
    features [{key (unique), id, name, title, status, type, sdd, blocked_from, approval ({by, reference, commit, at, stale: of other texts, if it only waits to begin} or None),
    worktree, own (that worktree is on the branch of the feature), elsewhere [{worktree, status}], spec, spec_in, phases [{title,
    tasks, done, open, closing}], requirements [R<n>], tested (the requirements its log names with a test; None: no log)}].
    specs: spec folders that no feature lists. commits [{id, parents, at, on (main, a branch or None), merge (the one that brought
    it to the main line), text, names}]; sides {a merge that is not in the main line: what it brings};
    branches [{name, tip, at, commits (ahead of the main line; None past a limit), first, feature}]; merges [{commit, at,
    text, tip, commits, branch, first, names}]: newest first; `names` are keys of features.
    verifications {results [{commit, branch, result, from, to, tree}], open [{run, commit, branch, from, pid, since,
    alive}], queued [{commit, branch}], merging [branch]}. events, tests: lines of the log with every field of their
    event; skipped {lines, events, versions}; log: the folder where it is. clis: as panel_hooks.py gives them.
    problems [{code, where, why}]; retry: read again even with the same stamp."""
    root, notes = os.path.realpath(str(root)), Notes()
    raw = {'root': root, 'name': clean(os.path.basename(root)), 'at': int(time.time()), 'git': None, 'main': None,
           'worktrees': [], 'features': [], 'specs': [], 'commits': [], 'branches': [], 'merges': [], 'cut': False,
           'sides': {}, 'verifications': {'results': [], 'open': [], 'queued': [], 'merging': []}, 'events': [], 'tests': [],
           'skipped': {}, 'problems': notes.problems, 'retry': False, 'clis': [], 'log': None}
    if not os.path.isdir(root):
        notes.add('absent', root, 'its folder is not there')
        return raw
    manifest = notes.attempt('manifest', MANIFEST, load, os.path.join(root, MANIFEST), [root], default=raw)
    if manifest is raw and not notes.problems:
        notes.add('manifest', MANIFEST, 'it is not there: SMFF is not installed in this folder')
    known = notes.attempt('git', root, _state, root)
    state = known or {'common': None, 'nested': False, 'branches': {}, 'trees': [_alone(root)], 'heads': []}
    if state['nested']:
        notes.add('nested', root, 'it is a folder of another repository, whose history is not its own')
    trees, folders, main = state['trees'], folders_of(state['trees']), panel_git.main_line(state['branches'])
    raw.update(git=known and bool(state['common']) and not state['nested'], main=main, worktrees=trees)
    if len(folders) < sum(tree['there'] for tree in trees):
        notes.add('left', root, 'only the features of {} worktrees are read'.format(len(folders)))
    lists = []
    for tree in trees:
        tree['features'] = None
    for tree, folder in zip([tree for tree in trees if tree['there']], folders):
        said = notes.attempt('features', os.path.join(folder, FEATURE_LIST), listed, folder, folders)
        if said:
            lists.append((tree, said[0]))
            if said[1]:
                notes.add('left', os.path.join(folder, FEATURE_LIST), '{} entries were left out: without an identifier or a name, '
                          'repeated, or over {}'.format(said[1], ENTRIES))
        tree['features'] = len(said[0]) if said else None
    history = notes.attempt('history', root, panel_git.history, root, state, {
        item['approval']['digest'] for _, features in lists for item in features.values() if item['approval']} - {None}) \
        if raw['git'] else None
    history = history or {'commits': [], 'branches': [], 'merges': [], 'cut': False, 'left': 0, 'approvals': {}, 'unread': None}
    if history['unread']:
        notes.add('approvals', FEATURE_LIST, history['unread'])
        notes.retry = notes.retry or not history['searched']
    if history['left']:
        notes.add('left', root, 'the {} branches that moved least recently are left out'.format(history['left']))
    raw['log'] = _log_folder(root, state['common'])
    raw['worktrees'] = _edited(raw, notes)
    features, names = merge(lists, main, stale(raw['worktrees'], history['branches'], main))
    raw['specs'] = add_specs(features, trees, folders, notes)
    for item in features:
        approval = item['approval']
        if approval:
            del approval['tasks']
            approval['commit'], approval['at'] = history['approvals'].get(approval.pop('digest'), (None, None))
    commits = {commit['id']: commit for commit in history['commits']}

    def lines(asked):
        """{commit: the branch that it is of}. A merge that is not in the main line is of none: it is of the one that it brings."""
        sides, lost = {one['id']: one['parents'][1] for one in history['commits'] if not one['on'] and len(one['parents']) > 1}, [
            commit for commit in asked if commit not in commits][-LOST:]
        if raw['git'] and lost:
            sides.update(notes.attempt('verifications', root, panel_git.sides, root, lost, default={}))
        raw['sides'] = sides
        return {commit: commits.get(sides.get(commit, commit), {'on': None})['on'] for commit in asked}
    for one in history['branches']:
        own = names.branch(one['name']) if one['name'] != main else []
        raw['branches'].append(dict(one, feature=own[0] if len(own) == 1 else None))
    told, tests, skipped = events_of(raw['log'], notes)
    if state['nested']:  # the log is of all the repository
        told, tests = ([one for one in some if one['worktree'] == os.path.basename(root)] for some in (told, tests))
    raw.update(
        features=features, events=told, tests=tests, skipped=skipped, cut=history['cut'],
        clis=notes.attempt('clis', root, panel_hooks.clis, root, None if manifest is raw else manifest, told, default=[]),
        commits=[dict(commit, names=names.text(commit['text'])) for commit in history['commits']],
        merges=[dict(merge, names=sorted({*names.text(merge['text']), *names.branch(merge['branch'])})) for merge in history['merges']],
        verifications=_running(_verifications(_place(root, state['common']), told, lines, notes)), retry=notes.retry)
    return raw
