#!/usr/bin/env python3
"""Digests of the progress logs that later agents load, so they need not read them whole.

  digest.py --source FILE [--out FILE] [--budget-bytes N] [--ratio R] [--use-config --root DIR]
                                                   one file; deterministic unless --use-config
  digest.py refresh --root DIR (--all | --file PATH ...) [--check]
                                                   write (or verify) progress/digest/<name>.md
  digest.py run-end --root DIR [--hook-input] [--no-hooks]
                                                   the on_run_end event: refresh what changed,
                                                   then the project's on_run_end hooks; exit 0

Configuration: `context_digest` in .agents/agentic.json (contract: .agents/schemas/context-digest.json).
The first line of a digest names its source and the source's sha256: `fresh()` tells a reader
whether it still describes the source. Rules: digest_extract.py; design: docs/context-digest.md.
Standard library only.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import time

from digest_extract import extract

VERSION = 2
FOLDER = 'progress/digest'
PROMPT = '.agents/prompts/digest.md'
DEFAULTS = {'enabled': False, 'files': ['progress/impl_*.md'], 'budget': {'ratio': 0.3, 'bytes': 12000},
            'min_source_bytes': 40000, 'summariser': {'kind': 'deterministic'}, 'markers': {}}
W = r'(?<![\w-])'  # a marker word not glued to another word or a kebab-case name
MARKERS = {  # English and Spanish; matched without regard to case
    'trace': [r'trace', r'trazab', r'cobertura', r'coverage', W + r'R(?:<n>)?\s*(?:↔|<->|→|->)\s*(?:tests?|pruebas?)'],
    'review': [W + r'review(?:s|er|ers)?(?![\w-])', W + r'revisi[oó]n', r'\bround\s*\d', r'\bronda', r'finding',
               r'hallazgo', r'\baudit'],
    'deviation': [r'deviat', r'desvia', r'departure', r'diverge'],
    'decision': [W + r'decision', r'decisi[oó]n', r'\bADR\b', r'trade-?off', r'\bchose', r'\bdecid', r'\beleg'],
    'open': [W + r'open(?![\w-])', r'blocker', r'blocked', r'question', r'\bQ\d+\b', r'\bowner', r'unresolved',
             r'\bTODO\b', r'left for later', r'backlog', r'abiert', r'bloque', r'pregunta', r'sin resolver',
             r'por decidir', r'\bdue(?:ñ|n)o'],
    'next': [r'\bnext\b', r'\bpending', r'remaining', r'for whoever', r'continues', r'hand-?off', r'later phases',
             r'siguiente', r'pr[oó]xim', r'pendiente', r'\bqueda', r'\bfalta'],
    'verdict': [r'\bverdict\s*[:—-]', r'veredicto\s*[:—-]', r'\bAPPROVED?\b', r'CHANGES[ _]REQUIRED', r'\baprobad[oa]\b',
                r'\brechazad[oa]\b'],
    'reason': [r'because', r'\bsince\b', r'so that', r'to avoid', r'instead of', r'rather than', r'otherwise',
               r'\bwhy\b', r'porque', r'ya que', r'para que', r'en lugar de', r'en vez de', r'debido', r'por eso'],
    'unfixed': [r'not changed', r'left (?:as is|for later|open)', r"won'?t fix", r'deferred', r'not fixed',
                r'still open', r'not addressed', r'no se cambi', r'sin cambio', r'se deja', r'aplazad',
                r'sin corregir', r'no corregid'],
    'answer': [r'^\W*(?:A|Answer|Respuesta)\s*[:—-]', r'\b(?:owner|user|human|maintainer)s?\s+(?:answered|chose|decided)',
               r'\brespuesta del', r'\brespondi[oó]', r'→\s*(?:default|decided)'],
}
HEADER = re.compile(r'^<!-- harness-digest v(\d+) source=(\S+) sha256=([0-9a-f]{64}) generator=(\S+) config=(\w+) -->')


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def compile_markers(extra=None):
    groups = {name: list(words) + list((extra or {}).get(name) or []) for name, words in MARKERS.items()}
    return {name: re.compile('|'.join('(?:{})'.format(word) for word in words), re.I) for name, words in groups.items()}


def config(root):
    """The `context_digest` object of .agents/agentic.json, checked against .agents/schemas/context-digest.json."""
    try:
        manifest = json.loads((Path(root) / '.agents/agentic.json').read_text(encoding='utf-8'))
    except OSError:
        return dict(DEFAULTS)
    raw = manifest.get('context_digest') if isinstance(manifest, dict) else None
    if raw is None:
        return dict(DEFAULTS)
    problem = lambda text: ValueError('context_digest: ' + text)
    if not isinstance(raw, dict) or set(raw) - set(DEFAULTS):
        raise problem('must be an object with only ' + ', '.join(sorted(DEFAULTS)))
    found = dict(DEFAULTS, enabled=True)
    found.update(raw)
    if not isinstance(found['enabled'], bool):
        raise problem('enabled must be true or false')
    files = found['files']
    if not isinstance(files, list) or not files or not all(
            isinstance(item, str) and item and not item.startswith('/') and '..' not in item.split('/') for item in files):
        raise problem('files must be a non-empty array of relative globs')
    budget = found['budget']
    if not isinstance(budget, dict) or set(budget) - {'ratio', 'bytes'} or not all(
            isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 for value in budget.values()) \
            or budget.get('ratio', 0.3) > 1:
        raise problem('budget must be {"ratio": 0 < r <= 1, "bytes": n > 0}')
    found['budget'] = dict(DEFAULTS['budget'], **budget)
    if not isinstance(found['min_source_bytes'], int) or isinstance(found['min_source_bytes'], bool) \
            or found['min_source_bytes'] < 0:
        raise problem('min_source_bytes must be an integer >= 0')
    summariser = found['summariser']
    kind = summariser.get('kind') if isinstance(summariser, dict) else None
    if kind == 'deterministic' and set(summariser) == {'kind'}:
        pass
    elif kind != 'command' or set(summariser) - {'kind', 'command', 'timeout_seconds'} \
            or not isinstance(summariser.get('command'), list) or not summariser['command'] \
            or not all(isinstance(part, str) and part for part in summariser['command']) \
            or not isinstance(summariser.get('timeout_seconds', 120), (int, float)) \
            or isinstance(summariser.get('timeout_seconds'), bool) or summariser.get('timeout_seconds', 120) <= 0:
        raise problem('summariser must be {"kind": "deterministic"} or {"kind": "command", "command": [...], '
                      '"timeout_seconds": n}')
    markers = found['markers']
    if not isinstance(markers, dict) or set(markers) - set(MARKERS) or not all(
            isinstance(words, list) and all(isinstance(word, str) and word for word in words) for words in markers.values()):
        raise problem('markers maps ' + ', '.join(sorted(MARKERS)) + ' to arrays of regular expressions')
    try:
        compile_markers(markers)
    except re.error as error:
        raise problem('a marker is not a valid regular expression: {}'.format(error))
    return found


def fingerprint(cfg):
    keys = ('budget', 'min_source_bytes', 'summariser', 'markers')
    return sha256(json.dumps([VERSION] + [cfg.get(key) for key in keys], sort_keys=True).encode())[:12]


def budget_of(size, budget):
    """Bytes a digest may take: `ratio` of the source or `bytes`, whichever is larger."""
    return max(int(size * budget.get('ratio', 0.3)), int(budget.get('bytes', 12000)))


def digest_path(relative):
    """progress/impl_x.md -> progress/digest/impl_x.md; other paths keep their folders under it."""
    parts = PurePosixPath(relative).parts
    return FOLDER + '/' + '/'.join(parts[1:] if parts[0] == 'progress' and len(parts) > 1 else parts)


def header(path):
    try:
        with open(str(path), encoding='utf-8', errors='replace') as stream:
            match = HEADER.match(stream.readline())
    except OSError:
        return None
    return dict(zip(('version', 'source', 'sha256', 'generator', 'config'), match.groups())) if match else None


def state(root, source):
    """('fresh' | 'stale' | 'missing', digest path relative to root) for a source relative to root."""
    relative = digest_path(source)
    found = header(Path(root) / relative)
    if found is None:
        return 'missing', relative
    try:
        current = sha256((Path(root) / source).read_bytes())
    except OSError:
        return 'stale', relative
    return ('fresh' if found['sha256'] == current else 'stale'), relative


def fresh(root, source):
    """The digest of `source` when it exists and matches the source byte for byte, else None."""
    found, relative = state(root, source)
    return relative if found == 'fresh' else None


def _command(root, source, text, summariser):
    """(body, None) from the summariser command, or (None, why it failed)."""
    prompt = Path(root) / PROMPT
    try:
        words = prompt.read_text(encoding='utf-8')
    except OSError:
        return None, 'no prompt at ' + PROMPT
    command = [part.replace('{prompt_file}', str(prompt)).replace('{prompt}', words).replace('{source}', str(source))
               for part in summariser['command']]
    env = dict(os.environ, HARNESS_DIGEST_PROMPT_FILE=str(prompt), HARNESS_DIGEST_SOURCE=str(source))
    limit = summariser.get('timeout_seconds', 120)
    try:
        result = subprocess.run(command, input=text, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(root),
                                env=env, universal_newlines=True, timeout=limit)
    except subprocess.TimeoutExpired:
        return None, 'timed out after {:g}s'.format(limit)
    except OSError as error:
        return None, error.strerror or str(error)
    if result.returncode:
        return None, 'exit {}'.format(result.returncode)
    return (result.stdout.strip() + '\n', None) if result.stdout.strip() else (None, 'no output')


def render(label, data, cfg, root='.', source=None):
    """(document, notes): the header, then the digest of `data` (bytes of the source named `label`)."""
    text = data.decode('utf-8', errors='replace')
    budget, notes, generator, body = budget_of(len(data), cfg['budget']), [], 'deterministic', None
    if cfg['summariser']['kind'] == 'command':
        body, problem = _command(root, source or label, text, cfg['summariser'])
        if problem:
            notes.append('summariser command failed ({}); used the deterministic digest'.format(problem))
        else:
            generator = 'command'
    label = label.replace(' ', '%20')
    top = ['<!-- harness-digest v{} source={} sha256={} generator={{}} config={} -->'.format(
        VERSION, label, sha256(data), fingerprint(cfg)), '# Digest of `{}`'.format(label), '',
        '> A map of `{0}`{{}}. Answer from it first. When it does not cover what you need, read only'.format(label),
        '> the matching section of the log: `[L<start>-<end>]` after each heading is that section\'s line range',
        '> in `{0}`. Read the whole log only if no section matches. Kept: decisions, deviations,'.format(label),
        '> open items, next steps, R<n> → test names and review outcomes, with their values verbatim.']
    if body is None:
        room = budget - len('\n'.join(top).encode('utf-8')) - 120
        body = extract(text, room, compile_markers(cfg.get('markers')))[0]
    top[0] = top[0].format(generator)
    top[3] = top[3].format(', written by the summariser command' if generator == 'command' else '')
    size = len(body.encode('utf-8'))
    for _ in range(3):  # the size line counts itself
        line = '> {:,} → {:,} bytes ({:.1f}%), budget {:,}.'.format(len(data), size, 100.0 * size / max(len(data), 1),
                                                                     budget)
        if size > budget:
            line += ' Over budget: every line left matches a keep rule.'
        document = '\n'.join(top + [line, '']) + '\n' + body
        size = len(document.encode('utf-8'))
    if size > budget:
        notes.append('over budget: {:,} > {:,} bytes'.format(size, budget))
    return document, notes


def sources(root, cfg):
    root = Path(root)
    found = set()
    for pattern in cfg['files']:
        for path in root.glob(pattern):
            relative = path.relative_to(root).as_posix()
            if path.is_file() and not path.is_symlink() and not relative.startswith(FOLDER + '/'):
                found.add(relative)
    return sorted(found)


def write(root, source, cfg):
    root = Path(root).resolve()
    data = (root / source).read_bytes()
    target = root / digest_path(source)
    folder = root / FOLDER
    if any(path.is_symlink() for path in (root / 'progress', folder, target)) or root not in target.parents:
        raise ValueError('{} must be a regular path inside {}'.format(target, FOLDER))
    document, notes = render(source, data, cfg, root, root / source)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name('.' + target.name + '.tmp')
    temporary.write_text(document, encoding='utf-8')
    os.replace(str(temporary), str(target))
    return len(data), len(document.encode('utf-8')), notes


def refresh(root, cfg, only=None, check=False):
    """[(source, outcome, notes)]: written, fresh, stale (with check), or small (under min_source_bytes)."""
    root, done = Path(root).resolve(), []
    for source in only or sources(root, cfg):
        path = (root / source).resolve()
        if root not in path.parents or not path.is_file():
            raise ValueError('{} is not a file inside the project'.format(source))
        source = path.relative_to(root).as_posix()
        data = path.read_bytes()
        if only is None and len(data) < cfg['min_source_bytes']:
            done.append((source, 'small', []))
            continue
        found = header(root / digest_path(source))
        if found and found['sha256'] == sha256(data) and found['config'] == fingerprint(cfg):
            done.append((source, 'fresh', []))
        elif check:
            done.append((source, 'stale', []))
        else:
            size, written, notes = write(root, source, cfg)
            done.append((source, 'written', ['{:,} of {:,} bytes ({:.1f}%)'.format(
                written, size, 100.0 * written / max(size, 1))] + notes))
    return done


def _fire(root):
    """The project's own on_run_end hooks; the runner skips its built-in digest step."""
    try:
        hooks = json.loads((Path(root) / '.agents/agentic.json').read_text(encoding='utf-8')).get('hooks') or []
    except (OSError, ValueError, AttributeError):
        return None
    if not any(isinstance(hook, dict) and hook.get('event') == 'on_run_end' for hook in hooks):
        return None
    runner = Path(root) / 'hooks/run-hooks.sh'
    result = subprocess.run([str(runner), 'on_run_end'], cwd=str(root), stdin=subprocess.DEVNULL,
                            env=dict(os.environ, HARNESS_RUN_END_DIGESTED='1'), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, universal_newlines=True)
    return None if result.returncode == 0 else 'on_run_end hooks failed: ' + (
        result.stdout.strip().splitlines() or ['exit {}'.format(result.returncode)])[-1]


def run_end(root, fire=True, quiet=False):
    """Refresh the digests whose source changed. Never raises; at most one line, on standard error."""
    notes = []
    try:
        cfg = config(root)
        if cfg['enabled']:
            notes += ['{}: {}'.format(source, note) for source, _, extra in refresh(root, cfg) for note in extra[1:]]
    except Exception as error:  # noqa: BLE001 - the end of a run is never failed by its digest
        notes.append('context digest: {}'.format(error))
    if fire:
        try:
            failed = _fire(root)
        except OSError as error:
            failed = 'on_run_end hooks: {}'.format(error)
        notes += [failed] if failed else []
    if notes and not quiet:
        line = 'digest: ' + '; '.join(notes)
        print(line if len(line) <= 240 else line[:239] + '…', file=sys.stderr)
    return 0


def _drain(stream, seconds=0.2):
    """Take what the CLI sends (the event carries nothing a digest needs) without waiting on an open stream."""
    import select
    end = time.monotonic() + seconds
    try:
        while not stream.isatty():
            left = end - time.monotonic()
            if left <= 0 or not select.select([stream], [], [], left)[0] or not os.read(stream.fileno(), 65536):
                return
    except (OSError, ValueError):
        return


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', nargs='?', choices=('refresh', 'run-end'))
    parser.add_argument('--root', default='.')
    parser.add_argument('--source', help='a Markdown file to digest')
    parser.add_argument('--out', help='where to write it (default: standard output)')
    parser.add_argument('--budget-bytes', type=int, help='the byte cap (default 12000)')
    parser.add_argument('--ratio', type=float, help='the share of the source (default 0.3)')
    parser.add_argument('--use-config', action='store_true', help='--source: the summariser and rules of --root')
    parser.add_argument('--file', action='append', default=[], help='refresh: this file (repeatable)')
    parser.add_argument('--all', action='store_true', help='refresh: every file context_digest.files names')
    parser.add_argument('--check', action='store_true', help='refresh: exit 1 if a digest is missing or stale')
    parser.add_argument('--hook-input', action='store_true', help='run-end: a CLI hook event on standard input')
    parser.add_argument('--no-hooks', action='store_true', help='run-end: skip the project\'s on_run_end hooks')
    args = parser.parse_args(argv)
    if args.action == 'run-end':
        if args.hook_input:
            _drain(sys.stdin)
        return run_end(args.root, fire=not args.no_hooks)
    try:
        if args.action is None:
            if not args.source:
                parser.error('--source is required without an action')
            cfg = config(args.root) if args.use_config else dict(DEFAULTS)
            cfg['budget'] = dict(cfg['budget'], **{key: value for key, value in (
                ('bytes', args.budget_bytes), ('ratio', args.ratio)) if value is not None})
            data = Path(args.source).read_bytes()
            document, notes = render(Path(args.source).as_posix(), data, cfg, args.root, Path(args.source).resolve())
            if args.out:
                Path(args.out).write_text(document, encoding='utf-8')
            else:
                sys.stdout.write(document)
            size = len(document.encode('utf-8'))
            print('{}: {:,} of {:,} bytes ({:.1f}%){}'.format(args.out or 'stdout', size, len(data), 100.0 * size / max(
                len(data), 1), ''.join('; ' + note for note in notes)), file=sys.stderr)
            return 0
        if not args.all and not args.file:
            parser.error('refresh needs --all or --file PATH')
        cfg = config(args.root)
        if args.all and not cfg['enabled']:
            print('context_digest is not enabled in .agents/agentic.json: nothing to do')
            return 0
        root, only = Path(args.root).resolve(), []
        for name in args.file:
            path = Path(name) if Path(name).is_absolute() or not (root / name).exists() else root / name
            only.append(path.resolve().relative_to(root).as_posix())
        results = refresh(root, cfg, only or None, args.check)
        for source, outcome, notes in results:
            print('{} {} → {}{}'.format(outcome, source, digest_path(source), ''.join('; ' + n for n in notes)))
        return 1 if any(outcome == 'stale' for _, outcome, _ in results) else 0
    except (ValueError, OSError) as error:
        print('[FAIL] digest: {}'.format(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
