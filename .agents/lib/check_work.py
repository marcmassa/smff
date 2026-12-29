"""The plan along the work: the end of a phase, and one group of the project. Standard library only.

Module `pace`. `continuous.py` asks for the end of a phase with `run`: a run of its own, supervised as a delivery is, with
the `phase` checks and the light ones of `delivery` that declare `paths`. What passes is kept with the results of the tree
where it ran, so the delivery in that tree does not repeat it. The planner is another process, this file as a command: it
writes in a file what there is to say of each check, and at the end how the run ended. Without that last line it failed.

`quality.py` asks for one group with `group` (`./check.sh --group NAME`).
"""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

import check_groups
import check_pace
import check_plan
import check_resources
import quality
from check_run import Result


def declared(root):
    """The checks of the project as the end of a phase takes them: one of `phase` is required there, whatever it says.
    A check that is there only because it is a light one of `delivery` is as strict as in the delivery."""
    return [dict(check, required=True) if 'phase' in quality.stages_of(check) else check
            for check in quality.declared_checks(root, split=True)]


def run(root, where):
    """The end of a phase: the checks that `root` declares, on the code of `where`.

    (whether it passed, a Result for each check to report, the ids of the required ones that failed, other lines to say).
    SystemExit when a signal stopped it."""
    if not any(check_plan.in_run(check, 'phase') for check in declared(root)):
        return True, [], [], []
    with tempfile.TemporaryDirectory(prefix='harness-phase-') as folder:
        said = Path(folder) / 'said'
        code = check_resources.run([sys.executable, os.path.abspath(__file__), str(root), str(where), str(said)],
                                   os.environ, stdout=subprocess.DEVNULL, supervise=check_resources.planned(root))
        if code - 128 in check_groups.SIGNALS:
            raise SystemExit(code)
        return _read(said, code)


def _read(said, code):
    """What the planner wrote. A file that does not say that the run passed is of one that did not."""
    records = []
    try:
        for line in said.read_text(encoding='utf-8').splitlines():
            records.append(json.loads(line))
    except (OSError, ValueError):  # it was stopped while it wrote
        pass
    end = records.pop() if records and 'end' in records[-1] else None
    failures = [record for record in records if record['failed']]
    failed = list(dict.fromkeys(record['failed'] for record in failures if record['required']))
    lines = [line for record in records if not record['failed'] for line in record['lines']]
    passed = code == 0 and end is not None and end['end'] is True and not failed
    if end is None or not passed and not failed:
        lines.insert(0, '[FAIL] the checks of the phase did not end well: exit {}'.format(code))
    return passed, [Result(False, record['lines'], 0, False) for record in failures], failed, lines


def _result_first(lines):
    """The lines of a check with its result before what was said of its stack, and without the packages that it reached."""
    first = next((place for place, line in enumerate(lines) if line.startswith(('[PASS] ', '[FAIL] ', '[SKIP] '))), 0)
    return lines[first:first + 1] + [line for line in lines[:first] if not line.startswith('[INFO] ')] + lines[first + 1:]


def main(argv):
    """The planner of the end of a phase, in its own process: ROOT WHERE FILE."""
    root, where, said = Path(argv[0]), Path(argv[1]), Path(argv[2])
    checks = declared(root)
    ids = {name: check['id'] for check in checks for name in check_plan.names_of(check)}

    def write(**record):
        with said.open('a', encoding='utf-8') as out:
            out.write(json.dumps(record) + '\n')

    def tell(lines, item=None, succeeded=True):
        if item is None:
            write(failed=None, required=False, lines=lines)  # the totals
            return
        lines = _result_first(lines)
        if succeeded:  # silent, but for what a stack warned of
            write(failed=None, required=False, lines=lines[1:])
        else:
            write(failed=ids[item.name], required=item.required and not lines[0].startswith('[SKIP] '), lines=lines)
    stacks = quality.run_stacks(where)
    try:
        passed = check_pace.run(where, 'phase', stacks, quality.load_cache(where), checks=checks, tell=tell)
    finally:
        stacks.close()
    write(end=passed)
    return 0 if passed else 1


def group(root, name, full=False, fresh=False, logs=None):
    """Only the checks of the project that say this group, and those that they need; whether they passed."""
    try:
        os.nice(10)  # as the whole run
    except (AttributeError, OSError):
        pass
    stacks = quality.run_stacks(root)
    try:
        return check_pace.run(root, 'full' if full else 'delivery', stacks, quality.load_cache(root), logs=logs,
                              group=name, fresh=fresh)
    finally:
        stacks.close()


if __name__ == '__main__':
    for signum in check_groups.SIGNALS[1:]:
        signal.signal(signum, quality._stop)  # so the stacks of the run are stopped
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, KeyError, TypeError, OSError) as error:
        print('[FAIL] the checks of the phase: {}'.format(error), file=sys.stderr)
        sys.exit(1)
