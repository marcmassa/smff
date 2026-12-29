#!/usr/bin/env python3
"""Self-contained briefs for a worker with a fresh context; standard library only.

A long session pays for its whole context on every turn. `phase-brief` gives one
phase of a feature to a sub-agent in a few kilobytes: its tasks, the text of the
requirements they cite, the files the design names and the rules of the house.
`review-brief` is the standing order for an independent review. Neither changes the project.
`next-phase` (build_loop.py) is one step of the loop that hands out those phases.
"""
import argparse
import json
from pathlib import Path
import re
import sys

import events
import impl_log
import optional
from session_brief import TASK, _features, _json, _read, _short
from spec_paths import SPEC_BASES, find_spec_dir

HEADING = re.compile(r'^(#{1,6})\s+(.*\S)\s*$')
CITED = re.compile(r'\bR(\d+)\b')
CLOSURE = re.compile(r'^(?:phase\s*\d+\s*[—–:.-]\s*)?(?:(?:closure|cierre)\b|(?:delivery|entrega)$)', re.I)
CLOSING = re.compile(r'\b(?:run|ejecutar?|pasar|correr|lanzar)\b[^.;]*\./check\.sh|workflow-transition|review-brief|'
                     r'progress/progress\.md|traceability|trazabilidad', re.I)
RANGE = re.compile(r'\bR(\d+)\s*[–-]\s*R(\d+)\b')
REQUIREMENT = re.compile(r'^(?:#{1,6}\s+|[-*]\s+)?(?:\*\*|__)?R(\d+)(?:\*\*|__)?(?=\s*(?:[—–:.-]|\*\*|$))')
GROUP = re.compile(r'^(\*\*|__).+(\*\*|__)$')
SECTION_LIMIT = 3000
MAP_FIRST = ('Answer from it first; for more, read only the line range `[L<start>-<end>]` of the matching section '
             'of the log; the whole log only if no section matches.')
REQUIREMENT_LIMIT = 900


def _feature(root, feature_id, build=False):
    features = _features(root)
    if features is None:
        raise ValueError('feature_list.json not found')
    if feature_id:
        found = [f for f in features if f.get('id') == feature_id or f.get('name') == feature_id]
        if not found:
            raise ValueError('no feature {} in feature_list.json'.format(feature_id))
        if build and found[0].get('status') == 'blocked':
            raise ValueError('{} is blocked: it is not built'.format(found[0].get('id')))
        return found[0]
    active = [f for f in features if f.get('status') == 'in_progress']
    if len(active) != 1:
        raise ValueError('{} features are in_progress: pass --feature-id'.format(len(active)))
    return active[0]


def _spec_dir(root, feature):
    """The feature's spec directory that holds tasks.md: `<base>/<ID>-<name>`, else the legacy `<base>/<name>`."""
    folder = find_spec_dir(root, feature, marker='tasks.md')
    if folder is None:
        raise ValueError('{} has no tasks.md under {}'.format(feature.get('name'), ' or '.join(SPEC_BASES)))
    return folder


def phases(tasks_text):
    """[(title, [(done, id, text)])] for every heading of tasks.md that holds tasks."""
    found, title = [], 'Tasks'
    for line in tasks_text.splitlines():
        heading = HEADING.match(line)
        if heading:
            title = heading.group(2)
            continue
        task = TASK.match(line)
        if task:
            if not found or found[-1][0] != title:
                found.append((title, []))
            found[-1][1].append((task.group(1) in ('x', 'X'), task.group(2), task.group(3).strip()))
    return found


def cited(text):
    numbers = set()
    for first, last in RANGE.findall(text):  # at most 200 of each: the text may be anybody's
        numbers.update(range(int(first), min(int(last), int(first) + 199) + 1))
    numbers.update(int(number) for number in CITED.findall(text))
    return sorted(numbers)


def closing(title, text):
    """A task for the delivery (`/done`), not for a phase worker: by its phase's title or by what it asks."""
    return bool(CLOSURE.match(title.strip()) or CLOSING.search(text))


def requirements(text):
    """{number: block} for each requirement, from its line to the next requirement or heading."""
    blocks, current = {}, None
    for line in text.splitlines():
        start = REQUIREMENT.match(line.strip())
        if start:
            current = int(start.group(1))
            blocks.setdefault(current, [])
        elif HEADING.match(line) or GROUP.match(line.strip()):
            current = None
        if current is not None:
            blocks[current].append(line.rstrip())
    return {number: '\n'.join(lines).strip() for number, lines in blocks.items()}


def section(text, wanted):
    """The body of the first heading whose title contains `wanted`, capped."""
    lines, level = [], None
    for line in text.splitlines():
        heading = HEADING.match(line)
        if heading and level is None and wanted.lower() in heading.group(2).lower():
            level = len(heading.group(1))
            continue
        if heading and level is not None and len(heading.group(1)) <= level:
            break
        if level is not None:
            lines.append(line.rstrip())
    body = '\n'.join(lines).strip()
    if len(body) > SECTION_LIMIT:
        body = body[:SECTION_LIMIT].rstrip() + '\n[truncated: read the section in the file]'
    return body


def _steering(root):
    manifest = _json(root / '.agents/agentic.json')
    items = (manifest.get('steering') or []) if isinstance(manifest, dict) else []
    return [str(item.get('file')) for item in items if isinstance(item, dict) and item.get('file')]


def _pick(found, wanted):
    if wanted is None:
        for index, (_, tasks) in enumerate(found):
            if not all(done for done, _, _ in tasks):
                return index
        raise ValueError('every task is checked: nothing left to brief')
    if wanted.isdigit() and 1 <= int(wanted) <= len(found):
        return int(wanted) - 1
    matches = [index for index, (title, _) in enumerate(found) if wanted.lower() in title.lower()]
    if len(matches) != 1:
        raise ValueError('--phase {!r} matches {} phases; phases: {}'.format(
            wanted, len(matches), '; '.join('{}. {}'.format(n + 1, title) for n, (title, _) in enumerate(found))))
    return matches[0]


def _shown(root, workdir):
    """How the brief names a file of `root`: relative, or absolute when the work happens elsewhere."""
    elsewhere = workdir is not None and Path(workdir).resolve() != root
    return lambda relative: str(root / relative) if elsewhere else relative


def _workplace(root, workdir):
    if workdir is None or Path(workdir).resolve() == root:
        return []
    return ['Work in `{}`: the code of this feature is there. The spec and the steering stay in'.format(
        Path(workdir).resolve()), '`{}`; edit nothing there except the `[x]` marks of tasks.md.'.format(root), '']


def _log(root, feature):
    """(log, digest or None): the feature's progress log, and its digest when that matches the log byte for byte."""
    log = impl_log.path(feature)
    try:
        digest = optional.report('insight', 'digest')
        return log, (digest.fresh(root, log) if digest else None)
    except Exception:  # noqa: BLE001 - a brief never fails over its digest
        return log, None


def _budget(root):
    try:
        return impl_log.budget(root)
    except ValueError:
        return impl_log.BUDGET


def phase_brief(root, feature_id=None, wanted=None, workdir=None):
    root = Path(root).resolve()
    feature = _feature(root, feature_id, True)
    spec = _spec_dir(root, feature)
    shown = _shown(root, workdir)
    relative = shown(spec.relative_to(root).as_posix())
    found = phases(_read(spec / 'tasks.md') or '')
    if not found:
        raise ValueError(relative + '/tasks.md has no tasks')
    index = _pick(found, wanted)
    title, tasks = found[index]
    open_tasks = [task for task in tasks if not task[0] and not closing(title, task[2])]
    lines = ['# Phase brief — {} {} — phase {}/{}: {}'.format(
        feature.get('id', '?'), feature.get('name', '?'), index + 1, len(found), title), '',
        'You implement this phase and nothing else. This brief replaces reading the spec in full;',
        'open `{}/design.md` only for the part a task needs.'.format(relative), '']
    lines += _workplace(root, workdir) + ['## Tasks', '']
    lines += ['- [{}] {} — {}{}'.format('x' if done else ' ', number, text,
                                       ' (for `/done`: leave it)' if not done and closing(title, text) else '')
              for done, number, text in tasks]
    blocks = requirements(_read(spec / 'requirements.md') or '')
    numbers = cited(' '.join(text for _, _, text in (open_tasks or tasks)))
    lines += ['', '## Requirements cited by the open tasks', '']
    for number in numbers:
        block = blocks.get(number)
        if block is None:
            lines.append('R{} — not found in requirements.md: stop and report it.'.format(number))
        else:
            lines.append(block if len(block) <= REQUIREMENT_LIMIT else
                         block[:REQUIREMENT_LIMIT].rstrip() + ' […] (full text in requirements.md)')
        lines.append('')
    if not numbers:
        lines += ['None cited. Each task must still trace to a requirement: stop and report it.', '']
    files = section(_read(spec / 'design.md') or '', 'Affected Files')
    if files:
        lines += ['## Files the design names', '', files, '']
    log, digest = _log(root, feature)
    previous = impl_log.phase_number(index - 1, found[index - 1][0]) if index else None
    lines += ['## What earlier work recorded', '']
    if digest:
        lines.append('- `{}` is a map of `{}`. {}'.format(shown(digest), shown(log), MAP_FIRST))
    lines += impl_log.pointers(root, log, lambda entries: impl_log.for_phase(entries, previous), shown, 'this phase')
    steering = [shown(name) for name in _steering(root)]
    lines += ['', '## Rules', '']
    if steering:
        lines.append('- Read before changing code: ' + ', '.join(steering) + '.')
    lines += [
        '- Each requirement above ends with at least one test that fails if the behaviour breaks.',
        '- Mark a task `[x]` in `{}/tasks.md` when it is done. Change nothing else in the spec.'.format(relative),
        '- Run the tests of what you touched, not `./check.sh`: that is the delivery gate. One test',
        '  process at a time: never parallel copies of the suite.',
        '- Append one section for this phase to `{}`, headed `{}`, of at most {} lines:'.format(
            shown(log), impl_log.phase_heading(index, title), _budget(root)),
        '  `R<n>` → test lines, deviations with their reason, decisions, open items and what the next phase',
        '  must know. No narrative, command output or code: the review and the next phase read it there.',
        '- Do not change feature status, approve anything, or commit unless told to.',
        '- A task that cannot be done as specified: stop and say why. Do not redesign.', '',
        '## Report when done (short)', '',
        'Tasks completed; `R<n>` → test names; files changed; deviations from the design and why;',
        'anything the next phase must know. No narrative.']
    return '\n'.join(lines)


def lenses(root):
    """{name: (use_when, body)} from .agents/reviews/*.md; a project adds its own files there."""
    found = {}
    for path in sorted((Path(root) / '.agents/reviews').glob('*.md')):
        text = _read(path) or ''
        front = re.match(r'^---\n(.*?)\n---\n?(.*)$', text, re.S)
        meta = dict(re.findall(r'^(\w+):\s*(.+)$', front.group(1), re.M)) if front else {}
        found[meta.get('name', path.stem)] = (meta.get('use_when', ''), (front.group(2) if front else text).strip())
    return found


def lens_list(root):
    found = lenses(Path(root).resolve())
    return '\n'.join('{} — {}'.format(name, use) for name, (use, _) in found.items()) or 'no review lenses'


def review_brief(root, feature_id=None, workdir=None, wanted=()):
    root = Path(root).resolve()
    feature = _feature(root, feature_id)
    spec = _spec_dir(root, feature)
    relative = spec.relative_to(root).as_posix()
    blocks = requirements(_read(spec / 'requirements.md') or '')
    notes = impl_log.path(feature)
    lines = ['# Review brief — {} {}'.format(feature.get('id', '?'), feature.get('name', '?')), '',
             'You are the independent reviewer. You did not write this and you do not fix it:',
             'you look for real defects and report them.', '']
    if workdir:
        lines += ['Work only inside `{}`, a copy made for you. Build, add throwaway tests and break'.format(workdir),
                  'things there freely. Do not touch the original repository, the network or git history.', '']
    lines += ['## Read first', '',
              '- `{0}/requirements.md`, `{0}/design.md`, `{0}/tasks.md`'.format(relative)]
    digest = _log(root, feature)[1]
    if digest:
        lines.append('- `{}`: a map of `{}`, with the requirement-to-test names, declared deviations and'
                     .format(digest, notes))
        lines.append('  review rounds. ' + MAP_FIRST)
    lines += impl_log.pointers(root, notes, impl_log.for_review, str, 'a review')
    steering = _steering(root)
    if steering:
        lines.append('- ' + ', '.join('`{}`'.format(name) for name in steering))
    lines += ['', '## Requirements ({})'.format(len(blocks)), '']
    for number in sorted(blocks):
        first = blocks[number].splitlines()[0].lstrip('#-* ').strip()
        lines.append('- ' + _short(first, 120))
    lines += ['', '## What to do', '',
              '1. Run the project checks and the tests. Report failures verbatim.',
              '2. For each requirement: does the code do what the text says, and would a test fail if it',
              '   stopped? Prove a doubt by mutation: break the behaviour, run only the tests that cover it,',
              '   revert, report survivors. One test process at a time: never several copies of the suite',
              '   or the workspace at once, each can take hundreds of megabytes.',
              '3. Look for what the tests do not exercise: input that panics or exhausts memory, missing',
              '   authorisation or tenant checks, races, partial writes, secrets in output, swallowed errors.',
              '4. Check the declared deviations are honest and nothing undeclared departs from the spec.']
    available = lenses(root)
    for name in wanted:
        if name not in available:
            raise ValueError('no review lens {!r}; available: {}'.format(name, ', '.join(available) or 'none'))
        lines += ['', '## Lens: ' + name, '', available[name][1]]
    lines += ['', '## Report', '',
              '- Verdict: APPROVE or CHANGES REQUIRED.',
              '- Findings by severity (blocker, major, minor): `file:line`, the requirement, a concrete',
              '  scenario (input → wrong outcome), how you verified it, and the smallest correction.',
              '- What you did not examine, and why. Never report it as clean.',
              '- Requirements no test would defend against a regression.',
              '- Suspicions you could not make concrete, in a separate short list.',
              'No style opinions. No padding.']
    return '\n'.join(lines)


def _reading(root, feature):
    """What the review brief sends the reviewer to read, relative to root, as far as it exists."""
    spec = _spec_dir(root, feature).relative_to(root).as_posix()
    paths = [spec + '/' + name for name in ('requirements.md', 'design.md', 'tasks.md')]
    paths += [path for path in _log(root, feature) if path]
    paths += _steering(root)
    return [spec] + [path for path in paths if (root / path).is_file()]


def review_copy(root, target, source=None, feature_id=None):
    """Copy the files of source and the review documents of root, even when untracked.
    Say of which project it is in .harness/, which no commit takes: a .git would look broken."""
    import shutil
    import tempfile
    from quality import project_files, save_record
    root = Path(root).resolve()
    source = Path(source).resolve() if source else root
    target = Path(target).resolve() if target else Path(tempfile.mkdtemp(prefix='review-'))
    for origin in {root, source}:
        if target == origin or origin in target.parents:
            raise ValueError('the copy must be outside the repository')
    if target.exists() and any(target.iterdir()):
        raise ValueError('{} is not empty'.format(target))
    plan = [(source / relative, relative) for relative in project_files(source)]
    if feature_id:
        plan += [(root / relative, relative) for relative in _reading(root, _feature(root, feature_id))[1:]]
    elif _features(root):
        try:
            plan += [(root / relative, relative) for relative in _reading(root, _feature(root, None))[1:]]
        except ValueError:
            pass
    count, seen = 0, set()
    for origin, relative in plan:
        if relative in seen or origin.is_symlink() or not origin.is_file():
            continue
        seen.add(relative)
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(origin), str(destination))
        count += 1
    save_record(target, '.harness/review-copy.json', str(root))
    return '{} ({} files)'.format(target, count)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind', choices=('phase', 'review', 'copy', 'next'))
    parser.add_argument('--root', default='.')
    parser.add_argument('--feature-id')
    parser.add_argument('--phase', help='number or part of the title; default: first phase with open tasks')
    parser.add_argument('--workdir', help='review: the copy the reviewer works in; phase, next: where the code is '
                        '(a git worktree), when not --root')
    parser.add_argument('--json', action='store_true', help='next: print the step as JSON')
    parser.add_argument('--no-brief', action='store_true', help='next: leave the brief out (state only)')
    parser.add_argument('--no-checks', action='store_true', help='next: do not run the phase checks')
    parser.add_argument('--lens', default='', help='review: comma-separated lenses from .agents/reviews/')
    parser.add_argument('--lenses', action='store_true', help='review: list the lenses and when to use each')
    parser.add_argument('--to', help='copy: an empty or new directory outside the repository')
    parser.add_argument('--from', dest='source', help='copy: where the code is, if not --root (a git worktree)')
    args = parser.parse_args(argv)
    try:
        if args.kind == 'phase':
            print(phase_brief(args.root, args.feature_id, args.phase, args.workdir))
        elif args.kind == 'next':
            import build_loop
            step = build_loop.next_phase(args.root, args.feature_id, args.workdir, not args.no_checks, not args.no_brief)
            print(json.dumps(step, indent=2, ensure_ascii=False) if args.json else build_loop.say(step))
        elif args.kind == 'copy':
            if args.workdir and not args.source:
                raise ValueError('copy takes the worktree as --from {0}; --workdir names the copy for '
                                 'review-brief, and without --from the copy would hold the main tree'.format(args.workdir))
            print(review_copy(args.root, args.to, args.source, args.feature_id))
        elif args.lenses:
            print(lens_list(args.root))
        else:
            wanted = [name.strip() for name in args.lens.split(',') if name.strip()]
            print(review_brief(args.root, args.feature_id, args.workdir, wanted))
            events.emit(args.root, 'review started', log={'feature': _feature(Path(args.root), args.feature_id).get('id')})
    except (ValueError, OSError) as error:
        name = 'next-phase' if args.kind == 'next' else '{}-brief'.format(args.kind)
        print('[FAIL] {}: {}'.format(name, error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
