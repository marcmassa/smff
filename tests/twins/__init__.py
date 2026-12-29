"""FEAT-023 R3. Compare a command in two languages, or replay its cases against kept Python answers."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile

from . import machine, observe, projects, rules
from .observe import Failure

KINDS = {'normal', 'broken', 'hostile'}
OPTIONS = {'name', 'kind', 'project', 'args', 'stdin', 'normalize', 'accept', 'expected_exit', 'LC_ALL', 'TZ', 'umask', 'decides', 'may_unsee', 'writes', 'env'}


def read(path):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise Failure(f'{path}: duplicate key {key!r}')
            obj[key] = value
        return obj
    return json.loads(Path(path).read_bytes(), object_pairs_hook=unique)


def validate(plan):
    """Check the whole command list before running the first case."""
    if (not isinstance(plan, dict) or set(plan) != {'command', 'cases', 'git'}
            or not rules.text(plan['command']) or type(plan['git']) is not bool):
        raise Failure('expected one command, git (true or false) and cases')
    if not isinstance(plan['cases'], list):
        raise Failure('cases must be a list')
    names, kinds = set(), set()
    for case in plan['cases']:
        if not isinstance(case, dict) or set(case) - OPTIONS:
            raise Failure(f'invalid case in {plan["command"]}')
        name = case.get('name')
        if not rules.text(name) or name in names:
            raise Failure(f'missing or duplicate case name {name!r}')
        names.add(name)
        kind, project = case.get('kind'), case.get('project')
        if not rules.text(kind) or kind not in KINDS or not rules.text(project) or project not in projects.PROJECTS:
            raise Failure(f'{name}: invalid kind or project')
        kinds.add(kind)
        args = case.get('args', [])
        if (not isinstance(args, list) or not all(isinstance(arg, str) and '\0' not in arg for arg in args)
                or not isinstance(case.get('stdin', ''), str)):
            raise Failure(f'{name}: invalid args or stdin')
        for key in ('LC_ALL', 'TZ'):
            if key in case and (not rules.text(case[key]) or '\0' in case[key]):
                raise Failure(f'{name}: invalid {key}')
        mask = case.get('umask', '022')
        if not isinstance(mask, str) or not re.fullmatch('0?[0-7]{3}', mask):
            raise Failure(f'{name}: expected an octal umask')
        if 'expected_exit' in case:
            given = case['expected_exit']
            if (not isinstance(given, dict) or set(given) != {'code', 'reason'} or type(given['code']) is not int
                    or not 0 <= given['code'] <= 255 or not rules.text(given['reason'])):
                raise Failure(f'{name}: expected_exit needs an exit code and a reason')
        try:
            observe.overrides(case)
            rules.validate(case)
        except Failure as error:
            raise Failure(f'{name}: {error}') from error
    if any({'decides', 'may_unsee', 'writes'} & case.keys() for case in plan['cases']):
        import unseen
        unseen.validate(plan['cases'])
    if KINDS - kinds:
        raise Failure(f'{plan["command"]}: missing cases: {", ".join(sorted(KINDS - kinds))}')
    if plan['git'] and not any(case['project'] == 'runs' for case in plan['cases']):
        raise Failure(f'{plan["command"]}: a command that asks Git needs a runs project')


def encode(value):
    return json.dumps(value, sort_keys=True, indent=2) + '\n'


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def strings(fields):
    # Round-trip even invalid UTF-8 bytes through ASCII JSON, without newline conversion.
    return {key: value.decode('utf-8', 'surrogateescape') if isinstance(value, bytes) else value
            for key, value in fields.items()}


def answer(world, initial, command, case, timeout, holder):
    if strings(observe.snapshot(world)) != initial:
        raise Failure('copy differs from seed before command')
    argv = [str(world / 'project') if arg == '{project}' else arg for arg in (*command, *case.get('args', []))]
    data = case.get('stdin', '').encode('utf-8', 'surrogateescape')
    with machine.held(world, case['project'], holder):
        pid, code, out, err = observe.run(world, argv, data, timeout, case=case)
    fields = observe.snapshot(world)
    fields.update(exit=code, stdout=out, stderr=err)
    rules.normalize(fields, case.get('normalize', []), world, pid)
    return strings(fields)


def compare(expected, actual, accepted=(), sides='python / rust'):
    """An exception is one observed pair, never permission to ignore a channel."""
    different = {key for key in expected.keys() | actual.keys() if expected.get(key) != actual.get(key)}
    for rule in accepted:
        key = rule['field']
        if key not in different:
            raise Failure(f'stale accepted difference for {key!r}: {rule["reason"]}')
        if (expected.get(key), actual.get(key)) != (rule['python'], rule['rust']):
            raise Failure(f'accepted difference changed for {key!r}: {rule["reason"]}')
        different.remove(key)
    if different:
        lines = []
        for key in sorted(different)[:10]:
            left, right = expected.get(key), actual.get(key)
            if isinstance(left, str) and isinstance(right, str):
                first = next((i for i, pair in enumerate(zip(left, right)) if pair[0] != pair[1]), min(len(left), len(right)))
                start = max(0, first - 30)
                left, right = left[start:first+60], right[start:first+60]
            elif isinstance(left, str):
                left = left[:90]
            elif isinstance(right, str):
                right = right[:90]
            lines.append(f'{key!r}: {left!r} / {right!r}')
        raise Failure(f'{len(different)} differences ({sides})\n' + '\n'.join(lines))


def saved(path, plan):
    book = read(path)
    if not isinstance(book, dict) or book.get('list') != digest(plan) or book.get('command') != plan['command']:
        raise Failure(f'{path}: stale answers for this command or list')
    cases = book.get('cases')
    if not isinstance(cases, dict) or cases.keys() != {case['name'] for case in plan['cases']}:
        raise Failure(f'{path}: missing or extra answers')
    return cases


def restore(entry, initial):
    if not isinstance(entry, dict) or entry.get('seed') != digest(initial):
        raise Failure('stale project or home in kept answer')
    changes = entry.get('changes')
    if not isinstance(changes, dict) or not {'exit', 'stdout', 'stderr'} <= changes.keys():
        raise Failure('incomplete kept answer')
    result = initial.copy()
    for key, value in changes.items():
        if value is None and key in initial:
            del result[key]
        elif type(value) in (str, int):
            result[key] = value
        else:
            raise Failure(f'invalid kept field {key!r}')
    return result


def check(plan, *, python=None, rust, mode='compare', answers=None, timeout=5):
    """Commands are argv prefixes. Only record writes, once the entire list agrees."""
    validate(plan)
    if mode not in ('compare', 'record', 'verify', 'replay') or not 0 < timeout or not math.isfinite(timeout):
        raise Failure('invalid mode or timeout')
    if (mode == 'compare') != (answers is None):
        raise Failure('give an answers path only for record, verify or replay')
    if not rust or isinstance(rust, str) or (mode != 'replay' and (not python or isinstance(python, str))):
        raise Failure('give the command argv for each language')
    if mode == 'replay' and python is not None:
        raise Failure('replay takes only the Rust command')
    kept = saved(answers, plan) if mode in ('verify', 'replay') else {}
    records = {}
    for case in plan['cases']:
        if mode != 'record' and projects.lacks(case['project']):
            continue
        name, side = case['name'], 'setup'
        try:
            with tempfile.TemporaryDirectory(prefix='twins ') as folder:
                root = Path(folder).resolve()
                seed, left, right = root / 'seed', root / 'one', root / 'two'
                projects.prepare(seed, case['project'], plan['command'])
                initial = strings(observe.snapshot(seed))
                if kept:
                    old = restore(kept[name], initial)
                observe.copy(seed, right)
                if mode == 'replay':
                    expected = old
                else:
                    observe.copy(seed, left)
                    side = 'python'
                    expected = answer(left, initial, python, case, timeout, 'rust')
                    if mode == 'verify':
                        compare(old, expected, sides='kept / python')
                    if mode == 'record':
                        changes = {key: expected.get(key) for key in initial.keys() | expected.keys()
                                   if initial.get(key) != expected.get(key)}
                        records[name] = dict(seed=digest(initial), changes=changes)
                side = 'rust'
                actual = answer(right, initial, rust, case, timeout, 'python')
                side = 'comparison'
                compare(expected, actual, case.get('accept', []))
                if case['kind'] == 'normal' or 'expected_exit' in case:
                    code = case.get('expected_exit', {}).get('code', 0)
                    if expected['exit'] != code or actual['exit'] != code:
                        raise Failure(f'expected exit {code}, got python {expected["exit"]} / rust {actual["exit"]}')
        except (Failure, OSError) as error:
            raise Failure(f'{plan["command"]} / {name} / {side}: {error}') from error
    if mode == 'record':
        path = Path(answers)
        book = dict(command=plan['command'], list=digest(plan), cases=records)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            try:
                tmp.write(encode(book).encode())
                tmp.close()
                os.replace(tmp.name, path)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
