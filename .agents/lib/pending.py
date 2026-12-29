#!/usr/bin/env python3
"""What is left to write in a new project; standard library only, read-only.

`export` writes documents made of headings and markers. A marker, `<!-- smff:write <instruction> -->` alone on a
line, says what to write in its place. Text about markers in any other file is not a marker.
"""
import argparse
import json
from pathlib import Path
import re
import sys

import inventory

BRIEF, FEATURES = 'PROJECT.md', 'feature_list.json'
SECTIONED = (BRIEF, 'DESIGN.md')  # here a heading with no text under it is a place to write too
WORD = 'smff:write'
MARKER = re.compile(r'^\s*<!--\s*' + WORD + r'(?=\s|-->)(.*?)-->\s*$')
HEADING = re.compile(r'^ {0,3}(#{1,6})(?:\s+(\S+(?:\s+\S+)*?))??(?:\s+#+)?\s*$')
FENCE = re.compile(r'^ {0,3}(`{3,}(?=[^`]*$)|~{3,})(.*)$')
COMMENT = re.compile(r'<!--.*?-->', re.S)
LETTER = re.compile(r'[^\W_]')  # of any alphabet, or a digit


def is_new(root):
    """Whether the project was installed with a brief: it has one, or its inventory lists it."""
    return (Path(root) / BRIEF).is_file() or BRIEF in (inventory.load(root) or {'files': ()})['files']


def _empty_sections(text):
    """(line, title) of each heading with no text before the next one of its level or higher. The text under a deeper
    heading counts, and so does a marker, which is a place itself; a comment, a rule or an empty code block does not."""
    found, above, fence = [], [], None
    shown = (COMMENT.sub(lambda comment: '\n' * comment.group().count('\n'), text[:text.rfind('-->') + 3]) + text[text.rfind('-->') + 3:]).split('\n')
    for number, (line, whole) in enumerate(zip(shown, text.split('\n')), 1):
        mark, heading = FENCE.match(line), None if fence else HEADING.match(line)
        if fence and mark and mark.group(1).startswith(fence) and not mark.group(2).strip():
            fence = None
        elif mark and not fence:
            fence = mark.group(1)
        elif heading:
            level = len(heading.group(1))
            found += [section for section in above if section[0] >= level]
            above = [section for section in above if section[0] < level] + [[level, number, heading.group(2), False]]
        elif LETTER.search(line) or MARKER.match(whole):
            for section in above:
                section[3] = True
    return [(number, title or '') for _level, number, title, written in found + above if not written]


def _document(path, sectioned):
    text = path.read_text(encoding='utf-8', errors='replace')
    markers = ((number, MARKER.match(line)) for number, line in enumerate(text.split('\n'), 1))
    found = [(number, marker.group(1).strip() or 'Write this part') for number, marker in markers if marker]
    if sectioned:
        found += [(line, 'Write the section "{}": it is empty'.format(title)) for line, title in _empty_sections(text)]
    return sorted(found)


def _features(path):
    text = path.read_text(encoding='utf-8')
    try:
        data = json.loads(text)
        name, features, found = str(data.get('project') or ''), data.get('features'), []
    except (ValueError, AttributeError) as error:
        raise ValueError('{} is not a JSON object: {}'.format(FEATURES, error))
    if name.startswith(WORD):
        found.append(('project', name[len(WORD):].strip() or "The project's name"))
    if not features:
        found.append(('features', 'Add the first features of ' + BRIEF))
    return sorted((text[:max(text.find('"{}"'.format(key)), 0)].count('\n') + 1, what) for key, what in found)


def pending(root):
    """[(file, line, instruction)] of each place to write that is left. A file that is not there has none."""
    root = Path(root)
    names = [BRIEF, 'README.md', 'DESIGN.md'] + sorted('steering/' + path.name for path in root.glob('steering/*.md'))
    found = [(name, *place) for name in names if (root / name).is_file()
             for place in _document(root / name, name in SECTIONED)]
    return found + [(FEATURES, *place) for place in (_features(root / FEATURES) if (root / FEATURES).is_file() else ())]


def left(root, name=''):
    """`pending` of a new project, or of its file `name`, which must say something; nothing of any other project."""
    try:
        new = is_new(root)
    except ValueError:  # an inventory nobody can read: init refuses it and ./check.sh fails for it, as before
        new = False
    if new and name and not ((Path(root) / name).is_file() and (Path(root) / name).read_bytes().strip()):
        return [(name, 1, 'This file is missing or empty: restore it, or copy it from .agents/skeletons/ of SMFF')]
    return [place for place in pending(root) if name in ('', place[0])] if new else []


def main(argv=None):
    parser = argparse.ArgumentParser(prog='init --pending', description='List what is left to write; exit 1 if any is.')
    parser.add_argument('--root', default='.')
    parser.add_argument('--new', nargs='?', const='', metavar='FILE', help='nothing unless the project is new; one FILE')
    args = parser.parse_args(argv)
    try:
        places = pending(args.root) if args.new is None else left(args.root, args.new)
    except (ValueError, OSError) as error:
        print('[FAIL] init --pending: {}'.format(error), file=sys.stderr)
        return 1
    for place in places:
        print('{}:{}: {}'.format(*place))
    print('init: {} place{} to write'.format(len(places), '' if len(places) == 1 else 's') if places
          else 'init: nothing left to write')
    return 1 if places else 0


if __name__ == '__main__':
    sys.exit(main())
