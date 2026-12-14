#!/usr/bin/env python3
"""Where a feature's spec lives; standard library only. Every module that needs it asks here.

A spec directory is named after the feature's entry in feature_list.json: its ID, a
hyphen and its name, under a spec base (`specs/FEAT-010-web-foundation/`). Projects
created before that rule hold `<base>/<name>/`; that legacy form is still found, and a
gate still accepts it, only while the new one does not exist. `spec-dirs --migrate`
(spec_migrate.py) renames legacy directories.
"""
import argparse
import json
from pathlib import Path
import sys

SPEC_BASES = ('specs', '.kiro/specs')
PRIMARY_BASE = SPEC_BASES[0]


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def spec_dir_name(feature):
    """`<ID>-<name>`, the directory name of a feature's spec."""
    if not (_text(feature.get('id')) and _text(feature.get('name'))):
        raise ValueError('a spec directory needs the feature id and name from feature_list.json')
    return '{}-{}'.format(feature['id'], feature['name'])


def dir_names(feature):
    """Names a feature's spec directory may have: the current form first, then the legacy one."""
    names = []
    if _text(feature.get('id')) and _text(feature.get('name')):
        names.append(spec_dir_name(feature))
    if _text(feature.get('name')) and feature['name'] not in names:
        names.append(feature['name'])
    return names


def spec_dir_relative(feature, base=PRIMARY_BASE):
    """`<base>/<ID>-<name>`: where a new spec is created."""
    return '{}/{}'.format(base, spec_dir_name(feature))


def spec_dir_forms(feature, base=PRIMARY_BASE):
    """(`<base>/<ID>-<name>`, `<base>/<name>`): the current form and the legacy one, relative."""
    return spec_dir_relative(feature, base), '{}/{}'.format(base, feature['name'])


def find_spec_dir(root, feature, bases=SPEC_BASES, marker=None):
    """The feature's existing spec directory, or None.

    The new form comes before the legacy one; within a form, the bases in order. With
    `marker` (e.g. 'tasks.md'), a directory counts only if it holds that file.
    """
    root = Path(root)
    for name in dir_names(feature):
        for base in bases:
            folder = root / base / name
            if (folder / marker).is_file() if marker else folder.is_dir():
                return folder
    return None


def resolve_spec_dir(root, feature, bases=SPEC_BASES, marker=None):
    """find_spec_dir, or the path a new spec gets under the first base."""
    found = find_spec_dir(root, feature, bases, marker)
    return found if found is not None else Path(root) / bases[0] / spec_dir_name(feature)


def _lexists(root, relative):
    path = Path(root) / relative
    return path.exists() or path.is_symlink()


def accepted_spec_dirs(root, feature, base=PRIMARY_BASE, exists=None):
    """The relative directories a gate accepts: the new form, and the legacy one while the new is absent.

    `exists(relative)` says whether a path exists (default: in the working tree, a symlink
    counts); the trusted verifier passes one that reads a Git revision instead.
    """
    exists = exists or (lambda relative: _lexists(root, relative))
    new, legacy = spec_dir_forms(feature, base)
    return (new,) if exists(new) else (new, legacy)


def gate_spec_dir(root, feature, base=PRIMARY_BASE, exists=None):
    """The one relative directory a gate judges: the legacy form only if it exists and the new one does not."""
    exists = exists or (lambda relative: _lexists(root, relative))
    accepted = accepted_spec_dirs(root, feature, base, exists)
    return accepted[1] if len(accepted) == 2 and exists(accepted[1]) else accepted[0]


def feature_for_dir(features, dirname):
    """The feature whose spec directory is called `dirname`, in either form; None if no entry has it."""
    items = [item for item in features or [] if isinstance(item, dict)]
    for item in items:
        if _text(item.get('id')) and _text(item.get('name')) and spec_dir_name(item) == dirname:
            return item
    for item in items:
        if item.get('name') == dirname:
            return item
    return None


def load_features(root):
    """Feature entries of feature_list.json; [] when it is missing or unreadable."""
    try:
        data = json.loads((Path(root) / 'feature_list.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    features = data.get('features') if isinstance(data, dict) else None
    return [item for item in features if isinstance(item, dict)] if isinstance(features, list) else []


def main(argv=None):
    parser = argparse.ArgumentParser(description='Print the spec directory of a feature (relative to the root).')
    parser.add_argument('--root', default='.')
    parser.add_argument('feature', help='feature id or name, as in feature_list.json')
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    found = [item for item in load_features(root) if args.feature in (item.get('id'), item.get('name'))]
    if not found:
        print('no feature {} in feature_list.json'.format(args.feature), file=sys.stderr)
        return 1
    print(resolve_spec_dir(root, found[0]).relative_to(root).as_posix())
    return 0


if __name__ == '__main__':
    sys.exit(main())
