#!/usr/bin/env python3
"""`spec-dirs`: rename legacy spec directories `<base>/<name>/` to `<base>/<ID>-<name>/`.

Standard library only. Without --migrate it is a dry run: each legacy directory, its new
name, the files that reference the old path, the links that point into it, and the source
lines that build a spec path themselves. With --migrate it renames every legacy directory
that has a feature entry (`git mv` when Git tracks it, a plain rename otherwise), points the
links at the new directories (spec_links.py), then rewrites the old path, as a whole path
token, in the text files of the project's own state and documentation; with --everywhere,
in every other text file Git tracks as well (spec_scope.py says which files, and which are
never touched). It refuses a rename whose target exists and is idempotent: a second run
finds nothing to do. Code that builds a spec path itself is listed, never rewritten.

A path rewritten inside an approved spec is a mechanical update the owner approved, not a
content change: those files are listed apart, and an approval recorded in feature_list.json
that matched the spec before the rewrite is bound to the rewritten bytes.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from approval import digest_from_spec_dir, task_structure_digest
import spec_links
import spec_paths
import spec_scope

SAFE_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
MOVED = ('rename', 'new')  # states whose old path is (or is about to be) gone
ARTIFACTS = ('requirements.md', 'design.md', 'tasks.md')


def _lexists(path):
    return path.exists() or path.is_symlink()


def _git(root, *args):
    return subprocess.run(['git', '-C', str(root)] + list(args), capture_output=True, text=True)


def _tracked(root, relative):
    """True when Git tracks at least one file under `relative`."""
    result = _git(root, 'ls-files', '-z', '--', relative)
    return result.returncode == 0 and bool(result.stdout.strip('\0'))


def _features(root):
    return [item for item in spec_paths.load_features(root)
            if all(isinstance(item.get(key), str) and SAFE_NAME.match(item[key]) for key in ('id', 'name'))]


def _bases(root):
    """The spec bases present, a base that is a link to another one (`.kiro/specs -> ../specs`) aside."""
    bases, seen = [], set()
    for base in sorted(spec_paths.SPEC_BASES, key=lambda base: (root / base).is_symlink()):  # real ones first
        real = os.path.realpath(str(root / base))
        if (root / base).is_dir() and real not in seen:
            bases.append(base)
            seen.add(real)
    return bases


def plan(root):
    """(entries, unmatched): one entry per spec directory of a feature, in either form, and the
    directories of a spec base that no feature names (`templates` aside)."""
    root = Path(root)
    entries, unmatched = [], []
    for base in _bases(root):
        folder = root / base
        claimed = {'templates'}
        for feature in _features(root):
            new, old = spec_paths.spec_dir_forms(feature, base)
            old_there, new_there = _lexists(root / old), _lexists(root / new)
            if not (old_there or new_there):
                continue
            claimed.update(Path(path).name for path in (new, old))
            link = (root / (old if old_there else new)).is_symlink()
            if old_there and new_there:
                state, why = 'refused', 'the target already exists'
            elif old_there and not link and not (root / old).is_dir():
                state, why = 'refused', 'not a plain directory'
            elif old_there:  # a link is settled below, once the moving directories are known
                state, why = 'link' if link else 'rename', 'git mv' if _tracked(root, old) else 'plain rename'
            else:
                state, why = 'new', ''
            entries.append({'feature': feature, 'old': old, 'new': new, 'state': state, 'why': why, 'link': link})
        unmatched += ['{}/{}'.format(base, path.name) for path in sorted(folder.iterdir())
                      if path.is_dir() and path.name not in claimed]
    spec_links.settle(root, entries, MOVED)
    return entries, unmatched


def _pattern(root, entries):
    """`specs/<name>` as a whole path token, for every feature whose old path is gone or about to go.

    Not preceded by a path character (`myspecs/x` is another path) and not followed by one
    (`specs/x-old` and `specs/x.md` are other paths); a trailing `/` or sentence period is fine.
    A name whose old path still holds a directory that stays (`specs/templates`) is never rewritten.
    Returns (compiled pattern or None, {name: '<ID>-<name>'}).
    """
    leaving = {entry['old'] for entry in entries if entry['state'] == 'rename'}
    targets = {entry['feature']['name']: spec_paths.spec_dir_name(entry['feature'])
               for entry in entries if entry['state'] in MOVED}
    for name in list(targets):
        if any(_lexists(root / base / name) and '{}/{}'.format(base, name) not in leaving for base in _bases(root)):
            del targets[name]
    if not targets:
        return None, {}
    names = sorted(targets, key=len, reverse=True)
    return re.compile(r'(?<![\w.-])specs/({})(?![\w-]|\.\w)'.format('|'.join(map(re.escape, names)))), targets


def _record(root, feature):
    try:
        value = json.loads((root / 'progress/work' / (feature['name'] + '.json')).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _approved(root, feature):
    """A human approved the spec: implementation started, or an approval is recorded."""
    if feature.get('sdd') is False:
        return False
    return (feature.get('status') in ('in_progress', 'done') or bool(feature.get('spec_approval'))
            or bool(_record(root, feature).get('approval')))


def _inside(relative, folders):
    return any(relative.startswith(folder + '/') for folder in folders)


def _digests(folder):
    try:
        return {'spec_digest': digest_from_spec_dir(folder),
                'task_digest': task_structure_digest((folder / 'tasks.md').read_bytes())}
    except OSError:
        return None


def _bound_approvals(root, entries):
    """Approvals in feature_list.json that match their spec before the rewrite: {id: (new dir, digests)}."""
    bound = {}
    for entry in entries:
        approval = entry['feature'].get('spec_approval')
        if entry['state'] not in MOVED or not isinstance(approval, dict):
            continue
        digests = _digests(root / (entry['old'] if entry['state'] == 'rename' else entry['new']))
        if digests and all(approval.get(key) == value for key, value in digests.items()):
            bound[entry['feature']['id']] = (entry['new'], digests)
    return bound


def _rebind(root, bound):
    """The digests recorded for an approved spec follow its mechanical path update."""
    path, rebound = root / 'feature_list.json', []
    text = path.read_text(encoding='utf-8')
    for identifier, (new, before) in sorted(bound.items()):
        after = _digests(root / new)
        if after is None or after == before:
            continue
        for key in before:
            text = text.replace('"{}"'.format(before[key]), '"{}"'.format(after[key]))
        rebound.append(identifier)
    if rebound:
        path.write_text(text, encoding='utf-8')
    return rebound


def _record_approvals_to_renew(root, entries, touched, bound):
    """Features whose approval lives in a work record and whose spec artifacts the rewrite changed."""
    renew = []
    for entry in entries:
        feature = entry['feature']
        if entry['state'] not in MOVED or feature['id'] in bound or not _record(root, feature).get('approval'):
            continue
        if any(relative in touched for relative in ('{}/{}'.format(entry['new'], name) for name in ARTIFACTS)):
            renew.append(feature['id'])
    return renew


def _rename(root, entry):
    """None on success, else the reason."""
    if entry['why'] == 'git mv':
        result = _git(root, 'mv', entry['old'], entry['new'])
        return (result.stderr or result.stdout).strip() or 'git mv failed' if result.returncode else None
    try:
        os.rename(str(root / entry['old']), str(root / entry['new']))
    except OSError as error:
        return str(error)
    return None


def _listing(files, relatives, name, approved):
    """One line per file that references the old path of `name`, with how many times."""
    return ['    {}{} ({})'.format(relative, ' [approved spec]' if _inside(relative, approved) else '',
                                   files[relative][1].count(name)) for relative in sorted(relatives)]


def _entry_lines(entries, files, approved, migrate):
    by_name, listed, lines = {}, set(), []
    for relative, (_content, matches) in files.items():
        for name in matches:
            by_name.setdefault(name, set()).add(relative)
    for entry in entries:
        old, new, state, name = entry['old'], entry['new'], entry['state'], entry['feature']['name']
        citing = by_name.get(name, set()) if name not in listed else set()
        slash = '' if entry['link'] else '/'
        if state == 'rename':
            lines.append('{} {}{old}{slash} -> {new}{slash} ({}, {})'.format(
                'renamed' if migrate else 'rename', 'link ' if entry['link'] else '', entry['feature']['id'],
                entry['why'], old=old, new=new, slash=slash))
            if not (migrate or name in listed):
                lines += _listing(files, citing, name, approved) or ['    no file references ' + old]
        elif state == 'new':
            lines.append('already new {}{}'.format(new, slash) + ('; the old path is still referenced in:'
                                                                if citing and not migrate else ''))
            if not migrate:
                lines += _listing(files, citing, name, approved)
        else:
            lines.append('{} {}{slash} -> {}{slash}: {}'.format('not renamed' if state == 'failed' else 'refused',
                                                              old, new, entry['why'], slash=slash))
        listed.add(name)
    return lines


def _report_lines(left, outside, dynamic, migrate, everywhere):
    """The links left alone, the references outside the default scope and the code that builds spec paths."""
    lines = []
    if left:
        lines.append('links into a spec base whose target is not a spec directory (left alone):')
        lines += ['    {} -> {}'.format(item['link'], item['raw']) for item in left]
    if outside and not (migrate and everywhere):
        lines.append('outside the default scope ({}):'.format(
            'not rewritten; --everywhere rewrites them' if migrate else 'only --everywhere rewrites these'))
        lines += ['    {} ({})'.format(relative, len(outside[relative][1])) for relative in sorted(outside)]
    if dynamic:
        lines.append('builds spec paths itself — needs a manual change:')
        lines += ['    {}:{}: {}'.format(relative, number, code[:120]) for relative, number, code in dynamic]
    return lines


def _rewrite(root, files, pattern, targets):
    for relative, (content, _matches) in sorted(files.items()):
        updated = pattern.sub(lambda match: 'specs/' + targets[match.group(1)], content)
        (root / relative).write_text(updated, encoding='utf-8')
    return sorted(files)


def run(root, migrate=False, everywhere=False):
    """Return (exit code, report lines). Exit 0 when every legacy directory was renamed or was already new
    and every link that needed it was retargeted (in a dry run: when no rename would be refused)."""
    root = Path(root).resolve()
    entries, unmatched = plan(root)
    approved = set()
    for entry in entries:
        if entry['state'] in MOVED and _approved(root, entry['feature']):
            approved.update((entry['old'], entry['new']))
    bound = _bound_approvals(root, entries) if migrate else {}
    retarget, left = spec_links.plan(root, entries, MOVED, spec_paths.load_features(root))
    if migrate:
        for entry in entries:
            error = _rename(root, entry) if entry['state'] == 'rename' else None
            if error:
                entry['state'], entry['why'] = 'failed', error
    renames = {entry['old']: entry['new'] for entry in entries if entry['state'] == 'rename'}
    moves = {entry['old']: entry['new'] for entry in entries if entry['state'] in MOVED}
    relinked, unlinked = spec_links.apply(root, retarget, renames, moves) if migrate else ([], [])
    pattern, targets = _pattern(root, entries)
    inside = spec_scope.default_files(root)
    files = spec_scope.references(root, pattern, inside)
    outside = spec_scope.references(root, pattern, spec_scope.outside_files(
        root, {path.relative_to(root).as_posix() for path in inside}))

    lines = ['spec-dirs: {} — spec directories are named <ID>-<name>{}'.format(
        root, '' if migrate else ' (dry run: nothing changes; --migrate applies it)')]
    lines += _entry_lines(entries, files, approved, migrate)
    lines += ['left {}/: no feature in feature_list.json has this directory'.format(folder) for folder in unmatched]
    counts = {state: sum(1 for entry in entries if entry['state'] == state) for state in MOVED + ('refused', 'failed')}
    failures = counts['refused'] + counts['failed']
    dynamic = spec_scope.dynamic_sites(root) if counts['rename'] or files or outside else []
    command = './.agents/bootstrap.sh spec-dirs --migrate'
    if not migrate:
        if retarget:
            lines.append('links into a renamed spec directory (pointed at the new one, kept relative):')
            for item in retarget:
                final, text = spec_links.destination(root, item, renames, moves)
                lines.append('    {} -> {} becomes {} -> {}'.format(item['link'], item['raw'], final, text))
        lines += _report_lines(left, outside, dynamic, migrate, everywhere)
        inside_approved = sum(1 for relative in files if _inside(relative, approved))
        lines += ['', 'summary: {} to rename, {} already new, {} refused; {} files reference an old path{}{}{}'.format(
            counts['rename'], counts['new'], failures, len(files),
            ' ({} inside approved specs)'.format(inside_approved) if inside_approved else '',
            ', {} more outside the default scope'.format(len(outside)) if outside else '',
            '; {} links to retarget'.format(len(retarget)) if retarget else '')]
        work = counts['rename'] or files or retarget
        if work or (outside and everywhere):
            lines.append('apply with: ' + command + (' --everywhere' if everywhere and outside else ''))
        if outside and not everywhere:
            lines.append('{}rewrite the files outside the default scope with: {} --everywhere'.format(
                'also ' if work else '', command))
        return (1 if failures else 0), lines

    rewritten = _rewrite(root, files, pattern, targets)
    rewritten_outside = _rewrite(root, outside, pattern, targets) if everywhere else []
    in_approved = [relative for relative in rewritten if _inside(relative, approved)]
    rebound = _rebind(root, bound)
    renew = _record_approvals_to_renew(root, entries, set(in_approved), bound)
    lines += _report_lines(left, outside, dynamic, migrate, everywhere)
    lines.append('')
    lines.append('summary: {} renamed, {} already new, {} refused; references rewritten in {} files{}'.format(
        counts['rename'], counts['new'], failures + len(unlinked), len(rewritten) + len(rewritten_outside),
        '; {} links retargeted'.format(len(relinked)) if relinked else ''))
    lines += ['  rewritten: ' + relative for relative in rewritten if relative not in in_approved]
    lines += ['  rewritten outside the default scope: ' + relative for relative in rewritten_outside]
    lines += ['  retargeted: {} -> {}'.format(link, text) for link, text in relinked]
    lines += ['  not retargeted: {}: {}'.format(link, error) for link, error in unlinked]
    if in_approved:
        lines.append('  path updates inside approved specs (mechanical, approved by the owner; not a content change):')
        lines += ['    ' + relative for relative in in_approved]
    if rebound:
        lines.append('  approval digests in feature_list.json follow the path update: ' + ', '.join(rebound))
    if renew:
        lines.append('  a work-record approval binds the spec as it was before the path update; renew it with '
                     'workflow-approve: ' + ', '.join(renew))
    return (1 if failures or unlinked else 0), lines


def main(argv=None):
    parser = argparse.ArgumentParser(prog='spec-dirs', description=(
        'Rename legacy spec directories <base>/<name>/ to <base>/<ID>-<name>/, point the links at them and '
        'rewrite the references to them. Without --migrate, a dry run that changes nothing.'))
    parser.add_argument('--root', default='.', help='project root (default: the current directory)')
    parser.add_argument('--migrate', action='store_true', help='rename and rewrite; without it, only report')
    parser.add_argument('--everywhere', action='store_true', help=(
        'also rewrite the references in every other text file Git tracks (source, tests, scripts)'))
    args = parser.parse_args(argv)
    root = Path(args.root)
    if not (root / 'feature_list.json').is_file():
        print('spec-dirs: {} has no feature_list.json'.format(root), file=sys.stderr)
        return 1
    code, lines = run(root, args.migrate, args.everywhere)
    print('\n'.join(lines))
    return code


if __name__ == '__main__':
    sys.exit(main())
