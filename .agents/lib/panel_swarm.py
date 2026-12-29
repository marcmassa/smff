"""The sessions and the sub-agents of a project in one day, for the panel, from what `panel_read.read` gives.

The log joins a sub-agent to its session, and to a feature when its event names one (`log`) or when exactly one phase or review
was handed out in the 5 minutes before and no other took it (`deduced`). Without an end, it leaves with its session or after 12
hours. A session works while a turn of it is open: `working` is None when they are not recorded.
"""
from datetime import datetime, timedelta
import re
import time

DAYS = 14
LIMIT, HANDED = 12 * 3600, 5 * 60  # seconds that something without an end can last; that a hand-out waits for its agent
WORK = {'build': 'build', 'checks_failed': 'fix'}
ROLES = {**dict.fromkeys(('implementer', 'builder', 'developer', 'coder', 'programmer'), 'build'), **dict.fromkeys(('reviewer', 'review', 'auditor'), 'review'), 'architect': 'spec'}
WHOLE = {'worker': 'build', 'build': 'build'}  # of Codex and of OpenCode: a part of another role says nothing


class Named:
    """The key of the feature that a text of the log names: by its key, its identifier, its name, or both."""

    def __init__(self, features):
        self.keys, self.found = {item['key'] for item in features}, {}
        for item in features:
            for name in {item['id'], item['name'], '{}-{}'.format(item['id'], item['name'])} - {None}:
                self.found.setdefault(name, set()).add(item['key'])

    def __call__(self, name):
        """None for a name that two features share; the name itself when no feature that was read has it."""
        if name is None or name in self.keys:
            return name
        keys = self.found.get(name, {name})
        return next(iter(keys)) if len(keys) == 1 else None


def _does(role):
    """What a role says that its agent does, or None: by its last word, `code-reviewer`, or by the first of two, `reviewer-security`,
    when the second names nobody. A word inside another is none: `previewer`."""
    role = re.sub('(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])', '-', (role or '').split(':')[-1]).lower()
    words = [word for word in re.findall(r'[^\W\d_]+', role) if word not in ('agent', 'subagent')]
    if len(words) == 2 and words[0] != 'review' and words[1] not in ROLES and not words[1].endswith(('er', 'or')):
        words.pop()
    return WHOLE.get(role) or ROLES.get(words[-1] if words else None)


def bounds(day):
    """When a day of this machine, as `2026-12-21`, begins and ends."""
    first = datetime.strptime(day, '%Y-%m-%d')
    return first.timestamp(), (first + timedelta(days=1)).timestamp()


def _close(one, at, how):
    """The end of a sub-agent or a turn. One that lasts more than the limit was not seen to end."""
    if at - one['from'] > LIMIT and how != 'log':
        at, how = one['from'] + LIMIT, 'limit'
    one.update(to=at, ended=how)


class _Agents:
    def __init__(self, named):
        self.named, self.all, self.last, self.handed = named, [], {}, []
        self.open = {}  # session -> its agents since it last ended
        self.took, self.twice = {}, {}  # (feature, phase, work) -> the last agent that took it, and the event with which it asked again
        self.ends = {}  # (session, agent) -> an end before any start

    def take(self, event):
        name = event['event']
        if name in ('phase checked', 'review started'):
            self.hand(event)
        elif not event.get('session'):
            return
        elif name == 'session finished':
            self.leave(event['session'], event['at'])
        elif name.startswith('agent ') and event['id']:
            self.start(event) if name == 'agent started' else self.finish(event)

    def hand(self, event):
        work = 'review' if event['event'] == 'review started' else WORK.get(event['result'])
        feature = self.named(event['feature'])
        if work and feature:
            what = {'feature': feature, 'phase': event.get('phase'), 'work': work}
            taker = self.took.get(tuple(what.values()))
            if taker and not taker['ended'] and event['at'] - taker['from'] <= LIMIT:  # it asks for its own brief
                self.twice.setdefault(id(taker), id(event))
                return
            last = self.all[-1] if self.all else {'ended': True}
            if work == 'review' and not (last['ended'] or last['feature']) and event['at'] - last['from'] <= HANDED:
                return  # who has just started may be the one that asks for it: nobody is known to take it
            self.handed = [one for one in self.handed if one[1] != what] + [(event['at'], what)]

    def _joined(self, event):
        """The feature of a sub-agent that starts, and where that comes from."""
        self.handed = [one for one in self.handed if event['at'] - one[0] <= HANDED]
        feature = self.named(event['feature'])
        if feature:
            self.handed = [one for one in self.handed if one[1]['feature'] != feature]
            return {'feature': feature, 'phase': None, 'work': None, 'source': 'log'}
        waiting, self.handed = self.handed, []  # with two, this one may have taken any of them
        if len(waiting) == 1:
            return dict(waiting[0][1], source='deduced')
        return {'feature': None, 'phase': None, 'work': None, 'source': None}

    def start(self, event):
        key, at = (event['session'], event['id']), event['at']
        last = self.last.get(key)
        if last and not last['ended']:
            if at - last['from'] <= LIMIT:
                return
            _close(last, at, 'limit')
        one = self.last[key] = dict(self._joined(event), kind='agent', session=event['session'], id=event['id'], cli=event['agent'],
                                    type=event['type'], **{'from': at, 'to': None, 'ended': None})
        self.all.append(one)
        self.open.setdefault(event['session'], []).append(one)
        self.took[one['feature'], one['phase'], one['work']] = one
        if at - self.ends.pop(key, 0) <= HANDED:  # the clock went back while it worked
            self.finish(event)

    def finish(self, event):
        key = event['session'], event['id']
        if key in self.last:  # the last end counts, also after one that was only deduced
            _close(self.last[key], event['at'], 'log')
        else:
            self.ends[key] = event['at']

    def leave(self, session, at):
        for last in self.open.pop(session, ()):
            if not last['ended']:
                _close(last, at, 'session')


class _Sessions:
    def __init__(self, inner):
        self.inner, self.all, self.last, self.clis = inner, [], {}, set()

    def _open(self, event, started):
        """The session of an event: a new one when it has not begun or has ended."""
        last = self.last.get(event['session'])
        if last is None or last['to'] is not None:
            last = {'kind': 'session', 'session': event['session'], 'cli': event['agent'], 'from': event['at'], 'to': None,
                    'started': started, 'turns': [] if event['agent'] in self.clis else None, 'seen': event['at']}
            self.last[event['session']] = last
            self.all.append(last)
        last['seen'] = event['at']
        return last

    def take(self, event):
        name, at = event['event'], event['at']
        if event['session'] in self.inner:  # in Codex a sub-agent has turns of its own
            return
        if name == 'session started':
            self._open(event, True)
        elif name == 'turn started':
            self.clis.add(event['agent'])
            session = self._open(event, False)
            session['turns'] = session['turns'] or []
            if session['turns'] and not session['turns'][-1]['ended']:
                if at - session['turns'][-1]['from'] <= LIMIT:
                    return
                _close(session['turns'][-1], at, 'limit')
            session['turns'].append({'from': at, 'to': None, 'ended': None})
        elif event['session'] in self.last:
            session = self.last[event['session']]
            session['seen'] = at
            if name == 'turn finished' and session['turns']:
                _close(session['turns'][-1], at, 'log')
            elif name == 'session finished':
                if session['turns'] and not session['turns'][-1]['ended']:
                    _close(session['turns'][-1], at, 'session')
                session['to'] = at


def _late(one, now):
    if not one['ended'] and now - one['from'] >= LIMIT:
        _close(one, one['from'] + LIMIT, 'limit')
    return not one['ended']


def twice(raw):
    """The `id` of each event that hands out again what an agent had just taken: the agent asks for its brief."""
    agents = _Agents(Named(raw['features']))
    for event in raw['events']:
        agents.take(event)
    return set(agents.twice.values())


def worked(raw, now):
    """[(a sub-agent or a session, when it was last at work)] of all that the log holds. A sub-agent: {kind, session, id, cli, type,
    from, to, ended (`log`, `session`, `limit`), working, feature, source, phase, work (`build`, `fix`, `review`, `spec`: as it was handed out,
    or by its role)}. A session: {kind, session, cli, from, to, started (whether that is recorded), working, turns [[from, to, ended]] or None}."""
    told = [event for event in raw['events'] if event['at'] <= now]
    agents = _Agents(Named(raw['features']))
    sessions = _Sessions({event['id'] for event in told if event['event'] == 'agent started' and event['id']})
    for event in told:
        name = event['event']
        agents.take(event)
        if event.get('session') and not name.startswith('agent '):
            sessions.take(event)
        elif event.get('id') and event.get('session') in sessions.last:
            sessions.last[event['session']]['seen'] = event['at']
    found, early = [], {item['key'] for item in raw['features'] if item['status'] == 'pending'}
    for one in agents.all:
        does = one['work'] or _does(one['type'])  # who designs also reviews, once there is a spec
        one.update(working=_late(one, now), work=None if does == 'spec' and one['feature'] not in early else does)
        found.append((one, now if one['working'] else one['to']))
    for one in sessions.all:
        turns, seen = one['turns'], one.pop('seen')
        one['working'] = None if turns is None else bool(turns) and _late(turns[-1], now) and one['to'] is None
        last = one['to'] or (now if one['working'] else max([seen] + [turn['to'] for turn in turns or ()]))
        one['turns'] = turns and [[turn['from'], turn['to'], turn['ended']] for turn in turns]
        found.append((one, last))
    return found


def _within(all_, day, now):
    begins, ends = bounds(day or time.strftime('%Y-%m-%d', time.localtime(now)))
    return sorted((one for one, last in all_ if one['from'] < ends and last >= begins),
                  key=lambda one: (one['from'], one['kind'] == 'agent'))


def swarm(raw, day=None, now=None):
    """What was at work in a day, today by default, from the first to start: each one as `worked` gives it."""
    now = int(time.time()) if now is None else now
    return _within(worked(raw, now), day, now)


def settle(raws, given):
    """Gives each one a `home`: the project of its feature, when only one has it and the features of its own could be read; else the
    one whose log has it. `given` is {project: [each one]}; of two folders that share a log, only the first keeps what it tells."""
    logs, owners, unread = set(), {}, {root for root, raw in raws.items() if any(one['code'] == 'features' for one in raw['problems'])}
    for root, raw in raws.items():
        if raw['log'] in logs and raw['git']:  # without a history of its own, it has only its own lines
            given[root] = []
        logs.update({raw['log']} - {None})
        for item in raw['features']:
            owners.setdefault(item['key'], set()).add(root)
    for root, all_ in given.items():
        for one in all_:
            there = owners.get(one.get('feature'), {root})
            one['home'] = next(iter(there)) if len(there) == 1 and root not in unread else root
    return given


def daily(raws, day=None, now=None):
    """{project: {agents: what its log tells of a day, each with its `home`, days: how many of that home were at work in each of
    the last 14 days, up to today, or None before its log had any}}, of {project: what `read` gives}."""
    now = int(time.time()) if now is None else now
    told = {root: worked(raw, now) for root, raw in raws.items()}
    kept = settle(raws, {root: [one for one, _ in all_] for root, all_ in told.items()})
    today = datetime.fromtimestamp(now)
    edges = [bounds((today - timedelta(days=ago)).strftime('%Y-%m-%d')) for ago in range(DAYS - 1, -1, -1)]
    found = {}
    for root, raw in raws.items():
        first = next((event['at'] for event in raw['events'] if event.get('session')), float('inf'))
        found[root] = {'agents': [], 'days': [0 if first < ends else None for _, ends in edges]}
    for root in raws:
        if kept[root]:
            found[root]['agents'] = _within(told[root], day, now)
            for one, last in told[root]:
                days = found[one['home']]['days']
                for number, (begins, ends) in enumerate(edges):
                    if one['from'] < ends and last >= begins:
                        days[number] = (days[number] or 0) + 1
    return found
