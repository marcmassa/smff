#!/usr/bin/env python3
"""One step of the build loop, for any agent CLI; standard library only.

`next-phase` validates the phase just finished with the checks declared for the end of a
phase, then says what comes next: `build` the next open phase, `fix` what the checks report,
or `done`. Each step comes with a brief that a fresh worker takes as its whole context, so a
loop (a person, a script, a CLI's own orchestration) hands out one phase per worker and a long
session never pays for its whole context on every turn.
"""
from pathlib import Path
import re

import events
import impl_log
import optional
from work_brief import (_feature, _read, _spec_dir, _steering, _shown, _workplace, closing, phase_brief,
                        phases)

LIGHT = re.compile(r'\(light\)', re.I)


def fix_brief(root, feature, number, total, title, findings, workdir=None):
    shown = _shown(root, workdir)
    steering = [shown(name) for name in _steering(root)]
    lines = ['# Fix brief — {} {} — after phase {}/{}: {}'.format(
        feature.get('id', '?'), feature.get('name', '?'), number, total, title), '',
        'The checks declared for the end of a phase fail. Fix what they report and nothing else:',
        'do not start the next phase and do not change the spec.', '']
    lines += _workplace(root, workdir) + ['## What fails', '', '```'] + list(findings) + ['```', '', '## Rules', '']
    if steering:
        lines.append('- Read before changing code: ' + ', '.join(steering) + '.')
    lines += [
        '- Run the failing command again in the work directory until it passes.',
        '- Do not change feature status, approve anything, or commit unless told to.',
        '- If the cause is in the spec or in the design of an earlier phase, stop and say why. Do not redesign.', '',
        '## Report when done (short)', '',
        'What failed, the cause, files changed, the command that now passes. No narrative.']
    return '\n'.join(lines)


def next_phase(root, feature_id=None, workdir=None, checks=True, brief=True):
    step = _next_phase(root, feature_id, workdir, checks, brief)
    props = {'feature_id': step.get('feature'), 'phase': step.get('phase'), 'phases': step.get('phases'),
             'verdict': {'build': 'build', 'fix': 'checks_failed', 'done': 'done'}.get(step['state'], step['state'])}
    if step.get('failed_checks'):
        props['failed_checks'] = step['failed_checks']
    if step['state'] == 'done':
        props['phase'] = step['phases']
    events.emit(root, 'phase checked', props, dict(props, feature=props['feature_id'], result=props['verdict']))
    return step


def _next_phase(root, feature_id=None, workdir=None, checks=True, brief=True):
    """One step of the build loop, as data: {'state': 'build' | 'fix' | 'done', ...}.

    Once a phase is complete, the `phase` checks run (where the code is) before anything else
    is handed out: a failure becomes a fix of the phase just finished. With no open task left
    and the checks green, the feature is ready for its delivery review.
    """
    root = Path(root).resolve()
    feature = _feature(root, feature_id, True)
    spec = _spec_dir(root, feature)
    try:  # the phase just finished wrote to the log: its digest is refreshed before the next brief
        digest = optional.report('insight', 'digest')
        if digest:
            digest.run_end(root, fire=False, quiet=True)
    except Exception:  # noqa: BLE001 - the loop never stops over a digest
        pass
    found = phases(_read(spec / 'tasks.md') or '')
    if not found:
        raise ValueError(spec.relative_to(root).as_posix() + '/tasks.md has no tasks')
    complete = [index for index, (title, tasks) in enumerate(found)
                if all(done or closing(title, text) for done, _, text in tasks)]
    built = [index for index in complete if any(not closing(found[index][0], text) for _, _, text in found[index][1])]
    pending = [index for index in range(len(found)) if index not in complete]
    step = {'feature': feature.get('id'), 'name': feature.get('name'), 'agent': feature.get('agent'),
            'phases': len(found), 'workdir': str(Path(workdir).resolve() if workdir else root),
            'advice': impl_log.over_budget(root, [str(feature.get('name'))])}
    if checks and built:
        import continuous
        findings, failed = [], []
        if not continuous.phase(root, feature.get('name'), findings, workdir, failed, advise=False):
            earlier = [index for index in built if not pending or index < pending[0]]
            last = max(earlier or built)
            step.update(state='fix', phase=last + 1, title=found[last][0], findings=findings, failed_checks=failed)
            if brief:
                step['brief'] = fix_brief(root, feature, last + 1, len(found), found[last][0], findings, workdir)
            return step
    if not pending:
        step.update(state='done', closure=[number for title, tasks in found for done, number, text in tasks
                                           if not done and closing(title, text)])
        return step
    index = pending[0]
    title, tasks = found[index]
    step.update(state='build', phase=index + 1, title=title, light=bool(LIGHT.search(title)),
                open_tasks=[number for done, number, text in tasks if not done and not closing(title, text)])
    if brief:
        step['brief'] = phase_brief(root, feature.get('id'), str(index + 1), workdir)
    return step


def say(step):
    advice = ''.join('\n' + line for line in step.get('advice') or [])
    if step['state'] == 'done':
        left = ' (closure tasks for /done: {})'.format(', '.join(step['closure'])) if step.get('closure') else ''
        return 'next: done — every phase of {} is complete and its checks pass; hand it to /done{}'.format(
            step['feature'], left) + advice
    if step['state'] == 'fix':
        head = 'next: fix — the phase checks fail after phase {}/{}: {}'.format(step['phase'], step['phases'], step['title'])
    else:
        head = 'next: build phase {}/{}: {} (open: {})'.format(
            step['phase'], step['phases'], step['title'], ', '.join(step['open_tasks']))
    return head + advice + ('\n\n' + step['brief'] if step.get('brief') else '')
