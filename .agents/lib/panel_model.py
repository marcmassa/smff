"""Where each feature of a project is, now and before, and what waits for a person, from what `panel_read.read` gives.

A past stage comes from the first record that has it: the log (`log`), git (`git`), or a text that only mentions it (`deduced`).
What no record says is None, and is never filled in.
"""
from datetime import date, timedelta
import re
import time

from panel_swarm import Named, swarm

STAGES = ('pending', 'spec', 'approval', 'building', 'review', 'verification', 'main')
STATUS = {'pending': 'pending', 'spec_ready': 'approval', 'in_progress': 'building', 'done': 'main'}
WORKING = STAGES[3:6]  # the stages of a feature `in_progress`
DAY, DAYS = 24 * 3600, 14
REVIEW = re.compile(r'\b(?:review|revisi[oó]n)', re.I)
FIX = '(hot)?fix/'
DATE = re.compile(r'(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)')


def _merges(raw):
    """{feature: its merges into the main line that are no fix, from the oldest}."""
    found = {}
    for merge in reversed(raw['merges']):
        for key in merge['names'] if not _of(FIX, merge) else ():
            found.setdefault(key, []).append(merge)
    return found


def _of(kind, merge):
    """Whether it is of a branch `fix/` or `spec/`: this one brings the spec alone, and nothing gets to the main line with it."""
    return re.match(kind, merge['branch'] or '', re.I)


def _verifying(raw):
    """The branches with a commit that waits for its full verification or is in it."""
    said = raw['verifications']
    return {one['branch'] for one in said['open'] if one['alive']} | {one['branch'] for one in said['queued']} | set(
        said['merging'])


def present(raw):
    """{feature: {stage (None: not known), blocked}}, by the table of stages."""
    owners, merged = {branch['name']: branch['feature'] for branch in raw['branches']}, _merges(raw)
    verifying, found = {owners.get(name) for name in _verifying(raw)}, {}
    for item in raw['features']:
        blocked = item['status'] == 'blocked'
        stage = STATUS.get(item['blocked_from'] if blocked else item['status'])
        if stage == 'pending' and item['spec']:
            stage = 'spec'
        elif stage == 'building' and item['phases'] and not sum(phase['open'] for phase in item['phases']) \
                and sum(phase['tasks'] for phase in item['phases']):
            stage = 'verification' if item['key'] in verifying else 'review'
        elif stage is None and not blocked and not all(_of('spec/', merge) for merge in merged.get(item['key'], ())):
            stage = 'main'
        found[item['key']] = {'stage': stage, 'blocked': blocked}
    return found


def brought(raw):
    """{commit: the merge that brought it to the main line}, also of a merge that failed before that one."""
    found = {commit: merge for merge in raw['merges'] for commit in (merge['commit'], merge['tip'])}
    found.update({commit['id']: found[commit['merge']] for commit in raw['commits'] if commit.get('merge') in found})
    return dict({commit: found[side] for commit, side in raw['sides'].items() if side in found}, **found)


def _branch_of(raw):
    """What tells the features of a commit: those of its branch, or of the merge that brought it."""
    owners = {branch['name']: [branch['feature']] for branch in raw['branches'] if branch['feature']}
    on, merges = {commit['id']: commit['on'] for commit in raw['commits']}, brought(raw)

    def features(commit, branch=None):
        if branch in owners:
            return owners[branch]
        return merges[commit]['names'] if commit in merges else owners.get(on.get(raw['sides'].get(commit, commit)), [])
    return features


def _closings(raw, logged, stages):
    """{feature: (the merge that took it to the main line, or None; whether that is only deduced; when the log closed it)}.
    A merge before the approval, or while the log has the feature at work, is of its spec or of a part."""
    found, named = {}, Named(raw['features'])
    approved = {item['key']: item['approval']['at'] for item in raw['features'] if item['approval'] and item['approval']['at']}
    for event in raw['events']:
        if event['event'] == 'approval recorded':
            key = named(event['feature'])
            approved[key] = min(approved.get(key, event['at']), event['at'])
    for key, merges in _merges(raw).items():
        path, own = logged.get(key, ()), [merge for merge in merges if not _of('spec/', merge)]
        closed, some, sure = next((at for stage, at, _ in path if stage == 'main'), None), [], True
        if closed is not None:
            before = [merge for merge in own if (merge['at'] or 0) < closed]
            after = [merge for merge in own if merge not in before and (merge['first'] or 0) <= closed]
            open_ = [merge for merge in after if merge['first'] is not None]
            some, sure = open_ + before[::-1] + after, bool(open_) or not (before and after)
        elif stages.get(key, {}).get('stage') == 'main':
            first, last = (path[0][1], path[-1][1]) if path else (0, 0)
            some = [merge for merge in own if not first <= (merge['at'] or 0) < last]
            after = [merge for merge in some if (merge['at'] or 0) >= max(approved.get(key, 0), last)]
            some, sure = after or some or own, len(after) == 1
        found[key] = some[0] if some else None, not sure, closed
    return found


def _next(event, stage):
    """The stage of a feature after an event of the log, from the one it was in."""
    name = event['event']
    if name == 'feature transitioned':
        to = STATUS.get(event['to'])
        if event['from'] == 'blocked' and to == 'building' and stage in WORKING:
            return stage  # it goes on where it was
        return to or stage
    if stage == 'main':
        return stage  # an amendment of a closed feature does not move it
    if name in ('spec started', 'spec checked'):
        return 'spec' if stage in (None, 'pending', 'spec') else stage
    if name == 'phase checked' and event['result']:
        return 'review' if event['result'] == 'done' else 'building'
    if name == 'review started':
        return 'review'
    if stage in (None,) + WORKING:
        return {'verification started': 'verification', 'verification finished': 'review'}.get(name, stage)
    return stage


def _logged(raw):
    """{feature: [(stage, when it got there, whether the event is the change itself, and not a sign of being there)]}, by the log."""
    named, features, found = Named(raw['features']), _branch_of(raw), {}
    for event in raw['events']:
        keys = [named(event['feature'])]
        if event['event'].startswith('verification ') and not event['feature']:
            keys = features(event['commit'])
        for key in filter(None, keys):
            path = found.setdefault(key, [])
            before = path[-1][0] if path else None
            stage = _next(event, before)
            if stage and stage != before:
                path.append((stage, event['at'], event['event'] == 'spec started' or event.get('from', 'blocked') not in (None, 'blocked')))
    return found


def _dated(text):
    """The start, on this machine, of the last day that a text names, or None."""
    for year, month, day in reversed(DATE.findall(text or '')):
        try:
            return int(time.mktime(date(int(year), int(month), int(day)).timetuple()))
        except (ValueError, OverflowError):
            pass
    return None


def _recorded(item, merge, deduced, firsts, reviews):
    """{stage: (when, source)} of a feature, by git and by what a text mentions. `firsts`: when each of its branches began, up to
    the merge that closed it."""
    found, approval = {}, item['approval'] or {}
    if merge:
        found['main'] = merge['at'], 'deduced' if deduced else 'git'
    git = 'deduced' if deduced and len(firsts) > 1 else 'git'  # one of them could be the first that closed it
    until = merge['at'] if merge and merge['at'] is not None else float('inf')
    begun = min(firsts) if firsts and None not in firsts and min(firsts) <= until else None  # two machines, two clocks
    approved = (approval['at'], 'git') if approval.get('at') is not None else (_dated(approval.get('reference')), 'deduced')
    if approved[0] is not None and approved[0] > until:
        approved = None, None  # an amendment, approved after the merge
    if not item['sdd']:
        found['building'] = (begun, git) if begun is not None else approved
    elif begun is None or approved[0] is None or begun < approved[0] + (DAY if approved[1] == 'deduced' else 1):
        found['spec'] = begun, git
        found['building'] = approved if begun is None or approved[0] is None or approved[0] >= begun else (None, None)
    else:
        found['building'] = approved  # its branch began after the approval: nothing says when the spec did
    since = found['building'][0]
    if since is not None:
        found['review'] = min((at for at in reviews if since <= at < until), default=None), 'deduced'
    return found


def moments(raw):
    """{feature: [{stage, from, to, source}]}, its path up to where it is now. `from` is None when no record says when it
    got there, and `to` when none says when it left."""
    logged, merged, now = _logged(raw), _merges(raw), present(raw)
    closings, open_, reviews, found = _closings(raw, logged, now), {}, {}, {}
    for branch in raw['branches']:
        if branch['commits'] != 0:
            open_.setdefault(branch['feature'], []).append(branch['first'])
    for commit in raw['commits']:
        if commit['names'] and commit['at'] is not None and len(commit['parents']) < 2 and REVIEW.search(commit['text']):
            for key in commit['names']:
                reviews.setdefault(key, []).append(commit['at'])
    for item in raw['features']:
        key, stage = item['key'], now[item['key']]['stage']
        path = [(name, at, 'log') for name, at, _ in logged.get(key, ())]
        (merge, deduced, _), own = closings.get(key, (None, False, None)), merged.get(key, [])
        firsts = [one['first'] for one in (own[:own.index(merge) + 1] if merge else own)] + ([] if merge else open_.get(key, []))
        known = _recorded(item, merge, deduced, firsts, reviews.get(key, ()))
        if path and not logged[key][0][2]:  # the log began when it was already there
            at, source = known.get(path[0][0], (None, None))
            if source == 'git' and at is not None and at < path[0][1]:
                path[0] = path[0][0], at, source
        order = [name for name in STAGES if (item['sdd'] or name not in ('spec', 'approval') or name == stage) and (
            name != 'verification' or stage == name)]

        def filled(names, first=0, last=float('inf')):
            for name in names:
                at, source = known.get(name, (None, None))
                sure = at is not None and first <= at <= last
                yield name, at if sure else None, source if sure else None
        if path:
            left = STAGES.index(path[0][0])
            before = list(filled([name for name in order if STAGES.index(name) < left], last=path[0][1]))
            if stage and path[-1][0] != stage:
                done = STAGES.index(path[-1][0])
                after = [name for name in order if done < STAGES.index(name) <= STAGES.index(stage)] or [stage]
                path += list(filled(after, first=path[-1][1])) if after != [stage] or done < STAGES.index(stage) \
                    else [(stage, None, None)]  # taken back by hand: no record says when
            path = before + path
        elif stage:
            path = list(filled([name for name in order if STAGES.index(name) <= STAGES.index(stage)]))
        starts = [at for _, at, _ in path[1:]] + [None]
        found[key] = [{'stage': name, 'from': at, 'to': to, 'source': source} for (name, at, source), to in zip(path, starts)]
    return found


def timeline(raw):
    """What happened, from the oldest: the merges, with their kind (`fix`, `amendment` of a closed feature, `feature` or `other`), whether
    one `closes` a feature, and `source` `deduced` when others could; the full verifications that ended, the approvals in git, and what
    the log says of the features."""
    named, features, done, found = Named(raw['features']), _branch_of(raw), set(), []
    closings = _closings(raw, _logged(raw), present(raw))
    for merge in reversed(raw['merges']):
        mine = {} if _of(FIX, merge) else {key: closings[key] for key in merge['names']}
        again = [key in done or one is None and closed is not None and closed < (merge['at'] or 0) for key, (one, _, closed) in mine.items()]
        kind = 'fix' if _of(FIX, merge) else 'other' if not again else 'amendment' if all(again) else 'feature'
        closes = {key for key, (one, _, _) in mine.items() if one is merge}
        done |= closes
        found.append({'event': 'merge', 'at': merge['at'], 'kind': kind, 'features': merge['names'], 'commit': merge['commit'],
                      'text': merge['text'].split('\n')[0], 'branch': merge['branch'], 'closes': bool(closes)})
        if any(deduced for _, deduced, _ in mine.values()):
            found[-1]['source'] = 'deduced'
        if kind != 'feature' and merge['first'] is not None:  # the path of a feature is in its moments
            found[-1]['first'] = merge['first']
    for one in raw['verifications']['results']:
        found.append({'event': 'verification', 'at': one['to'], 'features': features(one['commit'], one['branch']),
                      'commit': one['commit'], 'result': one['result'], 'branch': one['branch']})
    approved = set()
    for event in raw['events']:
        name, feature = event['event'], named(event['feature'])
        if name.split(' ')[0] in ('session', 'agent', 'turn', 'verification', 'checks', 'spec') and name != 'spec started' \
                or name == 'merge finished' and event['result'] != 'refused':
            continue
        approved.update([feature] if name == 'approval recorded' else ())
        own = {field: value for field, value in event.items() if field not in ('at', 'event', 'feature', 'worktree') and value is not None}
        found.append(dict(own, event=name, at=event['at'], features=[feature] if feature else []))
    for item in raw['features']:
        if item['approval'] and item['key'] not in approved:
            found.append({'event': 'approval recorded', 'at': item['approval']['at'], 'features': [item['key']],
                          'commit': item['approval']['commit']})
    return sorted((one for one in found if one['at'] is not None), key=lambda one: one['at'])


def waiting(raw):
    """[{kind (`approval`, `blocked`, `verification`), feature, title, since, source, branch, commit}]: what a person has to
    look at. A failed verification waits while it is the last one of a branch that is not in the main line yet, or of all."""
    named, paths, since, found = Named(raw['features']), moments(raw), {}, []
    for event in raw['events']:
        if event['event'] == 'feature transitioned':
            since[named(event['feature'])] = event['to'], event['at']
    titles = {item['key']: item['title'] or item['name'] or item['id'] for item in raw['features']}

    def add(kind, feature, at, source, branch=None, commit=None):
        found.append({'kind': kind, 'feature': feature, 'title': titles.get(feature), 'since': at,
                      'source': source if at is not None else None, 'branch': branch, 'commit': commit})
    for item in raw['features']:
        if item['status'] == 'spec_ready' and (not item['approval'] or item['approval'].get('stale')):  # with one, it only waits to begin
            add('approval', item['key'], paths[item['key']][-1]['from'], paths[item['key']][-1]['source'])
    for item in raw['features']:
        if item['status'] == 'blocked':
            to, at = since.get(item['key'], (None, None))
            add('blocked', item['key'], at if to == 'blocked' else None, 'log')
    last = {one['branch']: one for one in raw['verifications']['results']}
    for branch in raw['branches']:
        one = last.get(branch['name'])
        if one and one['result'] == 'fail' and (branch['name'] == raw['main'] or branch['commits'] != 0):
            add('verification', branch['feature'], one['to'], 'verifications', branch['name'], one['commit'])
    one = (raw['verifications']['results'] or [{'result': None}])[-1]
    if one['result'] == 'fail' and one['commit'] not in [said['commit'] for said in found]:  # its branch was changed, or is gone
        own = _branch_of(raw)(one['commit'], one['branch'])
        add('verification', own[0] if len(own) == 1 else None, one['to'], 'verifications', one['branch'], one['commit'])
    return found


def _days(commits, now):
    """How many commits each of the last 14 days has, up to today."""
    today, found = date.fromtimestamp(now), {}
    for commit in commits:
        if commit['at'] is not None and now - (DAYS + 1) * DAY < commit['at'] < now + DAY:  # not the odd clock of a commit
            day = date.fromtimestamp(commit['at'])
            found[day] = found.get(day, 0) + 1
    return [found.get(today - timedelta(days=ago), 0) for ago in range(DAYS - 1, -1, -1)]


def _verification(raw, now):
    said, features = raw['verifications'], _branch_of(raw)

    def told(one):
        own = features(one['commit'], one['branch'])
        return dict(one, feature=own[0] if len(own) == 1 else None)
    opened = [dict(told(one), seconds=max(0, now - one['from'])) for one in said['open']]
    return {'last': told(said['results'][-1]) if said['results'] else None,
            'running': [one for one in opened if one['alive']], 'interrupted': [one for one in opened if one['alive'] is False],
            'unknown': [one for one in opened if one['alive'] is None], 'queued': len(said['queued']) + len(said['merging'])}


def overview(raw, now=None):
    """A project in the first view: {stages (how many features in each, and `unknown`), blocked, verification {last, running,
    interrupted, unknown, queued}, commit (the last one), uncommitted, commits (of each of the last 14 days), working
    (sessions in a turn and sub-agents at work)}. None is for what is not known."""
    now = int(time.time()) if now is None else now
    stages = dict.fromkeys(STAGES + ('unknown',), 0)
    places = present(raw).values()
    for one in places:
        stages[one['stage'] or 'unknown'] += 1
    edited = [tree['uncommitted'] for tree in raw['worktrees'] if tree['there']]
    unread = any(one['code'] == 'history' for one in raw['problems'])
    last = raw['commits'][0] if raw['commits'] else None
    return {'stages': stages, 'blocked': sum(one['blocked'] for one in places), 'verification': _verification(raw, now),
            'commit': last and {'id': last['id'], 'at': last['at'], 'on': last['on'], 'text': last['text'].split('\n')[0]},
            'uncommitted': sum(edited) if raw['git'] and None not in edited else None,
            'commits': _days(raw['commits'], now) if raw['git'] and not unread else None,
            'working': sum(bool(one['working']) for one in swarm(raw, now=now))}
