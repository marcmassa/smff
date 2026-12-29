#!/usr/bin/env python3
"""How the inventory of an install begins (see inventory.py); standard library only.

    install_record.py create ROOT           `export` records a fresh install
    install_record.py adopt ROOT RELEASE    an install that predates inventories gets one: `inventory-adopt`, and `update-adopt`
"""
import json
from pathlib import Path
import sys

from inventory import INVENTORY, LEGACY, declared, digest, load, payload

# Created once at install and owned by the project afterwards; an update never replaces them.
SEED_FILES = {'feature_list.json', 'PROJECT.md', 'DESIGN.md', 'README.md', 'LICENSE', 'SECURITY.md',
              '.gitignore', '.agents/agentic.json'}
SEED_PREFIXES = ('progress/', 'steering/', 'examples/',
                 # Scaffolds a project replaces with its own roles and hooks during /init.
                 '.agents/subagents/architect-qa/', '.agents/subagents/harness/', '.agents/subagents/spec-author/',
                 '.agents/subagents/implementer/', '.agents/subagents/reviewer/',
                 '.agents/subagents/templates/', 'hooks/on-')


def ownership(relative):
    if relative in SEED_FILES or relative.startswith(SEED_PREFIXES):
        return 'seed'
    # Synced skills come from the registry (sync-skills.sh), not from a framework release.
    if relative.startswith('.agents/skills/') and relative.count('/') > 2:
        return 'seed'
    if relative.startswith('specs/') and relative != 'specs/README.md' \
            and not relative.startswith('specs/templates/'):
        return 'seed'
    return 'framework'


def _document(framework_version, files):
    formats = declared()['formats']
    return {'format_version': formats['inventory']['current'],
            'framework_version': framework_version,
            'manifest_format': formats['manifest']['current'],
            'work_record_format': formats['work_record']['current'],
            'files': files}


def _write(root, document):
    target = Path(root) / INVENTORY
    if target.parent.is_symlink() or target.is_symlink():
        raise ValueError('.harness must not be a symlink')
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(document, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def create(root):
    """Record a fresh install: every installed file, its owner class, and its baseline digest."""
    root = Path(root).resolve()
    if (root / INVENTORY).exists():
        raise ValueError(INVENTORY + ' already exists; an install is recorded once')
    files = {relative: {'sha256': digest(root / relative), 'ownership': ownership(relative)} for relative in payload(root)}
    version = declared()['framework_version']
    _write(root, _document(version, files))
    return {'created': INVENTORY, 'framework_version': version, 'files': len(files)}


def adopt(root, release_root, known=None):
    """Give an install that predates inventories one, judged against a known release tree.

    A file identical to the release is owned with that baseline. `known` maps a
    path to the digests of its earlier published versions: a file equal to one
    of them is an untouched older release, owned with its current digest, and
    updates may replace it. Any other file cannot be told apart from a local
    edit, so it is recorded as uncertain (no baseline) and every later update
    treats it as a conflict. A starter file is the project's: a changed one has
    no baseline either. Files the release does not ship are not recorded.
    """
    root, release_root = Path(root).resolve(), Path(release_root).resolve()
    if (root / INVENTORY).exists():
        raise ValueError(INVENTORY + ' already exists; adoption applies only to installs without one')
    release = load(release_root)
    if release is None:
        raise ValueError('the release tree has no {}; pass a directory produced by '
                         './.agents/bootstrap.sh export'.format(INVENTORY))
    if not declared()['update_from'].get('legacy_adoption'):
        raise ValueError('this framework release does not support legacy adoption')
    files, matched, earlier, uncertain = {}, 0, 0, 0
    for relative, entry in sorted(release['files'].items()):
        path = root / relative
        if path.is_symlink() or not path.is_file():
            continue
        current = digest(path)
        if entry['ownership'] == 'seed':  # the project's own from the start: not judged; a changed one has no baseline
            current = current if current in (entry['sha256'], *(known or {}).get(relative, ())) else None
        elif current == entry['sha256']:
            matched += 1
        elif current in (known or {}).get(relative, ()):
            earlier += 1
        else:
            uncertain += 1
            current = None
        files[relative] = {'sha256': current, 'ownership': entry['ownership']}
    if not files:
        raise ValueError('no file of this project matches the release; is this an SMFF install?')
    _write(root, dict(_document(LEGACY, files), adopted={
        'compared_with': release['framework_version'], 'matched': matched,
        'earlier_release': earlier, 'uncertain': uncertain}))
    return {'created': INVENTORY, 'framework_version': LEGACY, 'matched': matched,
            'earlier_release': earlier, 'uncertain': uncertain}


if __name__ == '__main__':
    try:
        print(json.dumps({'create': create, 'adopt': adopt}[sys.argv[1]](*sys.argv[2:]), sort_keys=True))
    except (ValueError, OSError, KeyError) as error:
        print('[FAIL] versions: {}'.format(error), file=sys.stderr)
        sys.exit(1)
