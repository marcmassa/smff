#!/usr/bin/env python3
"""Symbolic links and the spec-directory rename (`spec-dirs`); standard library only.

A project may keep spec entries as links (`.kiro/specs/<name> -> ../../specs/<name>`) and may link
elsewhere into a spec directory. A link that is itself a legacy entry of a spec base is renamed like
a directory when its target is a directory, or a spec directory that moves. Every link in the
project (`.git` and `node_modules` aside, never followed) whose target is a renamed spec directory,
or a path inside one, is pointed at the new place: a relative link stays relative, an absolute one
absolute. The target is read from the link's text first, then, failing that, from the resolved path.
A link whose target lies in a spec base but is not a feature's spec directory (dangling, or a
directory no feature names) is reported and left alone; links elsewhere are not reported.
"""
import os
from pathlib import Path

import spec_paths

SKIP = {'.git', 'node_modules'}


def links(root):
    """Relative paths of every symbolic link under root, .git and node_modules aside."""
    root, found, pending = Path(root), [], [str(root)]
    while pending:
        try:
            items = list(os.scandir(pending.pop()))
        except OSError:
            continue
        for item in items:
            if item.is_symlink():
                found.append(item.path)
            elif item.is_dir(follow_symlinks=False) and item.name not in SKIP:
                pending.append(item.path)
    return sorted(Path(path).relative_to(root).as_posix() for path in found)


def under(path, mapping):
    """`path` with the old prefix it lies under replaced by the new one ({old: new}); None if under none."""
    for old, new in mapping.items():
        if path == old or path.startswith(old + '/'):
            return new + path[len(old):]
    return None


def _relative_to(path, prefixes):
    for prefix in prefixes:
        if path == prefix:
            return '.'
        if path.startswith(prefix.rstrip(os.sep) + os.sep):
            return Path(path[len(prefix.rstrip(os.sep)) + 1:]).as_posix()
    return None


def lexical(root, relative):
    """The root-relative path the link's text names, without following other links; None outside the root."""
    raw = os.readlink(str(Path(root) / relative))
    if os.path.isabs(raw):
        return _relative_to(os.path.normpath(raw), (str(root), os.path.realpath(str(root))))
    joined = os.path.normpath(os.path.join(os.path.dirname(relative), raw)).replace(os.sep, '/')
    return None if joined == '..' or joined.startswith('../') else joined


def _resolved(root, relative):
    return _relative_to(os.path.realpath(str(Path(root) / relative)), (os.path.realpath(str(root)),))


def settle(root, entries, moved):
    """Decide the link entries of a spec base: rename when the target is a directory or a moving spec directory."""
    moves = {entry['old']: entry['new'] for entry in entries if entry['state'] in moved}
    for entry in entries:
        if not entry.get('link') or entry['state'] != 'link':
            continue
        target = lexical(root, entry['old'])
        if (Path(root) / entry['old']).is_dir() or (target and under(target, moves)):
            entry['state'] = 'rename'
        else:
            entry['state'] = 'refused'
            entry['why'] = 'a link whose target is not a spec directory (-> {})'.format(
                os.readlink(str(Path(root) / entry['old'])))


def _spec_target(root, target, features):
    """True when `target` (root-relative) is not inside a spec base, or is a spec directory or path that exists."""
    for base in spec_paths.SPEC_BASES:
        if not target.startswith(base + '/'):
            continue
        name = target[len(base) + 1:].split('/')[0]
        path = Path(root) / target
        if not path.exists():
            return False
        folder = Path(root) / base / name
        return not folder.is_dir() or name == 'templates' or spec_paths.feature_for_dir(features, name) is not None
    return True


def plan(root, entries, moved, features):
    """(retarget, left): links whose target moves, and links into a spec base whose target is not a spec directory."""
    root = Path(root)
    moves = {entry['old']: entry['new'] for entry in entries if entry['state'] in moved}
    retarget, left = [], []
    for relative in links(root):
        raw = os.readlink(str(root / relative))
        target = lexical(root, relative)
        if target is None or under(target, moves) is None:
            resolved = _resolved(root, relative)
            target = resolved if resolved and under(resolved, moves) else target
        if target is not None and under(target, moves) is not None:
            retarget.append({'link': relative, 'raw': raw, 'target': target, 'absolute': os.path.isabs(raw)})
        elif target is not None and not _spec_target(root, target, features):
            left.append({'link': relative, 'raw': raw})
    return retarget, left


def destination(root, item, renames, moves):
    """(where the link is after the renames, the text it must hold); the text is None when its target no longer moves."""
    final = under(item['link'], renames) or item['link']
    target = under(item['target'], moves)
    if target is None:
        return final, None
    if item['absolute']:
        return final, str(Path(root) / target)
    return final, os.path.relpath(target, os.path.dirname(final) or '.').replace(os.sep, '/')


def apply(root, items, renames, moves):
    """Point each link at its new target. Returns ([(link, text)] retargeted, [(link, error)] failed)."""
    done, failed = [], []
    for item in items:
        final, text = destination(root, item, renames, moves)
        if text is None:
            continue
        path = Path(root) / final
        try:
            if os.readlink(str(path)) == text:
                continue
            os.unlink(str(path))
            os.symlink(text, str(path))
            done.append((final, text))
        except OSError as error:
            failed.append((final, str(error)))
    return done, failed
