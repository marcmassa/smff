"""Inputs for the checks, pace, flow and proof protections. Never run the gate to manufacture its answer."""
import hashlib
import json
from pathlib import Path

from .seed import document, git, put

OPTIONAL_FAILURES = {'optional-failure', 'plan-optional-failure'}
CHECKS = OPTIONAL_FAILURES | {'selector-missing', 'changed-input', 'full-failure', 'failed-need', 'required-light',
          'optional-light', 'plan-full', 'plan-failure', 'broken-worker'}
RECEIPTS = {'merged', 'fast-forward', 'squashed', 'rebased', 'resolved', 'lost'}
FACTORY = {'verified-only', 'unsaved'}
PROOFS = {'kept-run', 'partial-run'}
PROJECTS = CHECKS | PROOFS | FACTORY | {'stale-state'}


def checks(project, kind):
    def item(name, *command, **kwargs):
        return dict(id=name, command=list(command), **kwargs)

    planned = kind not in {'selector-missing', 'changed-input', 'full-failure', 'optional-failure'}
    if kind == 'selector-missing':
        rows = [item('selector', 'true', '{affected:cargo}', required=False)]
    elif kind == 'failed-need':
        rows = [item('need', 'false', required=False), item('dependent', 'touch', 'ran', needs=['need'])]
    elif kind in {'required-light', 'optional-light'}:
        rows = [item('light', 'false', required=kind == 'required-light'), item('heavy', 'touch', 'ran', heavy=True)]
    elif kind == 'broken-worker':
        # Found by which, then refused by exec. The failure crosses a worker thread.
        put(project / 'broken', b'not an executable\n', True)
        rows = [item('worker', './broken')]
    else:
        command = ['sh', '-ec', 'touch ran; grep -qx good a.txt']
        rows = [item('check', *command, paths=['a.txt'])]
        if kind in OPTIONAL_FAILURES:
            rows[0]['required'] = False
        old = b'good\n'
        if kind == 'plan-full':
            put(project / 'a.txt', old)
        # Bind the pass to the previous bytes. Only plan-full has those same inputs now.
        digest = hashlib.sha256(json.dumps(command).encode())
        digest.update(b'\0a.txt\0' + hashlib.sha256(old).hexdigest().encode())
        document(project / '.harness/check-cache.json', {'check': digest.hexdigest()})
        put(project / '.harness/.gitignore', b'*\n')
    return dict(quality_checks=rows, check_plan=dict(enabled=planned))


def hook(project, manifest):
    runner = Path(__file__).resolve().parents[2] / 'hooks/run-hooks.sh'
    put(project / 'hooks/run-hooks.sh', runner.read_bytes(), True)
    manifest['hooks'] = [dict(event='on_review_start', script='hooks/inspect.sh', on_failure='error')]
    put(project / 'hooks/inspect.sh', b"""#!/bin/sh
exec python3 -B - <<'END'
import fcntl, json
from pathlib import Path
with open('progress/work/.workflow.lock', 'r+') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    mark = json.loads(Path('feature_list.json').read_bytes())['features'][0]['pending_hook']
    if mark['state'] != 'started' or mark['event'] != 'on_review_start':
        raise SystemExit(4)
    Path.home().joinpath('saw-mark').touch()
END
""", True)


def code(world, rev):
    entries = git(world, 'ls-tree', '-r', '-z', rev).split(b'\0')
    source = [line for line in entries if line and not line.partition(b'\t')[2].startswith(
        (b'feature_list.json', b'specs/', b'progress/', b'.harness/'))]
    # proof_code.code retains the final NUL from ls-tree -z.
    return hashlib.sha256(b''.join(line + b'\0' for line in source)).hexdigest()


def records(world, kind, base=None):
    project = world / 'project'
    if kind == 'unsaved':
        put(project / 'one', b'private work\n')
    elif kind == 'verified-only':
        tip, tree = git(world, 'rev-parse', 'feat/one', 'feat/one^{tree}').decode().splitlines()
        document(world / 'verify/verified.json', {tip: dict(result='pass', tree=tree, exit=0)})
    elif kind in RECEIPTS | {'review-stale', 'kept-run'}:
        at = '2025-12-21T12:01:00Z'
        main = git(world, 'rev-parse', 'main').decode().strip()
        kept = {code(world, main): dict(commit=main, full=True, at=at)}
        if kind != 'kept-run':
            revision = git(world, 'rev-parse', 'feat/one^' if kind == 'review-stale' else 'feat/one').decode().strip()
            digest = code(world, revision)
            review = dict(revision=revision, branch='feat/one', decision='approved', reviewer='A', evidence_ref='one',
                          code=digest, only_records=False, reason=None, at=at, assurance='declared-not-authenticated')
            document(project / 'progress/proofs/one.json', dict(format_version=1, feature_id='F-1', since=base, review=review))
            # Even the original branch has a pass. A missing merge must fail for that reason alone.
            kept.setdefault(digest, dict(commit=revision, full=True, at=at))
        document(project / '.git/smff/checks.json', kept)
