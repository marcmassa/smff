#!/usr/bin/env python3
"""The R<n> ↔ test table of a feature, read from the names of the tests in the files its own
commits changed, so that closing a feature does not need anyone to collect it by hand."""

import argparse
from pathlib import Path
import re
import subprocess
import sys

from session_brief import _read
from work_brief import _feature, _spec_dir, requirements

DEFINED = re.compile(r'\b(?:fn|def|func)\s+((?:test_?)?(?:[a-z]\d+_)*r\d+_\w*)', re.I)
TITLED = re.compile(r'''\b(?:it|test)\s*\(\s*['"`]((?:R\d+\b[\s,/&:+–—-]*)+[^'"`\n]*)''')
NUMBER = re.compile(r'(?<![a-z0-9])r(\d+)(?=_|\b)', re.I)
SECTION = '## Traceability R<n> ↔ test'
ROW = re.compile(r'^\|\s*R(\d+)\s*\|(.*)\|\s*$')
LOOSE = re.compile(r'^\|\s*(?:\*\*|__)?R\d+\b(?:\*\*|__)?\s*\|(.*)\|\s*$')
SKIP = {'.git', 'node_modules', 'target', 'dist', 'build', '.venv', 'venv', '__pycache__'}
LARGEST = 2 * 1024 * 1024


class Refused(ValueError):
    """`--write` would replace a table with one that names far fewer tests."""


def _git(workdir, *args):
    result = subprocess.run(['git', *args], cwd=str(workdir), capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else None


def _merged_in(workdir, base):
    """Files that merges on the first-parent line of base..HEAD brought in from a side branch.

    After `git merge --no-ff feat/x` on main, that merge is the only first-parent commit that
    holds the feature: what it brought in is `git diff <merge>^1 <merge>`. A merge whose side is
    the integration line itself (main merged into the feature branch) brings in other work and
    is left out: its side is an ancestor of `base` or a first-parent commit of main or master.
    """
    merges = (_git(workdir, 'rev-list', '--first-parent', '--merges', '--parents', '{}..HEAD'.format(base)) or '')
    merges = [line.split() for line in merges.splitlines() if line.strip()]
    if not merges:
        return []
    mainline = set()
    for candidate in ('main', 'master'):
        listed = _git(workdir, 'rev-list', '--first-parent', candidate, '--not', base)
        if listed is not None:
            mainline.update(listed.split())
    names = []
    for commit, first, *sides in merges:
        if all(side in mainline or subprocess.run(['git', 'merge-base', '--is-ancestor', side, base], cwd=str(workdir),
                                                  capture_output=True).returncode == 0 for side in sides):
            continue
        names += (_git(workdir, 'diff', '--name-only', first, commit) or '').splitlines()
    return names


def changed_files(workdir, base=None, everything=False):
    """The files the feature's own commits (and the uncommitted work) touched. A merge counts only
    when it brings in a side branch, as merging the feature into main does (`_merged_in`)."""
    workdir = Path(workdir)
    if _git(workdir, 'rev-parse', '--git-dir') is None:
        return sorted(str(path.relative_to(workdir)) for path in workdir.rglob('*')
                      if path.is_file() and not SKIP.intersection(path.relative_to(workdir).parts))
    if everything:
        names = (_git(workdir, 'ls-files') or '').splitlines()
    else:
        if base is None:
            for candidate in ('main', 'master'):
                found = _git(workdir, 'merge-base', 'HEAD', candidate)
                if found:
                    base = found.strip()
                    break
            if base and base == (_git(workdir, 'rev-parse', 'HEAD') or '').strip():
                raise ValueError('HEAD is already merged into {}: run trace in the feature branch before the '
                                 'merge, or pass --base <the commit it started from>'.format(candidate))
        names = []
        if base:
            names += (_git(workdir, 'log', '--first-parent', '--no-merges', '--format=', '--name-only',
                           '{}..HEAD'.format(base)) or '').splitlines()
            names += _merged_in(workdir, base)
        names += (_git(workdir, 'diff', '--name-only', 'HEAD') or '').splitlines()
        names += (_git(workdir, 'ls-files', '--others', '--exclude-standard') or '').splitlines()
    return sorted({name for name in names if name and (workdir / name).is_file()})


def named_tests(workdir, files):
    """{number: {'file::test'}} for every test whose name or title starts with R<n>."""
    found = {}
    for name in files:
        path = Path(workdir) / name
        if path.stat().st_size > LARGEST:
            continue
        text = path.read_text(errors='ignore')
        for test in DEFINED.findall(text):
            head = re.match(r'(?:test_?)?((?:[a-z]\d+_)+)', test, re.I).group(1)
            for number in NUMBER.findall(head):
                found.setdefault(int(number), set()).add('{}::{}'.format(name, test))
        for title in TITLED.findall(text):
            lead = re.match(r'((?:R\d+\b[\s,/&:+–—-]*)+)', title).group(1)
            for number in NUMBER.findall(lead):
                found.setdefault(int(number), set()).add('{}::{}'.format(name, title.strip()))
    return found


def _section(text):
    """(start, end) offsets of the table's section: from its heading line to the next heading of
    level 1 or 2; None when the log has none."""
    offset, start = 0, None
    for line in text.splitlines(True):
        if start is None and line.strip().lower() == SECTION.lower():
            start = offset
        elif start is not None and re.match(r'#{1,2}\s', line):
            return start, offset
        offset += len(line)
    return None if start is None else (start, len(text))


def _kept(text):
    """The rows of an earlier table, to keep what was written by hand where no name says the R."""
    found, kept = _section(text), {}
    for line in (text[found[0]:found[1]] if found else '').splitlines():
        row = ROW.match(line.strip())
        if row and row.group(2).strip() not in ('', '—'):
            kept[int(row.group(1))] = row.group(2).strip()
    return kept


def _names(lines):
    """How many tests the requirement rows of a table name: each `code span`, or one for a row whose
    cells hold something else. Rows are read loosely (`| **R1** |` too), so that a table `_kept`
    cannot parse still counts for what it holds."""
    total = 0
    for line in lines:
        row = LOOSE.match(line.strip())
        if row:
            cells = [cell.strip() for cell in row.group(1).split('|')]
            total += sum(len(re.findall(r'`[^`]+`', cell)) for cell in cells) or int(
                any(cell not in ('', '—', '-') for cell in cells))
    return total


def trace(root, feature_id=None, workdir=None, base=None, everything=False, write=False, force=False):
    root = Path(root)
    feature = _feature(root, feature_id)
    numbers = sorted(requirements(_read(_spec_dir(root, feature) / 'requirements.md') or ''))
    if not numbers:
        raise ValueError('{} defines no R<n>'.format(feature.get('name')))
    workdir = Path(workdir or root)
    files = changed_files(workdir, base, everything)
    found = named_tests(workdir, files)
    notes = root / 'progress' / 'impl_{}.md'.format(feature.get('name'))
    existing = _read(notes) or ''
    kept = _kept(existing)
    rows = [SECTION, '', 'From the names of the tests in the files this feature changed (`trace`); a row no',
            'test name covers keeps what was written in it by hand.', '', '| R | Tests |', '|---|---|']
    missing = []
    for number in numbers:
        cell = '<br>'.join('`{}`'.format(test) for test in sorted(found.get(number, ()))) or kept.get(number)
        if not cell:
            missing.append(number)
        rows.append('| R{} | {} |'.format(number, cell or '—'))
    named = sum(1 for number in numbers if found.get(number))
    lines = ['trace: {} — {} requirements, {} with a named test, {} tests in {} files'.format(
        feature.get('id'), len(numbers), named, sum(len(tests) for tests in found.values()), len(files))]
    lines.append('without a test: ' + (', '.join('R{}'.format(n) for n in missing) if missing else 'none'))
    if write:
        section = _section(existing)
        before = _names(existing[section[0]:section[1]].splitlines()) if section else 0
        after = _names(rows)
        if section and before and after * 2 < before and not force:
            raise Refused('\n'.join(lines + [
                'not written: the table in {} names {} tests and the new one only {}, from {} changed files. '
                'Check --base (after a merge: main as it was before the merge), or pass --force to replace '
                'the table anyway.'.format(notes.relative_to(root), before, after, len(files))]))
        table = '\n'.join(rows) + '\n'
        if section:
            rest = existing[section[1]:]
            existing = existing[:section[0]] + table + ('\n' + rest if rest else '')
        else:
            existing = (existing.rstrip() + '\n\n' if existing.strip() else '') + table
        notes.parent.mkdir(parents=True, exist_ok=True)
        notes.write_text(existing)
    if write:
        lines.append('written to ' + str(notes.relative_to(root)))
    else:
        lines += [''] + rows
    return '\n'.join(lines), missing


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default='.')
    parser.add_argument('--feature-id')
    parser.add_argument('--workdir', help='where the code is (a worktree); default the root')
    parser.add_argument('--base', help='the commit the feature started from; default its merge base with main')
    parser.add_argument('--all', action='store_true', help='read every tracked file, not only the changed ones')
    parser.add_argument('--write', action='store_true', help='replace the table in progress/impl_<name>.md')
    parser.add_argument('--force', action='store_true', help='write even a table that names far fewer tests '
                        'than the one it replaces')
    args = parser.parse_args(argv)
    try:
        report, missing = trace(args.root, args.feature_id, args.workdir, args.base, args.all, args.write, args.force)
    except Refused as refused:
        print(refused, file=sys.stderr)
        return 2
    except (ValueError, OSError) as error:
        print('[FAIL] trace: {}'.format(error), file=sys.stderr)
        return 1
    print(report)
    return 1 if missing else 0


if __name__ == '__main__':
    sys.exit(main())
