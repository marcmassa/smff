#!/usr/bin/env python3
"""Spec-time output that spares reading: the approval digest of the specs awaiting a human,
and the brief for an independent check of one spec before it goes to spec_ready."""

import argparse
from pathlib import Path
import re
import sys

import events
from session_brief import _features, _read, _short
from work_brief import _feature, _spec_dir, _steering, cited, closing, phases, requirements

QUESTION = re.compile(r'^\|\s*\**(Q\d+)\**\s*\|(.*)$')
ASSUMPTION = re.compile(r'^\|\s*\**A\d+\**\s*\|')
LIGHT = re.compile(r'\(light\)', re.I)
PHASE_TASKS = 6
FILES = ('requirements.md', 'design.md', 'tasks.md')


def facts(root, feature, features=()):
    """What a reader would count by hand in one spec."""
    spec = _spec_dir(root, feature)
    texts = {name: _read(spec / name) or '' for name in FILES}
    defined = set(requirements(texts['requirements.md']))
    found = phases(texts['tasks.md'])
    tasks = [task for _, group in found for task in group]
    covered = set()
    for _, _, text in tasks:
        covered.update(cited(text))
    questions = []
    for line in texts['requirements.md'].splitlines() + texts['design.md'].splitlines():
        match = QUESTION.match(line.strip())
        if match:
            cells = [cell.strip() for cell in match.group(2).split('|')]
            questions.append((match.group(1), cells[0] if cells else '', cells[1] if len(cells) > 1 else ''))
    work = [(title, [task for task in group if not closing(title, task[2])]) for title, group in found]
    work = [(title, group) for title, group in work if group]
    gaps = ['R{} has no task'.format(number) for number in sorted(defined - covered)]
    gaps += ['R{} is cited by a task but not defined'.format(number) for number in sorted(covered - defined)]
    gaps += ['phase "{}" holds {} tasks (more than {})'.format(_short(title, 60), len(group), PHASE_TASKS)
             for title, group in work if len(group) > PHASE_TASKS]
    joined = ' '.join(texts.values())
    mentions = [other.get('id') for other in features if other.get('id') and other.get('id') != feature.get('id')
                and re.search(r'(?<![\w-]){}(?![\w-])'.format(re.escape(other.get('id'))), joined)]
    return {'spec': spec, 'requirements': len(defined), 'tasks': len(tasks),
            'done': sum(1 for done, _, _ in tasks if done), 'phases': len(found),
            'light': sum(1 for title, _ in found if LIGHT.search(title)),
            'largest': max((len(group) for _, group in work), default=0),
            'questions': questions,
            'assumptions': sum(1 for line in texts['design.md'].splitlines() if ASSUMPTION.match(line.strip())),
            'mentions': mentions, 'gaps': gaps}


def approvals(root, ids=(), questions=False):
    root = Path(root).resolve()
    features = _features(root)
    if features is None:
        raise ValueError('feature_list.json not found')
    chosen = [f for f in features if f.get('id') in ids or f.get('name') in ids] if ids else \
        [f for f in features if f.get('status') == 'spec_ready']
    if not chosen:
        return 'No spec awaits approval.'
    lines = ['# Specs{} ({})'.format(' awaiting approval' * all(f.get('status') == 'spec_ready' for f in chosen), len(chosen)), '',
             '| Feature | Name | R | Tasks | Phases (light, largest) | Questions | Assumptions | Mentions |',
             '|---|---|---|---|---|---|---|---|']
    found, gaps = [], []
    for feature in chosen:
        item = facts(root, feature, features)
        found.append((feature, item))
        lines.append('| {} | {} | {} | {} | {} ({}, {}) | {} | {} | {} |'.format(
            feature.get('id'), feature.get('name'), item['requirements'], item['tasks'], item['phases'],
            item['light'], item['largest'], len(item['questions']), item['assumptions'],
            ', '.join(item['mentions']) or '—'))
        gaps += ['{}: {}'.format(feature.get('id'), gap) for gap in item['gaps']]
    lines += ['', '## Gaps found by the script', ''] + (['- ' + gap for gap in gaps] or ['None.'])
    if questions:
        for feature, item in found:
            lines += ['', '## {} open questions'.format(feature.get('id')), '']
            lines += ['- {} {} → default: {}'.format(number, _short(text, 160), _short(default, 120) or '—')
                      for number, text, default in item['questions']] or ['None.']
    lines += ['', 'Counted from the files. Shared contracts between the mentioned specs are not checked here:',
              'that is `spec-check`, before spec_ready.']
    return '\n'.join(lines)


def spec_check_brief(root, feature_id=None):
    root = Path(root).resolve()
    feature = _feature(root, feature_id)
    features = _features(root) or []
    item = facts(root, feature, features)
    relative = item['spec'].relative_to(root).as_posix()
    known = {f.get('id'): f for f in features}
    siblings = []
    for other in item['mentions']:
        try:
            siblings.append((other, _spec_dir(root, known[other]).relative_to(root).as_posix()))
        except (KeyError, ValueError):
            continue
    lines = ['# Spec check — {} {}'.format(feature.get('id', '?'), feature.get('name', '?')), '',
             'You check a spec before a human approves it. You did not write it and you do not edit it:',
             'report what would otherwise cost a fix round during implementation or review.', '',
             '## Read', '', '- `{0}/requirements.md`, `{0}/design.md`, `{0}/tasks.md`'.format(relative)]
    steering = _steering(root)
    if steering:
        lines.append('- ' + ', '.join('`{}`'.format(name) for name in steering))
    if siblings:
        lines.append('- Only the parts that touch this spec, in the specs it names:')
        lines += ['  - {} `{}/`'.format(other, path) for other, path in siblings]
    lines += ['', '## Found by the script', ''] + (['- ' + gap for gap in item['gaps']] or ['None.'])
    lines += ['', '## What to check', '',
              '1. The design and the tasks do what the requirements say: values, limits, orders, error',
              '   codes, names. Quote both sides of each contradiction.',
              '2. What it shares with the specs above agrees: fields, error codes, permissions, states,',
              '   the meaning of numbers that compare, and which feature creates each file, module or crate.',
              '3. Each requirement can be tested as written, and a task tests it.',
              '4. Every choice a human must make is an open question with a proposed default; nothing is',
              '   left to decide in the middle of implementation.',
              '5. Each phase fits one fresh worker (about 120–150k tokens: a handful of tasks over a bounded',
              '   set of files) and keeps its own tests; mechanical phases carry `(light)`.',
              '', '## Report', '',
              '- Verdict: READY or FIX FIRST.',
              '- Each finding, most severe first: `file:line` against `file:line` (or the requirement), what',
              '  goes wrong, and the wording you propose.',
              'No style opinions and no rewrites of what is fine. At most 60 lines.']
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind', choices=('approvals', 'check'))
    parser.add_argument('--root', default='.')
    parser.add_argument('--feature-id', action='append', default=[],
                        help='check: the feature; approvals: limit to these (default: every spec_ready one)')
    parser.add_argument('--questions', action='store_true', help='approvals: list the open questions')
    args = parser.parse_args(argv)
    try:
        if args.kind == 'approvals':
            print(approvals(args.root, args.feature_id, args.questions))
        else:
            wanted = args.feature_id[-1] if args.feature_id else None
            print(spec_check_brief(args.root, wanted))
            events.emit(args.root, 'spec checked', log={'feature': _feature(Path(args.root), wanted).get('id')})
    except (ValueError, OSError) as error:
        print('[FAIL] {}: {}'.format('approvals' if args.kind == 'approvals' else 'spec-check', error),
              file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
