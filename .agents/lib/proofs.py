"""What a feature proves to start and to be `done`, in a project without a team policy; standard library only.

`progress/proofs/<name>.json` keeps where its work left the main line, its last review and what closed it. A feature with
a noted start has the mark `"proofs": 1` in feature_list.json: with it, a lost file is a refusal and not a feature of before.
`proof_code.py` says what Git knows of the work and `proof_runs.py` which code passed; nothing here runs a check. A refusal
says how to go on, and that way never closes a feature that the main line lacks. The caller holds the workflow lock.
"""
from datetime import datetime, timezone
import re
from shlex import quote
import threading

from git_state import MOMENT, _git, is_ancestor
import optional
import proof_code
import proof_places
import proof_runs
import safe_fs
from workflow_store import read_state_json, render_json

REVIEWED = ('approved', 'waived')
WORKFLOW = './.agents/bootstrap.sh workflow-'
NOTE = '`' + WORKFLOW + 'transition --feature-id {} --target in_progress`'

RECORD = '`' + WORKFLOW + 'review --feature-id {} --decision approved --reviewer "<who>" --evidence-ref "<where they said it>"`'


def _place(feature):
    return 'progress/proofs/{}.json'.format(feature.get('name'))


def _unshared(root, feature):
    """ValueError when the proof file of a feature is that of another one with the same name."""
    try:
        other = (read_state_json(root, _place(feature))[1] or {}).get('feature_id')
    except (ValueError, AttributeError):
        return
    if isinstance(other, str) and other != feature.get('id'):
        raise ValueError('{0} is of {1}, which has the same name: give {2} another name in feature_list.json, or delete that file if {1} is no more'
                         .format(_place(feature), other, feature.get('id')))


def _read(root, feature):
    """The proof file of a feature; None when there is none."""
    _unshared(root, feature)
    try:
        text, proof = read_state_json(root, _place(feature))
        if text is None:
            return None
        if proof['format_version'] == 1 and proof['feature_id'] and isinstance(proof.get('review', {}), dict):
            return proof
    except (ValueError, TypeError, KeyError, AttributeError):
        pass
    raise ValueError('{} is broken or of another version: restore it from Git, or delete it and note the start again with {}'.format(
        _place(feature), NOTE.format(feature.get('id'))))


def _write(root, feature, proof):
    safe_fs.write_text(root, _place(feature), render_json(proof))


def noted(root, feature):
    """Whether the start of a feature was noted, and its proof file is there."""
    return bool(feature.get('proofs')) and _read(root, feature) is not None


def _noted(root, feature):
    """The proof file of a feature whose start was noted."""
    if noted(root, feature):
        return _read(root, feature)
    lost = '{} is lost: restore it from Git, or'.format(_place(feature)) if feature.get('proofs') else 'its start was not noted:'
    raise ValueError('{}: {} note it with {}'.format(feature['id'], lost, NOTE.format(feature['id'])))


def decision(root, feature):
    """The one of the last review of a feature; None without a review."""
    return ((_read(root, feature) or {}).get('review') or {}).get('decision') if feature.get('proofs') else None


def check_start(root, feature, approval):
    """ValueError when the start of a feature cannot be noted; `approval`: the one that is recorded for its spec."""
    if proof_code.settings(root)['approval'] and feature.get('sdd') is not False and not str((approval or {}).get('reviewer') or '').strip():
        raise ValueError('nobody has approved the spec of {0}: when a person approves it, record it with `{1}approve --feature-id {0} '
                         '--reviewer "<who>" --evidence-ref "<where they said it>"`'.format(feature['id'], WORKFLOW))
    if proof_code.shared(root):
        proof_code.main_line(root)


def _began(root, feature):
    """The commit of the main line that the work of a feature starts from: code that is there before the start is work too."""
    try:
        commit = proof_places.work(root, feature['name'])[1]
    except ValueError:  # it has no branch yet
        commit = _git(root, 'rev-parse', '-q', '--verify', 'HEAD^{commit}').stdout.decode().strip()
    return proof_code.left_at(root, commit) or commit if commit else None


def start(root, feature):
    """Write the proof file of a feature that starts, or starts again; the mark for its entry. Of one that started before, nobody
    knows where."""
    _unshared(root, feature)
    again = feature['status'] in ('in_progress', 'blocked')
    if not again or not noted(root, feature):
        since = None if again or not proof_code.shared(root) else _began(root, feature)
        _write(root, feature, {'format_version': 1, 'feature_id': feature['id'], 'since': since})
    return 1


def close(root, feature, closed):
    _write(root, feature, dict(_noted(root, feature), closed=closed))


def _work(root, feature, named, before):
    """`proof_places.work`, unless it is the main line and that line lacks the work of the branch of the feature; and what a merge left out."""
    branch, commit = proof_places.work(root, feature['name'], named)
    why, left_out = proof_places.behind(root, feature['name'], commit, before)
    if why:
        raise ValueError(why)
    return branch, commit, left_out


def _compared(root, since, commit, only_records):
    """ValueError when a work is not something new to review, or is not only records and somebody says it."""
    line, base = proof_code.main_line(root), proof_code.left_at(root, commit)
    base = base or (since if proof_code.exists(root, since) else None)
    files = None if not base else [] if is_ancestor(root, commit, base) else proof_code.changed(root, base, commit)
    if only_records and files is None:
        raise ValueError('nobody knows where this work left {}: record the review without --only-records'.format(line))
    if only_records and files:
        raise ValueError('this work changes code: {}. Have it reviewed, and record it without --only-records'.format(proof_code.listed(files)))
    if files == [] and not only_records:
        raise ValueError('it has no other code than where it left {}. If the work is in another place, name it with --revision <branch or commit>; '
                         'there is work that {} lacks in: {}. If it changes only records, say it with --only-records'.format(
                             line, line, '; '.join(proof_places.elsewhere(root)) or 'no place that Git knows'))


def review(root, feature, decision, reviewer, evidence_ref, reason=None, named=None, only_records=False):
    """Record the last review of a feature, or that its owner waives it, of the last commit of its work."""
    proof, git = _noted(root, feature), proof_code.shared(root)
    proof_code.settings(root)
    if decision not in REVIEWED + ('changes_requested',):
        raise ValueError('--decision is approved, changes_requested or waived')
    said = {'decision': decision, 'reviewer': reviewer, 'evidence_ref': evidence_ref, 'reason': reason}
    said = {name: ' '.join((text or '').split()) for name, text in said.items()}
    needed = {'reviewer': '--reviewer, who reviewed it or waives it', 'evidence_ref': '--evidence-ref, where they said it',
              **({'reason': '--reason, why it is waived'} if decision == 'waived' else {})}
    empty = [words for name, words in needed.items() if not said[name]]
    if empty:
        raise ValueError('a review that is {} needs {}'.format(decision, '; '.join(empty)))
    branch = commit = left = None
    if git:
        branch, commit, left = _work(root, feature, named, proof.get('review'))
        waiting = proof_places.uncommitted(root, commit, branch)
        if waiting:
            raise ValueError('{}. Commit it, and repeat this'.format('; '.join(waiting)))
        _compared(root, proof['since'], commit, only_records)
    elif named or only_records:
        raise ValueError('without Git the review is of the files that are here: record it without --revision and --only-records')
    left_out = {'left_out': left} if left else {}  # by a merge: the reviewer has to know it
    proof['review'] = {**said, **left_out, 'branch': branch, 'revision': commit, 'code': proof_code.code(root, commit), 'only_records': only_records,
                       'at': datetime.now(timezone.utc).strftime(MOMENT), 'assurance': 'declared-not-authenticated'}
    proof.pop('closed', None)
    _write(root, feature, proof)
    return {'review': decision, **left_out, 'branch': branch, 'revision': commit, 'assurance': 'declared-not-authenticated'}


def _unmerged(root, commit, branch, record):
    """What to say of a work that the main line has not received."""
    line, what = quote(proof_code.main_line(root)), proof_places.said_as(branch, commit) if branch and proof_code.exists(root, branch) else commit
    merge = './.agents/bootstrap.sh integrate ' + what if optional.installed('factory') else 'git switch {} && git merge --no-ff {}'.format(line, what)
    return ('{0} has not received {1} as it was reviewed. If it is not merged: `{2}`; if a server merged it: `git fetch`. If it is merged with something '
            'more, or with a conflict solved by hand, have {0} reviewed (git show --remerge-diff <merge>) and record it: {3} --revision {0}`'.format(
                line, what, merge, record[:-1]))


def _passed(root, commits, full):
    """The whole run that passed on the code of the first of these commits that has one; None: the files that are there, without Git."""
    kept = {digest: run for digest, run in proof_runs.runs(root).items() if run.get('full') is True or not full}
    for commit in commits if kept else ():
        run = kept.get(proof_code.code(root, commit))
        if run:
            return {'commit': commit, 'at': run.get('at'), 'full': run.get('full')}
    return None


def _unrun(root, got, work, full):
    """What to say when no whole run passed on the main line, or on the work when that line has not received it."""
    where, there = work or 'the files that are here', ''
    if got:
        where = proof_code.main_line(root)
        there = 'git switch {} && {}'.format(quote(where), 'git pull --ff-only && ' if got['into'] != where else '')
    return 'no whole run of the checks passed on {}: `{}./check.sh{} --quiet`'.format(where, there, ' --full' if full else '')


def judge(root, feature, full, named=None):
    """(what is missing, each with its way out; what closes the feature, None when something is missing). `full`: only a run of
    `./check.sh --full` counts; `named`: the branch or the commit with the work, when the review is not asked for."""
    asked, proof, git = proof_code.settings(root), _noted(root, feature), proof_code.shared(root)
    record, review, missing = RECORD.format(feature['id']), proof.get('review') if asked['review'] else None, []
    branch = commit = got = run = None
    if asked['review'] and (not review or git and not review.get('revision')):
        review = None
        missing.append('nobody has reviewed it: give it to somebody who did not build it, and record what they say: {}. Only the owner can waive '
                       'it, with --decision waived and --reason'.format(record))
    elif review and review.get('decision') not in REVIEWED:
        missing.append('its last review asked for changes ({}): commit them, have them reviewed and record it: {}'.format(
            proof_code.listed([str(review.get('evidence_ref'))]), record))
    try:
        if git and review:
            branch, commit = review.get('branch'), review['revision']
        elif git and (asked['checks'] or asked['merged']):
            branch, commit, _ = _work(root, feature, named, None)
        if commit and not proof_code.exists(root, commit):
            commit = None
            raise ValueError(proof_code.ABSENT.format(review['revision']))
        if commit and asked['merged']:
            got = proof_code.received(root, commit)
            missing += [] if got else [_unmerged(root, commit, branch, record)]
            home = 'feat/' + feature['name']
            missing += proof_places.lost(root, commit, branch or commit, proof_places.said_as(branch or home, quote(home)))[0]
        if review and git:
            missing += ['{}. Have it reviewed, once it is committed, and record it: {}'.format(one, record)
                        for one in proof_places.unseen(root, commit, branch)]
        elif review and review.get('code') != proof_code.code(root):
            missing.append('the files are not those that were reviewed: have them reviewed again, and record it: ' + record)
    except ValueError as error:
        missing.append(str(error))
    if asked['checks'] and (commit or not git):
        run = _passed(root, proof_code.line_from(root, got) if got else [commit], full)
        missing += [] if run else [_unrun(root, got, commit and 'the code of ' + proof_code.listed([branch or commit]), full)]
    if missing:
        return missing, None
    checks = [check for check in optional._manifest(root).get('quality_checks') or [] if isinstance(check, dict)]
    return [], {'off': [gate for gate in proof_code.GATES if not asked[gate]], 'merged': got, 'checks': run,
                'not_in_the_main_line': '; '.join(proof_places.elsewhere(root)) or 'nothing' if git else None,
                'project_checks': len(checks), 'not_required': [check.get('id') for check in checks if check.get('required') is False]}


def exceptions(root, features):
    """What did not go as usual, in one line for workflow-check, empty when all did. ValueError for wrong settings, and for a feature
    that is `done` while its proof file does not say what closed it."""
    asked, ended = proof_code.settings(root), [one for one in features if one.get('status') == 'done' and one.get('proofs')]
    lost = ['{0} is done, and {1} does not say what closed it: restore that file from Git, or reopen it with `{2}transition --feature-id {0} --target '
            'in_progress --reason "<why>"` and finish it with /done'.format(one.get('id'), _place(one), WORKFLOW)
            for one in ended if not isinstance((_read(root, one) or {}).get('closed'), dict)]
    if lost:
        raise ValueError('; '.join(lost))
    said = {'closed with a waived review': [one for one in ended if decision(root, one) == 'waived'],
            'in progress without a noted start': [one for one in features if one.get('status') == 'in_progress' and not noted(root, one)],
            'gates that are off': [{'id': gate} for gate in proof_code.GATES if not asked[gate]],
            'checks that are not required': [check for check in optional._manifest(root).get('quality_checks') or []
                                             if isinstance(check, dict) and check.get('required') is False]}
    return '; '.join('{}: {}'.format(what, proof_code.listed([str(one.get('id')) for one in found], len(found))) for what, found in said.items() if found)


def to_finish(root, feature, building, ticked):
    """What `brief` says that a feature in progress lacks to be `done`, unless it is still `building`, or how to note its start. `ticked`:
    every task is. Git has one second."""
    command, found = '`' + WORKFLOW + '{} --feature-id ' + str(feature.get('id')) + ' --target done`', []

    def look():
        try:
            from workflow import _full_required  # it imports this file
            _noted(root, feature)
            lacks = [re.split('[:.] ', one)[0] for one in ([] if building else judge(root, feature, _full_required(root))[0])]
            found.append('; '.join(lacks) or not building and 'only {}{}'.format('' if ticked else 'its last tasks, and then ', command.format('transition')))
        except Exception as error:  # noqa: BLE001 - the brief goes on, and says it
            found.append(' '.join(str(error).split()))
    thread = threading.Thread(target=look, daemon=True)  # the brief ends without a Git that is slow
    thread.start()
    thread.join(1)
    return found[0] if found else '{} says it{}'.format(command.format('validate'), '' if ticked else ', once every task is ticked')
