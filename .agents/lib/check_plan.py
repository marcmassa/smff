"""The plan of a run of checks: what goes first, what goes together and what does not run. Standard library only.

Module `pace`, for a project with `"check_plan": {"enabled": true}`. Everything here is a decision: it reads no clock
and no file, and starts no process. A run asks for its plan and then, each time that something changes, for the next step:

  plan = check_plan.plan(checks, times, cores, memory, run='delivery', discovered=found)   # ValueError: refused
  step = check_plan.step(plan, running, ended)     # what to start now, and what will not run and why
  check_plan.passed(plan, ended)                   # at the end, whether the run passed

`running` has the names of the checks that run now, and `ended` says how each of the others ended: PASSED, FAILED or
NOT_RUN. The caller writes NOT_RUN for each check that a step says will not run. The run is over when `ended` has every
check of the plan; until then a step with nothing running always starts a check or leaves one out.
"""
import collections

from check_inputs import paths_of
from check_run import one_part
from quality import stages_of

PASSED, FAILED, NOT_RUN = 'passed', 'failed', 'not run'
RUNS = {'phase': 'the end of a phase', 'delivery': 'the delivery', 'full': 'the full verification'}
DISCOVERED = object()  # the resource that keeps the checks SMFF discovers one at a time; no project can name it

Plan = collections.namedtuple('Plan', 'items cores memory')  # the items in the order they start, and the two limits
# `check` is what to give to `check_run.run_check`: a part has its own id and its command complete. `seconds` is None
# when no time is known; `memory` is in MiB.
Item = collections.namedtuple('Item', 'name check heavy required cores memory uses needs seconds')
Step = collections.namedtuple('Step', 'start not_run')  # items, and NotRun
NotRun = collections.namedtuple('NotRun', 'item line')  # `line`: what to print of it


def _whole(least, most):
    return lambda value: type(value) is int and least <= value <= most


def _name(value):
    return isinstance(value, str) and bool(value.strip())


def _names(value):
    return isinstance(value, list) and all(map(_name, value))


def _command(value):
    return isinstance(value, list) and bool(value) and all(isinstance(part, str) for part in value)


KINDS = (('command', _command, 'a nonempty array of strings'),
         ('required', lambda value: isinstance(value, bool), 'true or false'),
         ('cache', lambda value: isinstance(value, bool), 'true or false'),
         ('timeout_seconds', lambda value: type(value) in (int, float) and value > 0, 'a number of seconds over 0'),
         ('heavy', lambda value: isinstance(value, bool), 'true or false'),
         ('cores', _whole(1, 64), 'a whole number from 1 to 64'),
         ('parts', _whole(2, 16), 'a whole number from 2 to 16'),
         ('uses', _names, 'an array of names'),
         ('needs', _names, 'an array of check ids'),
         ('group', _name, 'a name'))


def is_heavy(check):
    return check['heavy'] if 'heavy' in check else bool(check.get('stack')) or set(stages_of(check)) == {'full'}


def in_run(check, run):
    """Whether a check is part of a run. The end of a phase also has the light checks of `delivery` with `paths`."""
    stages = stages_of(check)
    if run == 'phase':
        return 'phase' in stages or 'delivery' in stages and bool(paths_of(check)) and not is_heavy(check)
    return 'delivery' in stages or run == 'full' and 'full' in stages


def names_of(check):
    """The names a check runs under: its id, or one for each part."""
    parts = check.get('parts')
    return ['{} {}/{}'.format(check['id'], part, parts) for part in range(1, parts + 1)] if parts else [check['id']]


def _own_problem(check):
    """What is wrong with a check by itself, or None."""
    for member, valid, kind in KINDS:
        if (member in check or member == 'command') and not valid(check.get(member)):
            return '`{}` must be {}'.format(member, kind)
    if 'parts' in check and not any('{part}' in part for part in check['command']):
        return 'it has `parts`, and its command has no {part}'
    if any('{file}' in part for part in check['command']) and set(stages_of(check)) != {'edit'}:
        return 'its command has {file}, which is only for a check whose `when` is `edit` alone'
    paths_of(check)
    return None


def _need_problem(check, declared):
    """What is wrong with the `needs` of a check, circles aside, or None."""
    for need in check.get('needs', ()):
        if need not in declared:
            return 'it needs {}, which `quality_checks` does not declare'.format(need)
        if is_heavy(declared[need]) and not is_heavy(check):
            return 'it is light and needs {}, which is heavy and runs later'.format(need)
        for run, words in RUNS.items():
            if in_run(check, run) and not in_run(declared[need], run):
                return 'it needs {}, which is not part of {}{}'.format(
                    need, words, ', where the light checks of `delivery` with `paths` also run' if run == 'phase' else '')
    return None


def _circle(checks):
    """The ids of a circle of `needs`, the first one again at the end; None when there is none."""
    left = {check['id']: check.get('needs', ()) for check in checks}
    free = True
    while free:
        free = [name for name, needs in left.items() if not any(need in left for need in needs)]
        for name in free:
            del left[name]
    if not left:
        return None
    path = [next(iter(left))]
    while path[-1] not in path[:-1]:  # each one left needs another one left
        path.append(next(need for need in left[path[-1]] if need in left))
    return path[path.index(path[-1]):]


def validate(checks):
    """ValueError `<check>: <reason>` for declared checks that cannot work as a plan, whatever run they are for."""
    declared = {}
    for place, check in enumerate(checks, 1):
        if not isinstance(check, dict) or not _name(check.get('id')):
            raise ValueError('check number {}: it must be an object with an `id`'.format(place))
        if check['id'] in declared:
            raise ValueError('{}: another check has the same id'.format(check['id']))
        declared[check['id']] = check
    for check in checks:
        problem = _own_problem(check)
        if not problem and 'parts' in check:
            taken = [name for name in names_of(check) if name in declared]
            problem = 'its part {} has the id of another check'.format(taken[0]) if taken else None
        if problem:
            raise ValueError('{}: {}'.format(check['id'], problem))
    for check in checks:
        problem = _need_problem(check, declared)
        if problem:
            raise ValueError('{}: {}'.format(check['id'], problem))
    circle = _circle(checks)
    if circle:
        raise ValueError('{}: its `needs` form a circle: {}'.format(circle[0], ' -> '.join(circle)))


def _of_group(checks, chosen, group, run):
    """Those of `chosen` that say `group`, and all that they need."""
    if not any(check.get('group') == group for check in checks):
        raise ValueError('group {}: no check says it'.format(group))
    needs = {check['id']: check.get('needs', ()) for check in chosen}
    pending = [check['id'] for check in chosen if check.get('group') == group]
    if not pending:
        raise ValueError('group {}: none of its checks is part of {}'.format(group, RUNS[run]))
    wanted = set()
    while pending:
        name = pending.pop()
        if name not in wanted:
            wanted.add(name)
            pending.extend(needs[name])
    return [check for check in chosen if check['id'] in wanted]


def _known(times, name, member):
    """A number above zero that was recorded for a check, else None: a broken record only loses it."""
    entry = times.get(name) if isinstance(times, dict) else None
    value = entry.get(member) if isinstance(entry, dict) else None
    return value if type(value) in (int, float) and 0 < value < float('inf') else None


def plan(checks, times, cores, memory, run='delivery', group=None, discovered=()):
    """The Plan of a run, or ValueError `<check>: <reason>`.

    `checks`: all the declared ones, with their `parts`; `run`: which of RUNS it is; `group`: only its checks and what
    they need. `discovered`: the checks SMFF finds by itself, which no group has. `times`: {name: {"seconds": of the last
    time it ran, "mib": the most memory it took}}. `cores` and `memory` (MiB): the limits of the run.
    """
    validate(checks)
    chosen = [check for check in checks if in_run(check, run)]
    if group is not None:
        chosen, discovered = _of_group(checks, chosen, group, run), ()
    taken = {name for check in checks for name in [check['id']] + names_of(check)}
    items = []

    def add(name, check, heavy, uses, needs):
        items.append(Item(name, check, heavy, check.get('required', True), check.get('cores', 1),
                          _known(times, name, 'mib') or memory / 4, uses, needs, _known(times, name, 'seconds')))
    for check in discovered:
        if check['id'] in taken:
            raise ValueError('{}: SMFF discovers a check with the same id'.format(check['id']))
        taken.add(check['id'])
        add(check['id'], check, False, (DISCOVERED,), ())
    names = {check['id']: names_of(check) for check in chosen}
    for check in chosen:
        needs = tuple(name for need in check.get('needs', ()) for name in names[need])
        for part, name in enumerate(names[check['id']], 1):
            one = dict(one_part(check, part, len(names[check['id']])), id=name)
            add(name, one, is_heavy(check), tuple(check.get('uses', ())), needs)
    items.sort(key=lambda item: (item.heavy, -(item.seconds or 0)))  # stable: those without a time as declared
    return Plan(tuple(items), cores, memory)


def _fits(plan, item, active):
    """Whether `item` can run beside `active`. One that needs more than a limit fits only when nothing runs."""
    together = active + [item]
    if not active:
        return True
    if any(set(item.uses) & set(one.uses) for one in active):
        return False
    return sum(one.cores for one in together) <= plan.cores and sum(one.memory for one in together) <= plan.memory


def _leave_out(items, ended, not_run):
    """Add to `ended` and `not_run` the items whose needs did not pass, and those that need them in turn."""
    before = None
    while before != len(not_run):
        before = len(not_run)
        for item in items:
            failed = [need for need in item.needs if ended.get(need, PASSED) != PASSED]
            if item.name not in ended and failed:
                ended[item.name] = NOT_RUN
                not_run.append(NotRun(item, '[{}] {} ({}): not run, it needs {}'.format(
                    *(('FAIL', item.name, 'required') if item.required else ('SKIP', item.name, 'optional')), failed[0])))


def step(plan, running, ended):
    """The Step to take now: the items to start, the longest first, and those that will not run.

    `running`: names; `ended`: {name: PASSED, FAILED or NOT_RUN}. It changes neither."""
    ended, not_run = dict(ended), []
    stage = [item for item in plan.items if not item.heavy]
    _leave_out(stage, ended, not_run)
    if all(item.name in ended for item in stage):
        light, stage = stage, [item for item in plan.items if item.heavy]
        if passed(plan._replace(items=light), ended):
            _leave_out(stage, ended, not_run)
        else:
            for item in stage:
                if item.name not in ended:
                    ended[item.name] = NOT_RUN
                    not_run.append(NotRun(item, '[SKIP] {}: not run, the light stage failed'.format(item.name)))
    active, start = [item for item in plan.items if item.name in running], []
    for item in stage:
        if (item.name not in running and item.name not in ended and _fits(plan, item, active)
                and all(ended.get(need) == PASSED for need in item.needs)):
            start.append(item)
            active.append(item)
    return Step(start, not_run)


def passed(plan, ended):
    """Whether every required check of the plan passed. One that nobody recorded did not."""
    return all(ended.get(item.name) == PASSED for item in plan.items if item.required)
