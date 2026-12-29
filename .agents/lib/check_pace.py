"""A run of the checks of a project that has a plan: several at once, each output whole. Standard library only.

Module `pace`. `check_plan.py` decides; this file does what it says. Each check that runs has a thread, which only runs its
command. The thread that called `run` does the rest, one thing at a time: it starts the stacks, reads the inputs of a check
when that check starts, prints what ended and keeps the results and the times. So nothing that they share needs a lock.
`check_groups.py` gives each command a process group of its own, and stops what is left of it.
"""
import functools
import json
import math
import os
import queue
import sys
import threading
import time

import check_groups
import check_plan
import check_resources
import check_run
import quality
import stacks as test_stacks

TIMES = '.harness/check-times.json'  # {name: {"seconds": the last time it ran, "mib": the most memory it took}}
SHARE = 'HARNESS_CHECK_CORES_SHARE'
WORKERS = ('CARGO_BUILD_JOBS', 'RUST_TEST_THREADS')


def load_times(root):
    try:
        data = json.loads((root / TIMES).read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def share(check, limit):
    """The variables that tell a command how many cores it has. What does not declare `cores` keeps its own workers."""
    cores = str(min(check.get('cores', 1), limit))
    return dict({SHARE: cores}, **({name: cores for name in WORKERS} if 'cores' in check else {}))


def waited():
    """The seconds that this run waited for its turn on the machine; None when nobody said it."""
    try:
        seconds = float(os.environ.get(check_resources.WAITED, ''))
    except ValueError:
        return None
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


def _say(lines):
    print('\n'.join(lines), flush=True)


class _Run:
    def __init__(self, root, plan, limit, stacks, cache, whole, logs, say):
        self.root, self.plan, self.limit, self.stacks, self.cache = root, plan, limit, stacks, cache
        self.whole, self.logs, self.say = whole, logs, say
        self.written = quality.load_cache(root)  # `cache` has less when it is a fresh run
        self.running = {}  # {name: its thread}
        self.done = queue.SimpleQueue()  # (item, its Ready, its Ran or the error), from the threads; None: a signal
        self.groups = check_groups.Groups(lambda: self.done.put(None))
        self.ended, self.ended_at = {}, {}
        self.started, self.added_up = time.monotonic(), 0

    def follow(self):
        """Start and end checks until each one of the plan has ended or was left out."""
        try:
            while len(self.ended) < len(self.plan.items):
                self.groups.go_on()
                step = check_plan.step(self.plan, self.running, self.ended)
                for left in step.not_run:
                    self.ended[left.item.name] = check_plan.NOT_RUN
                    self.say([left.line], left.item, False)
                # To start a stack takes long, and this thread does it: those that need none go before it.
                for item in sorted(step.start, key=lambda item: bool(item.check.get('stack'))):
                    self.groups.go_on()
                    self.start(item)
                if self.running:
                    self.end(*self.next())
        except Exception:
            for thread in self.running.values():  # no command outlives the run; an interruption does not wait
                thread.join()
            raise

    def next(self):
        """What the next thread that ends has to say."""
        while True:
            self.groups.go_on()
            try:
                said = self.done.get(timeout=1)  # not for ever: another thread may be the one that gets a signal
            except queue.Empty:
                continue
            if said:
                return said

    def interrupted(self):
        """The run was told to stop, and its threads stop their checks: keep what had ended well, and stop the stacks."""
        for thread in self.running.values():
            thread.join()
        while not self.done.empty():
            said = self.done.get()
            if said and isinstance(said[2], check_run.Ran):
                self.end(*said) if said[2].code == 0 else said[2].log.close()
        if self.running:
            self.say(['[INFO] stopped before they ended: ' + ', '.join(self.running)])
        self.stacks.close()
        if self.stacks.stacks:  # one whose start was cut
            test_stacks.sweep(owner=os.getpid(), run=self.groups.stack_command)

    def start(self, item):
        check, warnings, report = item.check, [], self.stacks.report
        self.stacks.report = warnings.append  # what it warns of now is about this check
        try:
            self.groups.starting = True
            files = quality.project_files(self.root) if check.get('paths') else []
            found = check_run.prepare(check, self.root, self.cache, quality.input_digest(self.root, check, files),
                                      whole=self.whole, stacks=self.stacks, extra=share(check, self.limit),
                                      reuse=not self.whole)
            found.lines.extend(warnings)
            if isinstance(found, check_run.Ready):
                thread = threading.Thread(target=self.work, args=(item, found), daemon=True)
                thread.start()
                self.running[item.name] = thread
                return
        except Exception as error:
            found = self.broken(item, error, warnings)
        finally:
            self.groups.starting = False
            self.stacks.report = report
        self.keep(item, found)

    def work(self, item, ready):
        """In a thread of its own: the command, and nothing that another thread also uses."""
        try:
            ran = check_run.execute(ready, self.root, functools.partial(self.groups.run, item.name))
        except BaseException as error:  # whatever it is, the thread that decides has to know that it ended
            ran = error
        self.done.put((item, ready, ran))

    def end(self, item, ready, ran):
        self.running.pop(item.name).join()
        if isinstance(ran, BaseException):
            return self.keep(item, self.broken(item, ran, ready.lines))
        try:
            result = check_run.finish(ready, ran, self.cache, logs=self.logs, timed=True)
        except Exception as error:
            result = self.broken(item, error, ready.lines)
        left = self.groups.left.get(item.name)
        if left and ran.code == 0:
            result.lines[-1] += '; it left {} process{} behind, stopped'.format(left, '' if left == 1 else 'es')
        self.added_up += ran.seconds
        self.keep(item, result, ran.seconds)

    def broken(self, item, error, lines):
        """The Result of a check that raised an error instead of ending: it never passes."""
        said = '[FAIL] {} ({}): {}: {}'.format(item.name, 'required' if item.required else 'optional',
                                               type(error).__name__, error)
        return check_run.Result(not item.required, lines + said.split('\n'), 0, False)

    def keep(self, item, result, seconds=None):
        """Write down how a check ended, and then print it: what was printed is not lost if the run is stopped."""
        self.ended[item.name] = check_plan.PASSED if result.succeeded else check_plan.FAILED
        self.ended_at[item.name] = time.monotonic()
        if self.whole and not result.succeeded:  # an earlier pass with the same inputs is no longer true
            check_run.forget(self.cache, item.name)
        quality.save_changes(self.root, self.cache, self.written)
        self.written = dict(self.cache)
        if seconds is not None:
            times = load_times(self.root)  # again: another run in this tree may have written it
            before = times.get(item.name)
            entry = dict(before if isinstance(before, dict) else {}, seconds=round(seconds, 3))
            memory = self.groups.mib.get(item.name)
            if memory is not None:
                entry['mib'] = memory
            quality.save_record(self.root, TIMES, dict(times, **{item.name: entry}))
        self.say(result.lines, item, result.succeeded)

    def totals(self):
        """The line with the time of the run, of each stage, of the wait, and of the same checks one after another."""
        stages, since = [], self.started
        for heavy, name in ((False, 'light'), (True, 'heavy')):
            items = [item for item in self.plan.items if item.heavy == heavy and item.check]
            until = max([self.ended_at[item.name] for item in items if item.name in self.ended_at], default=None)
            if items:
                stages.append('{} stage {}'.format(name, 'not run' if until is None else '{:.1f} s'.format(until - since)))
            since = until or since
        wait = waited()
        return '[INFO] time of the checks: {}; {}; one after another they add up to {:.1f} s'.format(
            ', '.join(['{:.1f} s in total'.format(time.monotonic() - self.started)] + stages),
            'the wait for the turn on the machine is not known' if wait is None
            else 'before them, {:.1f} s waiting for the turn on the machine'.format(wait), self.added_up)


def run(root, which, stacks, cache, discovered=(), ready=True, logs=None, checks=None, group=None, fresh=False, tell=None):
    """Run the checks of the project that are part of `which`, and those `discovered`; whether all the required ones passed.

    `which` is one of `check_plan.RUNS`; `full` uses no earlier result. `cache`: the results, kept as each check ends.
    `stacks` is closed at the end. With `ready` false something required failed already, so no heavy check starts.
    `checks`: the declared ones, when they are not those of `root`; `group`: only those of it and what they need; `fresh`:
    no earlier result of the checks of this run counts. `tell(lines, item, succeeded)` says what there is to say of a check,
    and `tell(lines)` of the run; without it, all is printed."""
    tell = tell or (lambda lines, *_check: _say(lines))
    memory, limit = check_resources.budgets()
    cores = 1 if os.environ.get('HARNESS_CHECK_SERIAL') == '1' else limit
    try:
        plan = check_plan.plan(quality.declared_checks(root, split=True) if checks is None else checks,
                               load_times(root), cores, memory, which, group, discovered)
    except ValueError as error:
        print('[FAIL] check plan: {}'.format(error), file=sys.stderr)
        return False
    for item in plan.items if fresh else ():
        check_run.forget(cache, item.name)
    going = _Run(root, plan, limit, stacks, cache, which == 'full', logs, tell)
    if not ready:  # a light check without a name, which no check of the project can have, and which failed before all
        failed = check_plan.Item('', None, False, True, 0, 0, (), (), None)
        going.plan = plan._replace(items=(failed,) + plan.items)
        going.ended[''] = check_plan.FAILED
    stacks.run = going.groups.stack_command
    with going.groups:
        try:
            going.follow()
            stacks.close()
            going.groups.go_on()
        except SystemExit:
            going.interrupted()
            raise
    tell([going.totals()])
    return check_plan.passed(going.plan, going.ended)
