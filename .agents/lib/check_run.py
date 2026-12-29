"""One check, run. It prints nothing: what there is to say of it is returned. Standard library only.

`run_check` does it all. Its three steps are apart for the planner (`check_pace.py`), which runs several at once: only
`execute` may be in a thread; `prepare` and `finish` read and write the stacks and the results that a run shares.
"""
import collections
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

import check_resources
import optional
from check_inputs import base_of, changed_since

# `passed`: whether the run can go on: also true for an optional check that failed. `lines`: what to print, without line
# ends. `seconds`: what its command took, 0 when it was not run. `succeeded`: whether the check itself passed.
Result = collections.namedtuple('Result', 'passed lines seconds succeeded')
# A check whose command has to run: `lines` go before its result; `digest` and `base` are what to remember if it passes.
Ready = collections.namedtuple('Ready', 'check command env lines digest selector base')
# A command that ended: `log` is open, for `finish`; `note` goes after its output.
Ran = collections.namedtuple('Ran', 'code seconds log note')
BASE = '#base'  # after the id of a check, in the results that are kept: where the work was when it last passed


def one_part(check, part=1, parts=1):
    """One part of a check that has `parts`, with its command complete: without a plan, the only one."""
    if 'parts' not in check or not isinstance(check.get('command'), list):
        return check
    command = [piece.replace('{parts}', str(parts)).replace('{part}', str(part)) if isinstance(piece, str) else piece
               for piece in check['command']]
    return dict({member: value for member, value in check.items() if member != 'parts'}, command=command)


def forget(cache, identifier):
    """An earlier pass of a check counts no more."""
    for name in (identifier, identifier + BASE):
        cache.pop(name, None)


def environment(root):
    """The environment checks run in: the project's `.venv`, when it has one, comes first on PATH."""
    env = dict(os.environ)
    if (Path(root) / 'Cargo.toml').is_file():
        # Bound both the compiler and libtest. Explicit CI/project settings take priority.
        env.setdefault('CARGO_BUILD_JOBS', '2')
        env.setdefault('RUST_TEST_THREADS', '2')
    scripts = Path(root) / '.venv' / 'bin'
    if scripts.is_dir():
        env['PATH'] = str(scripts) + os.pathsep + env.get('PATH', '')
        env['VIRTUAL_ENV'] = str(scripts.parent)
    return env


def keep_output(folder, identifier, log, suffix):
    """Keep the whole output of a failed check in `folder/<id>.log`; (kept, the line that says where or why not)."""
    path = Path(folder) / (re.sub(r'[^A-Za-z0-9._-]', '_', identifier) + '.log')
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        log.seek(0)
        with path.open('wb') as whole:
            shutil.copyfileobj(log, whole)
            whole.write(suffix.encode())
    except OSError as error:
        return False, '[WARN] {}: its output could not be kept: {}'.format(identifier, error)
    return True, '[INFO] {}: whole output in {}'.format(identifier, path)


def prepare(check, root, cache=None, digest=None, quiet_pass=False, whole=False, stacks=None, extra=None, reuse=True):
    """The `Ready` of a check whose command has to run, or its `Result` when there is nothing to run.

    It starts the stack that the check names. `extra`: variables of its environment, which those that the person set
    win over. Without `reuse`, no earlier result counts."""
    lines = []
    identifier = check['id']
    required = check.get('required', True)
    label = 'required' if required else 'optional'
    command = check['command']
    if not isinstance(command, list) or not command or not all(isinstance(s, str) for s in command):
        raise ValueError('{}: command must be a nonempty string array'.format(identifier))
    if not isinstance(required, bool):
        raise ValueError('{}: required must be boolean'.format(identifier))
    named = next((part for part in command if part in optional.SELECTORS), None)
    try:
        affected = named and optional.gate('pace', 'affected', '{}: {}'.format(identifier, named))
    except ValueError as error:  # also when it is optional: it was not run, and the checks after it still are
        return Result(False, ['[FAIL] {}'.format(error)], 0, False)
    env = environment(root)
    env.update((name, value) for name, value in (extra or {}).items() if name not in os.environ)
    if not shutil.which(command[0], path=env['PATH']):
        if required or not quiet_pass:
            lines.append('[{}] {} ({}): missing executable {}'.format(
                'FAIL' if required else 'SKIP', identifier, label, command[0]))
        return Result(not required, lines, 0, False)
    if reuse and digest is not None and cache is not None and cache.get(identifier) == digest:
        if not quiet_pass:
            lines.append('[PASS] {} ({}): inputs unchanged since it last passed'.format(identifier, label))
        return Result(True, lines, 0, True)
    selector = affected.selector_of(command) if affected else None
    base = None
    if selector:
        changed = None if whole or cache is None else changed_since(root, check, cache.get(identifier + BASE))
        packages, owned = affected.reach(root, selector, changed)
        expanded = affected.expand(command, selector, packages, owned) if packages else None
        if expanded is None:
            if not quiet_pass:
                lines.append('[PASS] {} ({}): no package it covers changed since it last passed'.format(identifier, label))
            if digest is not None and cache is not None:
                cache[identifier] = digest
            base = base_of(root, check) if cache is not None else None
            if base is not None:
                cache[identifier + BASE] = base
            return Result(True, lines, 0, True)
        command = expanded
        if not quiet_pass and packages != affected.WHOLE:
            lines.append('[INFO] {}: {} affected package(s): {}'.format(
                identifier, len(packages), ', '.join(sorted(packages))))
        base = base_of(root, check)
    if check.get('stack'):
        try:
            if stacks is None:
                raise RuntimeError('no stacks were given to this run')
            env.update(stacks.environment(check['stack']))
        except RuntimeError as error:
            said = '[{}] {} ({}): {}'.format('FAIL' if required else 'SKIP', identifier, label, error)
            lines.extend(said.split('\n'))
            return Result(not required, lines, 0, False)
    return Ready(check, command, env, lines, digest, selector, base)


def execute(ready, root, run=None):
    """Run the command of a `Ready` check, and nothing else: its `Ran`. `run`: with what, if not the supervisor."""
    timeout = ready.check.get('timeout_seconds')
    # Keep child output off the heap. Only a failing command needs a diagnostic tail.
    log = tempfile.TemporaryFile()
    note = ''
    started = time.monotonic()
    try:
        try:
            code = (run or check_resources.run)(ready.command, cwd=str(root), stdout=log, stderr=subprocess.STDOUT,
                                                timeout=timeout, env=ready.env)
        except subprocess.TimeoutExpired:
            code = 124
            note = '\ntimed out after {} seconds\n'.format(timeout)
    except BaseException:
        log.close()
        raise
    return Ran(code, time.monotonic() - started, log, note)


def finish(ready, ran, cache=None, quiet_pass=False, shown=6000, logs=None, timed=False):
    """The `Result` of a check whose command ended; what it remembers is in `cache`. With `timed`, its line says the seconds."""
    lines, code, identifier = ready.lines, ran.code, ready.check['id']
    required = ready.check.get('required', True)
    with ran.log as log:
        if code:
            size = log.seek(0, os.SEEK_END)
            limit = 4 * shown + 4  # UTF-8 bytes per character, plus a partial first character
            log.seek(max(0, size - limit))
            output = log.read(limit).decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '\n') + ran.note
            kept, where = keep_output(logs, identifier, log, ran.note) if logs is not None else (False, None)
    if code == 0 and ready.digest is not None and cache is not None:
        cache[identifier] = ready.digest
    if code == 0 and ready.selector and cache is not None:
        if ready.base is None:
            cache.pop(identifier + BASE, None)
        else:
            cache[identifier + BASE] = ready.base
    if code and where and not kept:
        lines.append(where)
    if code or not quiet_pass:
        lines.append('[{}] {} ({}): exit {}{}'.format(
            'PASS' if code == 0 else 'FAIL', identifier, 'required' if required else 'optional', code,
            ' ({:.1f} s)'.format(ran.seconds) if timed else ''))
    if code:
        shown_output = output[-shown:]
        lines.extend((shown_output[:-1] if shown_output.endswith('\n') else shown_output).split('\n'))
        if kept:
            lines.append(where)
    return Result(code == 0 or not required, lines, ran.seconds, code == 0)


def run_check(check, root, cache=None, digest=None, quiet_pass=False, shown=6000, whole=False, stacks=None,
              logs=None):
    """Run `check` and return its `Result`. It prints nothing, and what it remembers is in `cache`.

    The supervisor and the stacks, which it calls, still warn on stderr."""
    ready = prepare(check, root, cache, digest, quiet_pass, whole, stacks)
    return ready if isinstance(ready, Result) else finish(ready, execute(ready, root), cache, quiet_pass, shown, logs)
