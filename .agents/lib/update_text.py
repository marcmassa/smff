"""What an update says to a person: its plan in a terminal, and what a command that goes from Python to Rust needs; standard library only."""
import collections
import contextlib
import os
from pathlib import Path
import shlex
import subprocess

import git_state
import inventory
import optional
from update_files import MUTATING, _blocked, _state, shown
from update_modules import _catalogue

LAUNCHER, SOURCE = '.agents/program/run.sh', '.agents/program/source'
TOGETHER = ('.agents/bootstrap.sh', LAUNCHER, SOURCE, optional.CATALOGUE)
ASK = '. "$0/{0}"; find_store; echo "$target"; exec bash "$0/{0}" "$0" --version'.format(LAUNCHER)  # the target, and whether its program runs
HOOK, LINE = '.agents/lib/agent_events.py', '.agents/lib/activity.py'  # `on-agent` when it was in Python, and what writes the line, then and now
USER = 'insight'  # the only module with a command in Rust, `on-agent`


def recorded_by(root):
    """What can change the answer of `unrecorded`: of the store, also each file, for a change of its rights leaves the folder as it was."""
    store = os.environ.get('SMFF_PROGRAMS') or (os.environ.get('XDG_DATA_HOME') or os.environ.get('HOME', '') + '/.local/share') + '/smff/programs'
    return [*(os.path.join(root, path) for path in (HOOK, LINE, '.agents/lib', '.git/smff', *TOGETHER, inventory.INVENTORY)), store, *map(str, sorted(Path(store).glob('*')))]


def unrecorded(root):
    """Why `on-agent` cannot write in the log of a project: None or (`version`, from before it, `insight`, not whole, `program`, not here, or
    `unreadable`; that file; why). It runs the launcher of this SMFF, not that of the project, which only has to be as it was installed."""
    root, file, broken, panel = Path(root), optional.MANIFEST, 'it is not valid JSON', optional.gate('panel', 'panel_files')
    notes = panel.Notes()
    for name in (TOGETHER[0], optional.CATALOGUE, optional.MANIFEST, inventory.INVENTORY):  # what follows would wait for a pipe
        notes.attempt('unreadable', name, panel.read_bytes, str(root / name), panel.LIST, [os.path.realpath(str(root))])
    if notes.problems:
        return tuple(notes.problems[0].values())
    try:
        modules = _catalogue(root)
        insight, old = modules['insight'], HOOK in modules['insight']['paths']
        if not old and (modules['program']['paths'] or 'run_program on-agent' not in (root / TOGETHER[0]).read_text(encoding='utf-8')):
            return 'version', None, None  # the launcher was still of a module, or its `bootstrap.sh` is that of before
        if LINE not in insight['listeners'] or not all(any((root / path).glob('*')) if path.endswith('/') else (root / path).is_file() for path in insight['paths']):
            return 'insight', None, None
        if not os.access(str(root / TOGETHER[0]), os.X_OK):
            return 'unreadable', TOGETHER[0], 'it cannot be run'
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None if (root / HOOK).is_file() else ('version', None, None)
    try:
        optional._manifest(root)
        file, broken = '.git', 'this {} cannot be written'
        shared = git_state.common_folder(root)
        log = (shared / 'smff' if shared else root / '.harness') / 'activity.jsonl'
        for file in (log.parent, log) if os.path.lexists(str(log.parent)) else (log.parent.parent,):
            if file.is_symlink() and file != log.parent.parent or file.exists() and not ((file.is_file if file == log else file.is_dir)() and os.access(str(file), os.W_OK)):
                raise ValueError
    except (OSError, ValueError):
        return 'unreadable', str(file), broken.format('file' if str(file).endswith('.jsonl') else 'folder')
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        record = old or inventory.load(root)
        if old or (all(_state(root, path)[0] == record['files'][path]['sha256'] for path in (LAUNCHER, SOURCE)) if record else (root / 'rs/smff/Cargo.toml').exists()):
            if old or not subprocess.run(['bash', optional.ROOT / LAUNCHER, root, '--version'], stdin=subprocess.DEVNULL, capture_output=True, timeout=5).returncode:
                return None
    return 'program', None, None


SWITCHED = (HOOK,)  # each Python whose command went to Rust. Any other that leaves was retired, and stops no update


def switch(root, release, plan):
    """What a release with commands in Rust means for a project: (the Python of its modules that this release no longer has; why nothing
    of the plan can be applied, or None: somebody changed or kept a file of those that change together, and here they do; what to say of all it).
    In a release without them the launcher is still of a module."""
    ships, modules = inventory.load(release)['files'], _catalogue(release)
    if LAUNCHER not in ships or optional.owner(LAUNCHER, modules):
        return [], None, []
    hidden = []
    with contextlib.suppress(OSError):  # without Git nothing is ignored; its fsmonitor is a program of the project
        said = git_state._git(root, '--no-literal-pathspecs', '-c', 'core.fsmonitor=false', 'check-ignore', LAUNCHER, inventory.INVENTORY).stdout
        hidden = ['note: Git ignores {1} and not .agents: a clone or another worktree of this project has no such record, and there the commands in Rust do nothing. '
                  'So that Git keeps it: git -C {0} add -f {1}'.format(shlex.quote(str(root)), inventory.INVENTORY)] * (said.decode().split() == [inventory.INVENTORY])
    names, had = plan['modules']['list'] if 'modules' in plan else optional.selection(root, release), {}
    with contextlib.suppress(ValueError, KeyError, TypeError, AttributeError):  # a catalogue that somebody broke
        had = {str(path): name for name, one in _catalogue(root).items() for path in one['paths']}
    before, kept = inventory.load(root), {item['path'] for item in plan['actions'] if item['action'] == 'keep'}
    record, over = before['files'], {*kept, *before.get('unshipped', ())} - {*had} if had else ()  # what stayed after its switch: its catalogue names it no more
    new = [path for path in TOGETHER[1:] if record.get(path, {}).get('sha256') != ships.get(path, {}).get('sha256')]
    left = sorted(path for path in {*had, *(item['path'] for item in plan['actions'])} if path in SWITCHED and path not in ships and path not in over
                  and not optional.owner(path, modules) and (names is None or had.get(path) in (None, *names)))
    found = [item for item in plan['actions'] if item['path'] in (*TOGETHER, *left) and item['action'] == 'conflict'
             or item['path'] in TOGETHER and item['action'] == 'keep'] if left or new else []
    ways = {'move': [], 'accept': [], 'keep': []}
    for path in [item['path'] for item in found]:
        link = [str(one.relative_to(root)) for one in [*(root / path).parents][::-1] if root in one.parents and (one.is_symlink() or one.is_file())]
        ways['move' if _blocked(root, path) else 'accept' if path in TOGETHER else 'keep'].append(link[0] if link else path)
    steps = ['Move to another place: ' + ', '.join(sorted({*ways['move']}))] * bool(ways['move']) + [
        '{}, run in the SMFF checkout `./.agents/bootstrap.sh update-{} {} {}`'.format(what, verb, shlex.quote(str(root)), ' '.join(map(shlex.quote, ways[verb]))) for what, verb in (
            ('To take the one of SMFF, with a copy of yours in .harness/backups', 'accept'), ('To leave yours here, though SMFF no longer runs it', 'keep')) if ways[verb]]
    refused = shown('nothing was changed: {}, and their files change together or not at all. Not as SMFF left them: {}. {}. Then run update-plan again'.format(
        'commands go from Python to Rust' if left else 'this version changes {}, and there are commands in Rust'.format(', '.join(new)),
        ', '.join('{} ({})'.format(item['path'], item['reason']) for item in found), '. '.join(steps))) if found else None
    if not (left or (names is None or USER in names) and any(item['path'] == SOURCE and item['action'] != 'current' or
                                                             item['action'] == 'add' and optional.owner(item['path'], modules) == USER for item in plan['actions'])):
        return left, refused, hidden
    target, why, offered = '<target>', 'it does not end', optional.ROOT / 'rs/targets.txt'  # that list is only in a checkout
    with contextlib.suppress(subprocess.TimeoutExpired):
        said = subprocess.run(['bash', '-c', ASK, str(release)], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors='replace', timeout=10)
        target, why = said.stdout.partition('\n')[0] or target, said.returncode and (said.stderr.partition('\n')[0].partition(': ')[2] or 'it fails')
    source = (release / SOURCE).read_text(encoding='utf-8').split()
    packed = target == '<target>' or not offered.exists() or any(line.split(' ')[0] == target for line in offered.read_text(encoding='utf-8').splitlines())
    return left, refused, hidden + [
        'note: this version has commands in Rust{}, and this computer cannot run their program: {}. Until it can, they do nothing here. With Rust, run in the SMFF checkout: ./rs/build.sh{}. {}'.format(
            ' (before: {})'.format(', '.join(left)) if left else '', why, ' ' + source[0] if len(source) == 1 else '',
            'Without Rust, ask for its file: on a computer with Rust, in a checkout of this same version, ./rs/build.sh --pack={} prints the order to run in the SMFF '
            'checkout here'.format(target) if packed else 'There is no file for {} yet, because nobody ran the program there: it needs Rust'.format(target))] * bool(why)


def render_plan(plan, notes=()):
    counts = collections.Counter(item['action'] for item in plan['actions'])
    lines = ['update {} -> {}'.format(plan['from'], plan['to'])] + [
        '  {:<8} {}  ({})'.format(item['action'], item['path'], item['reason']) for item in plan['actions'] if item['action'] in MUTATING + ('conflict',)]
    if 'modules' in plan:
        said = {name: ', '.join(plan['modules'][name]) or 'none' for name in ('list', 'come', 'leave')}
        lines.append('  modules  {list}  (come: {come}; leave: {leave})'.format(**said))
        for name, what in (('add', 'enters'), ('take', 'leaves')):
            lines.extend('  command  /{} {} the manifest'.format(one, what) for one in plan['modules']['commands'][name])
        lines.extend('  command  /{name} stays in the manifest: {reason}'.format(**one) for one in plan['modules']['commands']['kept'])
    if 'render' in plan:
        lines.append('  render   ' + (', '.join(plan['render']['clis']) or 'nothing: no agent CLI is rendered here'))
        lines.extend('  edited   {}  (generated, and changed by somebody: the render replaces it; update-restore returns it)'.format(path) for path in plan['render']['edited'])
    summary = 'summary: ' + ', '.join('{} {}'.format(counts[name], name) for name in sorted(counts))
    return '\n'.join(map(shown, [*lines, summary, *notes, 'plan digest: ' + plan['plan_digest']]))
