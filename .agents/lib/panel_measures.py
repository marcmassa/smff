"""The measures of a project for the panel, from what `panel_read.read` gives.

Each one names its record and since when there is one. Its `value` is None when no record gives it, never a zero, and
`rows` are the data of its chart and of its table. The time of several is their median.
"""
from collections import Counter
from datetime import date
from statistics import median
import time

from panel_model import brought, moments, present, timeline
from panel_swarm import Named, twice, worked

SLOWEST = 10


def _measure(name, record, since, value, rows=()):
    known = value is not None
    return {'id': name, 'record': record, 'since': since if known else None, 'value': value, 'rows': list(rows) if known else []}


def _middle(rows):
    times = [row['seconds'] for row in rows if row['seconds'] is not None]
    return round(median(times)) if times else None


def _first(times):
    return min((at for at in times if at is not None), default=None)


def _lead(raw, merges, since):
    firsts, rows, unknown = {merge['commit']: merge['first'] for merge in raw['merges']}, [], 0
    for merge in merges:
        if merge['closes']:  # one of its spec, or of a part, takes nothing to the main line
            first = firsts[merge['commit']]
            if first is None or first > merge['at'] or merge.get('source'):
                unknown += 1
            else:
                rows.append({'features': merge['features'], 'commit': merge['commit'], 'at': merge['at'], 'seconds': merge['at'] - first})
    return _measure('lead', 'git', since, {'seconds': _middle(rows), 'merges': len(rows), 'unknown': unknown} if rows else None, rows)


def _approval(raw, named, since):
    ready, rows = {}, []
    for event in raw['events']:
        key = named(event['feature'])
        if key is None:
            continue  # two lines of no feature say nothing of each other
        if event['event'] == 'feature transitioned':
            ready.pop(key, None)
            if event['to'] == 'spec_ready':
                ready[key] = event['at']
        elif event['event'] == 'approval recorded' and key in ready:
            rows.append({'feature': key, 'at': event['at'], 'seconds': event['at'] - ready.pop(key)})
    return _measure('approval', 'log', since, {'seconds': _middle(rows), 'approvals': len(rows)} if rows else None, rows)


def _rounds(raw, named, since):
    recorded, repeated, again = Counter(), Counter(), twice(raw)
    for event in raw['events']:
        key = named(event['feature'])
        if key:
            recorded[key] += event['event'] == 'review recorded'
            repeated[key] += event['event'] == 'phase checked' and event['result'] == 'checks_failed' and id(event) not in again
    seen = {named(event['feature']) for event in raw['events'] if event['event'] in ('review recorded', 'phase checked')} - {None}
    rows = [{'feature': key, 'rounds': recorded[key], 'repeated': repeated[key]} for key in sorted(seen)]
    return _measure('rounds', 'log', since, {'rounds': sum(row['rounds'] for row in rows), 'repeated': sum(
        row['repeated'] for row in rows), 'features': len(rows)} if rows else None, rows)


def _verification(raw):
    results, first, merges, unknown = raw['verifications']['results'], {}, brought(raw), 0
    rows = [{'commit': one['commit'], 'branch': one['branch'], 'result': one['result'], 'at': one['to'], 'seconds':
             one['to'] - one['from'] if None not in (one['from'], one['to']) and one['to'] >= one['from'] else None} for one in results]
    for row in rows:
        merge = merges.get(row['commit'])  # a branch that was merged is still one, whatever its name
        if merge:
            row['branch'] = merge['branch']
        if merge or row['branch'] not in (None, raw['main']):
            first.setdefault(merge['commit'] if merge else row['branch'], row['result'])
        unknown += not merge and row['branch'] is None
    said = Counter(row['result'] for row in rows)
    return _measure('verification', 'verifications', _first([one['from'] for one in results] + [one['to'] for one in results]), {
        'seconds': _middle(rows), 'first': list(first.values()).count('pass'), 'branches': len(first), 'passed': said['pass'],
        'failed': said['fail'], 'unknown': unknown} if rows else None, rows)


def _merges(merges, since):
    kinds = Counter(merge['kind'] for merge in merges)
    kinds['deduced'] = sum('source' in merge for merge in merges)
    return _measure('merges', 'git', since, {kind: kinds[kind] for kind in ('feature', 'amendment', 'fix', 'other', 'deduced')} if merges else None, [
        {'commit': merge['commit'], 'at': merge['at'], 'kind': merge['kind'], 'features': merge['features']} for merge in merges])


def _rhythm(raw, since):
    hours = Counter(time.localtime(commit['at']).tm_hour for commit in raw['commits'] if commit['at'] is not None)
    return _measure('rhythm', 'git', since, {'commits': sum(hours.values())} if hours else None,
                    [{'hour': hour, 'commits': hours[hour]} for hour in range(24)])


def _agents(raw, now, since):
    found = [one for one, _ in worked(raw, now) if one['kind'] == 'agent']
    days, kinds, spent, turns = Counter(), Counter(), Counter(), []
    for one in found:
        end = now if one['to'] is None else one['to']
        days[date.fromtimestamp(one['from']).isoformat()] += 1
        kinds[one['type'] or 'unknown'] += 1
        spent[one['type'] or 'unknown'] += end - one['from'] if one['ended'] in ('log', 'session') else 0
        turns += [(one['from'], 1), (max(end, one['from'] + 1), -1)]
    most = now_ = 0
    for _, change in sorted(turns):  # one that ends in the second in which another starts leaves first
        now_ += change
        most = max(most, now_)
    return _measure('agents', 'log', since, {'agents': len(found), 'most': most, 'unended': sum(
        one['ended'] not in ('log', 'session') for one in found)} if found else None,
        [{'day': day, 'agents': days[day]} for day in sorted(days)] +
        [{'type': kind, 'agents': count, 'seconds': spent[kind]} for kind, count in kinds.most_common()])


def _test_time(raw, since):
    last, rows = {}, []
    for run in raw['tests']:
        if run['suite'] and run['seconds'] is not None:
            last[run['suite']] = run
            rows.append({field: run[field] for field in ('suite', 'at', 'seconds', 'tests', 'failed', 'skipped')})
    slow = sorted(((seconds, suite, test) for suite, run in last.items() for test, seconds in run['slowest'] or ()),
                  key=lambda one: (-one[0], one[1:]))[:SLOWEST]
    return _measure('test_time', 'log', since, {
        'seconds': round(sum(run['seconds'] for run in last.values()), 3), 'suites': len(last),
        'slowest': round(sum(seconds for seconds, _, _ in slow), 3)} if rows else None,
        rows + [{'suite': suite, 'test': test, 'seconds': seconds} for seconds, suite, test in slow])


def _unstable(raw, since):
    """Two runs compare only when they ran the same tests of the same code: the same tree, and as many tests and skipped."""
    groups, rows, compared = {}, {}, 0
    for run in raw['tests']:
        if run['suite'] and run['tree'] and None not in (run['tests'], run['failed'], run['skipped'], run['failures']):
            groups.setdefault((run['suite'], run['tree'], run['tests'], run['skipped']), []).append(run)
    for (suite, *_), runs in groups.items():
        compared += len(runs) > 1
        for test in sorted({test for run in runs for test in run['failures']}):
            failed = [run['at'] for run in runs if test in run['failures']]
            passed = sum(test not in run['failures'] and run['failed'] <= len(run['failures']) for run in runs)  # all are named
            if passed:
                row = rows.setdefault((suite, test), {'suite': suite, 'test': test, 'failed': 0, 'passed': 0, 'at': 0})
                row.update(failed=row['failed'] + len(failed), passed=row['passed'] + passed, at=max(row['at'], *failed))
    return _measure('unstable', 'log', since, {'tests': len(rows), 'compared': compared} if compared else None,
                    sorted(rows.values(), key=lambda row: (-row['failed'], row['suite'], row['test'])))


def _requirements(raw, closed):
    rows = [{'feature': item['key'], 'all': len(item['requirements']), 'tested': None if item['tested'] is None else len(item['tested']),
             'missing': [number for number in item['requirements'] if item['tested'] is not None and number not in item['tested']]}
            for item in raw['features'] if item['key'] in closed and item['requirements']]
    return _measure('requirements', 'specs', None, {
        'tested': sum(row['tested'] or 0 for row in rows), 'all': sum(row['all'] for row in rows),
        'unread': sum(row['tested'] is None for row in rows)} if rows else None, rows)


def _escaped(raw, merges, closed, since):
    first = _first(one['from'] for key, path in moments(raw).items() if key in closed for one in path if one['stage'] == 'main')
    rows = [{'commit': merge['commit'], 'at': merge['at'], 'features': merge['features']} for merge in merges
            if merge['kind'] == 'fix' and first is not None and merge['at'] > first]
    return _measure('escaped', 'git', since, {'fixes': len(rows), 'features': len(closed)} if merges and first is not None else None, rows)


def _faults(raw, since):
    runs = [{'at': event['at'], 'caught': event['caught'], 'all': event['caught'] + event['missed']} for event in raw['events']
            if event['event'] == 'faults finished' and None not in (event['caught'], event['missed'])]
    return _measure('faults', 'log', since, {'caught': runs[-1]['caught'], 'all': runs[-1]['all']} if runs else None,
                    [run for run in runs if run['all']])


def measures(raw, now=None):
    """[{id, record (`git`, `log`, `verifications`, `specs`), since, value, rows}], in the order of the table of the design."""
    now = int(time.time()) if now is None else now
    named, merges = Named(raw['features']), [one for one in timeline(raw) if one['event'] == 'merge']
    closed = {key for key, one in present(raw).items() if one['stage'] == 'main'}
    git, log = _first(commit['at'] for commit in raw['commits']), _first(event['at'] for event in raw['events'])
    if git is None:
        git = _first(merge['at'] for merge in merges)
    tests = _first(run['at'] for run in raw['tests'])
    return [_lead(raw, merges, git), _approval(raw, named, log), _rounds(raw, named, log), _verification(raw), _merges(merges, git),
            _rhythm(raw, git), _agents(raw, now, log), _test_time(raw, tests), _unstable(raw, tests), _requirements(raw, closed),
            _escaped(raw, merges, closed, git), _faults(raw, log)]


def of(root, raw):
    """The measures, and the tests that failed in the last run of each suite. Folders with one `log` are of one repository."""
    last = {run['suite']: run for run in raw['tests'] if run['suite']}
    return {'root': root, 'log': raw['log'] if raw['git'] else root, 'measures': measures(raw), 'failing': [
        {'suite': suite, 'test': test} for suite, run in last.items() for test in run['failures'] or ()]}


DATA = {'/measures': ('projects', lambda projects: projects.apart(of))}  # as those of panel.py
