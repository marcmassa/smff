#!/usr/bin/env python3
"""Plan, apply, and restore a framework update in an installed project.

Run from the framework source against a project:

    plan     per-file plan, changing nothing, from the project's inventory
    apply    applies exactly the plan whose digest is given, or nothing; backs up first
    restore  undoes the last applied or interrupted update, or the one of --id with what was accepted after it
    keep     marks conflicting paths as project-owned (never updated again)
    accept   takes the release version of named conflicts, with backup
    adopt    gives a legacy project an inventory
    remove   removes unchanged framework files by inventory

Three-way rule: a file is replaced only if it still equals its installed
baseline. A locally changed, deleted, or uncertain file is a conflict and is
left alone; the incoming version is saved beside the backup for manual merge.
Files outside the inventory are never touched, but for the generated ones with
--render (update_render.py), and the manifest changes only with --modules
(update_modules.py).
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

import git_state
import install_record
import inventory
from inventory import INVENTORY, LEGACY, digest, plain_path, version_key
from optional import CATALOGUE, MANIFEST
import update_journal
from update_files import MUTATING, next_inventory, sealed
from update_journal import BACKUPS, Changed, _blocked, _state, _write_json, refuse_interrupted, restore_update, run
import update_modules
from update_text import SOURCE, render_plan, switch

CHANGED = 3  # the exit code when the project or the release is no longer as it was shown


def _decide(relative, installed, incoming, current):
    """Return (action, reason) for one path; `installed`/`incoming` are inventory entries or None."""
    if incoming is None:
        if installed['ownership'] == 'seed':
            return 'keep', 'project-owned'
        if current is None:
            return 'forget', 'already absent'
        if installed['sha256'] is not None and current == installed['sha256']:
            return 'remove', 'no longer shipped'
        return 'conflict', 'no longer shipped, but changed locally'
    if incoming['ownership'] == 'seed' or (installed and installed['ownership'] == 'seed'):
        # Starter files are of a fresh install; an update never adds or replaces them.
        return 'keep', 'project-owned or starter file'
    if current == incoming['sha256']:
        return 'current', 'already up to date'
    if current is None:
        return ('add', 'new file') if installed is None else ('conflict', 'deleted locally')
    if installed is None:
        return 'conflict', 'a file of the project occupies this path'
    if current == (installed['sha256'] or installed.get('accepted')):
        return 'replace', 'unchanged since install' if installed['sha256'] else 'accepted: it replaces yours, with a copy'
    if installed['sha256'] is None:
        return 'conflict', 'changed after it was accepted' if 'accepted' in installed else 'uncertain baseline (legacy adoption)'
    return 'conflict', 'changed locally'


def plan_update(root, release, render=False, modules=None):
    """Compute the plan. Reads only. With `render`, its `render` has the CLIs to render and their edited files. With `modules`, a list of
    names, it is the plan of a project with that list, and its `modules` says what comes and leaves."""
    root, release = Path(root).resolve(), Path(release).resolve()
    installed = inventory.load(root)
    if installed is None:
        raise ValueError('the project has no {}; run update-adopt first'.format(INVENTORY))
    incoming = inventory.load(release)
    if incoming is None:
        raise ValueError('the release has no ' + INVENTORY)
    source, target = installed['framework_version'], incoming['framework_version']
    minimum = inventory.declared()['update_from']['minimum']
    if source != LEGACY:
        if version_key(source) > version_key(target):
            raise ValueError('refusing to downgrade from {} to {}'.format(source, target))
        if version_key(source) < version_key(minimum):
            raise ValueError('installed {} is older than the supported minimum {}'.format(source, minimum))
    refuse_interrupted(root)
    names = None if modules is None else update_modules.chosen(root, release, modules)
    left_out = update_modules.left_out(root, release, set(installed['files']) | set(incoming['files']), names)
    shipped = {path: entry for path, entry in incoming['files'].items() if path not in left_out}
    actions = []
    for relative in sorted(set(installed['files']) | set(shipped)):
        current, blocked = _state(root, relative)
        new = shipped.get(relative)
        if new is not None and _blocked(release, relative):
            raise ValueError('release file is not a regular file: ' + relative)
        if blocked and (new or 'seed' not in installed['files'][relative].values()):
            action, reason = 'conflict', blocked
        else:
            action, reason = _decide(relative, installed['files'].get(relative), new, current)
            if relative in left_out and action in ('remove', 'conflict'):
                stays = action == 'conflict' or not update_modules.moved(root, relative, left_out[relative])
                reason = ('module {} not selected' if stays else 'not needed here: the module {} has it now').format(left_out[relative])
        actions.append({'path': relative, 'action': action, 'reason': reason, 'current': current,
                        'new': new['sha256'] if new else None})
    body = {'from': source, 'to': target, 'actions': actions}
    if names is not None:
        body['modules'] = update_modules.change(root, release, names, actions)
        before, after = _state(root, MANIFEST)[0], hashlib.sha256(update_modules.rewritten(root, release, body['modules'])).hexdigest()
        if before != after:
            actions[:] = sorted([item for item in actions if item['path'] != MANIFEST] + [
                {'path': MANIFEST, 'action': 'replace', 'reason': 'its modules and their commands', 'current': before, 'new': after}],
                key=lambda item: item['path'])
    if render:
        import update_render  # it loads the whole renderer
        body['render'] = update_render.plan(root)
    return sealed(body)


def notes(root, release, plan):
    """What the person must know and the actions of a plan do not say, a line each. They are not part of it, nor of its digest."""
    import update_render
    commands = plan.get('modules', {'commands': {'add': (), 'take': ()}})['commands']
    _left, refused, said = switch(root, release, plan)
    return (['note: update-apply will refuse this: ' + refused] if refused else []) + said + update_modules.notes(root, release, plan) + (
        update_render.left(root, plan['render']['clis']) if 'render' in plan else
        update_render.notes(root, plan['actions'], [*commands['add'], *commands['take']]))


def apply_update(root, release, plan_digest, render=False, modules=None):
    """Apply the reviewed plan, or nothing if the project changed since it was reviewed or something fails."""
    root, release = Path(root).resolve(), Path(release).resolve()
    with update_journal._turn(root) as turn:
        plan, step = plan_update(root, release, render, modules), None
        if plan['plan_digest'] != plan_digest:
            raise Changed('the project or the release changed since the plan was reviewed; run update-plan again, with --render and --modules if update-apply has them')
        refused = switch(root, release, plan)[1]
        if refused:
            raise ValueError(refused)
        if render:
            import update_render
            step = update_render.Render(root, plan['render'])
        head, made = {'id': '{}-{}'.format(plan['to'], plan_digest[:12]), 'from': plan['from'], 'to': plan['to']}, {}
        if modules is not None:
            head['modules'] = plan['modules']
            made[MANIFEST] = update_modules.rewritten(root, release, plan['modules'])
        said = notes(root, release, plan)
        journal = run(root, release, head,
                      [item for item in plan['actions'] if item['action'] in MUTATING],
                      next_inventory(inventory.load(root), inventory.load(release), plan), turn,
                      [item for item in plan['actions'] if item['action'] == 'conflict'], step, made)
    journal['notes'] = said
    return dict(journal, rendered={'clis': step.clis, 'changed': step.changed, 'replaced': step.replaced},
                version=step.version) if step else journal


def keep(root, paths):
    """Hand conflicting paths to the project: updates will never propose them again."""
    root = Path(root).resolve()
    with update_journal._turn(root):
        document = inventory.load(root)
        if document is None:
            raise ValueError('the project has no ' + INVENTORY)
        refuse_interrupted(root)  # undoing it would return an inventory without this
        for relative in paths:
            if plain_path(relative) not in document['files']:
                if relative not in document.get('conflicts', ()):
                    raise ValueError(relative + ' is not in the inventory')
                document['files'][relative] = {'sha256': None}  # the project's own file, where the release has one
            document['files'][relative]['ownership'] = 'seed'
        if 'conflicts' in document:
            document['conflicts'] = [path for path in document['conflicts'] if path not in paths]
        _write_json(root / INVENTORY, document)
    said = ['note: {} is not here, and no update will bring it: copy it from the SMFF checkout if it is needed'.format(path)
            for path in paths if not os.path.lexists(str(root / path))]
    return dict({'project_owned': sorted(paths)}, **{'notes': said} if said else {})


def accept(root, release, paths, current=None):
    """Resolve named conflicts, or files of SMFF that were kept, by installing the release version; restore can undo it. With
    `current`, only one, whose file in the project still has that digest, or is `absent`."""
    root, release = Path(root).resolve(), Path(release).resolve()
    if current is not None and len(paths) != 1:
        raise ValueError('--current is for one file')
    with update_journal._turn(root) as turn:
        plan = plan_update(root, release)
        by_path = {item['path']: item for item in plan['actions']}
        chosen, document, incoming = [], inventory.load(root), inventory.load(release)
        for relative in paths:
            item = by_path.get(plain_path(relative))
            kept = item and item['action'] == 'keep' and incoming['files'].get(relative, {}).get('ownership') == 'framework'
            if item is None or not kept and item['action'] != 'conflict' or item['new'] is None:
                raise ValueError('{} is not a conflict with an incoming version'.format(relative))
            if current not in (None, item['current'] or 'absent'):
                raise Changed('{} is no longer as it was shown: nothing was changed. Look at it again'.format(relative))
            if _blocked(root, relative):
                raise ValueError('{} cannot be replaced: {}'.format(relative, _blocked(root, relative)))
            chosen.append(item)
        if not chosen:
            raise ValueError('name at least one conflicting path')
        names = sorted(item['path'] for item in chosen)
        identifier = 'accept-' + hashlib.sha256(json.dumps([plan['plan_digest'], names]).encode('utf-8')).hexdigest()[:12]
        for relative in names:
            document['files'][relative] = dict(incoming['files'][relative])
        left, _refused, said = switch(root, release, plan)
        said = said if SOURCE in names else []
        for item in [one for one in chosen if left and one['path'] == CATALOGUE and one['current']]:
            document['files'][CATALOGUE].update(sha256=None, accepted=item['current'])  # alone, it would ask a program for what is still in Python
            said.append('note: {} stays as it is until update-apply, which changes it with the rest; no copy of yours was made yet'.format(CATALOGUE))
            chosen.remove(item)
        if 'conflicts' in document:
            document['conflicts'] = [path for path in document['conflicts'] if path not in names]
        import update_render
        chosen = [dict(item, action='replace') for item in chosen]
        said += update_render.notes(root, chosen, way='Run')
        journal = run(root, release, {'id': identifier, 'from': plan['from'], 'to': plan['to']}, chosen, document, turn)
        said += update_modules.lacking(root, release, names)
    return dict({'accepted': names, 'backup': '{}/{}'.format(BACKUPS, journal['id'])}, **{'notes': said} if said else {})


def known_versions(source, release):
    """Digests of every published version of each release path, from the source's Git history."""
    known = {}
    try:
        for relative in inventory.load(release)['files']:
            known[relative] = {hashlib.sha256(content).hexdigest() for _commit, content in git_state.historical_versions(source, relative)}
    except ValueError:
        return {}
    return known


def build_release(source, folder):
    """Export the framework source into folder; the export is the release being installed."""
    result = subprocess.run([str(Path(source) / '.agents/bootstrap.sh'), 'export', str(folder)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            universal_newlines=True, env={k: v for k, v in os.environ.items() if k != 'ROOT_DIR'})
    if result.returncode:
        raise ValueError('could not export the framework release: ' + result.stdout[-500:])
    return Path(folder)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', help='framework source to export as the release')
    parser.add_argument('--release', help='an already exported release directory')
    parser.add_argument('operation', choices=('plan', 'apply', 'restore', 'keep', 'accept', 'adopt', 'remove'))
    parser.add_argument('project')
    parser.add_argument('paths', nargs='*')
    parser.add_argument('--plan', dest='plan_digest')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--overwrite-edits', action='store_true')
    parser.add_argument('--render', action='store_true', help='plan, apply: render each agent CLI that the project has')
    parser.add_argument('--modules', help='plan, apply: change the modules of the project to these, with a comma between them, or `none`')
    parser.add_argument('--id', help='restore: the update to undo, with what was accepted after it')
    parser.add_argument('--through', help='restore: only if this is the last one that it undoes')
    parser.add_argument('--current', help='accept: only if the file of the project has this digest (SHA-256), or is `absent`')
    args = parser.parse_intermixed_args(argv)  # up to Python 3.12 the other one takes no path after an option
    try:
        if args.render and args.operation not in ('plan', 'apply') or args.id is not None and args.operation != 'restore':
            raise ValueError('--render is for update-plan and update-apply, and --id for update-restore')
        if args.through is not None and args.operation != 'restore' or args.current is not None and args.operation != 'accept':
            raise ValueError('--through is for update-restore, and --current for update-accept')
        if args.modules is not None and args.operation not in ('plan', 'apply'):
            raise ValueError('--modules is for update-plan and update-apply')
        modules = update_modules.named(args.modules)
        project = Path(args.project).resolve()
        if not project.is_dir():
            raise ValueError('project directory not found: ' + args.project)
        if args.operation == 'restore':
            try:
                print(json.dumps(restore_update(project, args.overwrite_edits, args.id, args.through), sort_keys=True))
            except OSError as error:
                raise ValueError('{}. Some files may be back and others not: run update-restore again'.format(error))
            return 0
        if args.operation == 'keep':
            print(json.dumps(keep(project, args.paths), sort_keys=True))
            return 0
        if args.operation == 'remove':
            import removal
            if args.plan_digest:
                print(json.dumps(removal.apply_removal(project, args.plan_digest), sort_keys=True))
            else:
                print(removal.render_plan(removal.plan_removal(project)))
            return 0
        with tempfile.TemporaryDirectory(prefix='harness-release-') as temporary:
            release = Path(args.release) if args.release else build_release(args.source, Path(temporary) / 'release')
            if args.operation == 'accept':
                print(json.dumps(accept(project, release, args.paths, args.current), sort_keys=True))
            elif args.operation == 'adopt':
                known = known_versions(Path(args.source).resolve(), release) if args.source else {}
                print(json.dumps(install_record.adopt(project, release, known), sort_keys=True))
            elif args.operation == 'plan':
                plan = plan_update(project, release, args.render, modules)
                said = notes(project, release, plan)
                print(json.dumps(dict(plan, notes=said) if said else plan, sort_keys=True) if args.json
                      else render_plan(plan, said))
            else:
                if not args.plan_digest:
                    raise ValueError('apply needs --plan <digest> from a reviewed update-plan')
                journal = apply_update(project, release, args.plan_digest, args.render, modules)
                said = {'applied': journal['id'], 'changed': len(journal['actions']),
                        'conflicts': [c['path'] for c in journal['conflicts']],
                        'backup': '{}/{}'.format(BACKUPS, journal['id'])}
                said.update({name: journal[name] for name in ('modules', 'rendered', 'version', 'notes') if journal.get(name)})
                print(json.dumps(said, sort_keys=True))
    except (ValueError, OSError, KeyError) as error:
        print('[FAIL] update: {}'.format(error), file=sys.stderr)
        return CHANGED if isinstance(error, Changed) else 1
    return 0


def interrupted(_number, _frame):
    """What the person stops is undone, but once an update is whole it is said."""
    if not update_journal.DONE:
        raise KeyboardInterrupt


if __name__ == '__main__':
    if signal.getsignal(signal.SIGINT) is signal.default_int_handler:  # and not ignored
        signal.signal(signal.SIGINT, interrupted)
    try:
        code = main()
        if update_journal.DONE:
            signal.signal(signal.SIGINT, signal.SIG_IGN)  # while Python ends its handler is no longer there
    except KeyboardInterrupt:
        code = 130
    sys.exit(code)
