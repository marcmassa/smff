#!/usr/bin/env python3
"""Remove the framework from an installed project, by inventory.

Only framework-owned files that still equal their installed baseline are
removed. A file the project changed, a project-owned (seed) file, and anything
the inventory does not list are kept and reported. Git configuration, hooks
configuration, and generated adapters are not touched: remove adapters first
with `bootstrap.sh clean --all`. Every removed file is backed up, and
`update-restore` puts it back; one that fails removes nothing. Standard library only.
"""
from pathlib import Path
import shutil

import inventory
from inventory import INVENTORY
import update_journal
from update_files import sealed, shown
from update_journal import BACKUPS, RECORD as GENERATED, _state, refuse_interrupted, run


def plan_removal(root):
    """What a removal would do. Reads only."""
    root = Path(root).resolve()
    document = inventory.load(root)
    if document is None:
        raise ValueError('the project has no {}; nothing is known to be framework-owned'.format(INVENTORY))
    refuse_interrupted(root)
    actions = []
    for relative, entry in sorted(document['files'].items()):
        current, blocked = _state(root, relative)
        if blocked:
            action, reason = 'keep', blocked
        elif entry['ownership'] == 'seed':
            action, reason = 'keep', 'project-owned'
        elif current is None:
            action, reason = 'gone', 'already absent'
        elif entry['sha256'] is None:
            action, reason = 'keep', 'accepted, and still yours: update-apply did not replace it' if 'accepted' in entry else 'uncertain baseline (legacy adoption)'
        elif current != entry['sha256']:
            action, reason = 'keep', 'changed locally'
        else:
            action, reason = 'remove', 'unchanged since install'
        actions.append({'path': relative, 'action': action, 'reason': reason, 'current': current})
    return sealed({'framework_version': document['framework_version'], 'actions': actions})


def apply_removal(root, plan_digest):
    """Remove exactly what the reviewed plan listed, after backing it up, or nothing if something fails."""
    root = Path(root).resolve()
    with update_journal._turn(root) as turn:
        plan = plan_removal(root)
        if plan['plan_digest'] != plan_digest:
            raise ValueError('the project changed since the removal plan was reviewed; run update-remove again')
        work = [dict(item, new=None) for item in plan['actions'] if item['action'] == 'remove']
        removed = [item['path'] for item in work]
        record, blocked = _state(root, GENERATED)
        if record and not blocked:  # a later install must not take for generated what the team puts there
            work.append({'path': GENERATED, 'action': 'remove', 'current': record, 'new': None})
        identifier = 'remove-' + plan_digest[:12]
        document = inventory.load(root)
        for item in plan['actions']:
            if item['action'] in ('remove', 'gone'):
                document['files'].pop(item['path'], None)
        document['removed'] = identifier

        def prune(_folder, _journal, _turn):
            for path in removed:
                _prune_empty_parents(root, path)
        journal = run(root, None, {'id': identifier, 'from': plan['framework_version'], 'to': 'removed'}, work, document, turn, last=prune)
    return {'removed': len(removed), 'backup': '{}/{}'.format(BACKUPS, journal['id']),
            'kept': [{'path': item['path'], 'reason': item['reason']} for item in plan['actions'] if item['action'] == 'keep']}


def _prune_empty_parents(root, relative):
    """Remove directories the removal left empty, never the root or .harness."""
    folder = (root / relative).parent
    while folder != root and root in folder.parents and folder.name != '.harness':
        cache = folder / '__pycache__'
        # An interpreter cache is the only thing the framework leaves behind at run time.
        if cache.is_dir() and not cache.is_symlink() and [p.name for p in folder.iterdir()] == ['__pycache__']:
            shutil.rmtree(str(cache), ignore_errors=True)
        try:
            folder.rmdir()
        except OSError:
            return
        folder = folder.parent


def render_plan(plan):
    counts = {}
    lines = ['remove framework {}'.format(plan['framework_version'])]
    for item in plan['actions']:
        counts[item['action']] = counts.get(item['action'], 0) + 1
        if item['action'] == 'keep' and item['reason'] != 'project-owned':
            lines.append('  keep     {}  ({})'.format(item['path'], item['reason']))
    lines.append('summary: ' + ', '.join('{} {}'.format(counts[name], name) for name in sorted(counts)))
    lines.append('Project-owned files, files changed locally, and anything outside the inventory stay.')
    lines.append('plan digest: ' + plan['plan_digest'])
    return '\n'.join(map(shown, lines))
