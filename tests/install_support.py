"""What an agent writes in a new project, written by a script: each place `init --pending` lists, and a first feature.

A test that initialises an export calls `complete` first. From a shell suite: python3 tests/install_support.py <project>
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.agents/lib'))

import pending  # noqa: E402

TEXT = 'Written for a test.'
FEATURE = {'id': 'FEAT-001', 'name': 'sample', 'title': 'Sample', 'description': 'A feature for a test.',
           'type': 'feat', 'status': 'pending', 'sdd': True, 'priority': 'P0', 'agent': 'implementer', 'sprint': 'S1'}


def fill_markers(root, text=TEXT):
    """Put `text` in the place of every marker, one line for one line, and name the project."""
    root = Path(root)
    for name, number, _instruction in pending.pending(root):
        path = root / name
        if name == pending.FEATURES:
            data = json.loads(path.read_text(encoding='utf-8'))
            if data['project'].startswith(pending.WORD):
                path.write_text(json.dumps(dict(data, project='sample'), indent=2) + '\n', encoding='utf-8')
            continue
        lines = path.read_text(encoding='utf-8').split('\n')
        if not pending.MARKER.match(lines[number - 1]):
            raise AssertionError('{}:{} is an empty section, not a marker'.format(name, number))
        lines[number - 1] = text
        path.write_text('\n'.join(lines), encoding='utf-8')


def add_feature(root, **fields):
    """Add a pending feature to the list."""
    path = Path(root) / pending.FEATURES
    data = json.loads(path.read_text(encoding='utf-8'))
    data['features'].append(dict(FEATURE, **fields))
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')


def complete(root, **fields):
    """Leave nothing to write: the markers filled, and one feature with these fields."""
    fill_markers(root)
    add_feature(root, **fields)
    left = pending.pending(root)
    if left:
        raise AssertionError('still to write: {}'.format(left))


if __name__ == '__main__':
    complete(sys.argv[1])
