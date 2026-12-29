"""FEAT-024. Each fault must change the specified gate result in a fresh copy. Never edit the checkout."""
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from . import observe, projects
from .protections import TRIALS, ask

ROOT = Path(__file__).resolve().parents[2]

# (trial, module, exact original, replacement, expected result of this particular fault)
# None of these substitutions touches process ownership, group membership, or signaling.
FAULTS = [
    ('selector', 'check_run.py', "return Result(False, ['[FAIL] {}'.format(error)]",
     "return Result(not required, ['[FAIL] {}'.format(error)]", (0, None)),
    ('inputs', 'check_run.py', 'cache.get(identifier) == digest', 'identifier in cache', (0, False)),
    ('forget', 'quality.py', "check_run.forget(cache, check['id'])", 'pass', (1, True)),
    ('optional-forget', 'quality.py', 'if args.full and not result.succeeded:',
     'if args.full and not result.passed:', (0, True)),
    ('needs', 'check_plan.py', "tuple(check.get('uses', ())), needs)", "tuple(check.get('uses', ())), ())", (0, True)),
    ('required', 'check_plan.py', 'if passed(plan._replace(items=light), ended):', 'if True:', (1, True)),
    ('optional', 'check_plan.py', 'if passed(plan._replace(items=light), ended):',
     'if all(ended.get(item.name) == PASSED for item in light):', (1, False)),
    ('fresh', 'check_pace.py', 'reuse=not self.whole', 'reuse=True', (0, False)),
    ('broken', 'check_pace.py', r"lines + said.split('\n'), 0, False)", r"lines + said.split('\n'), 0, True)", (0, None)),
    ('plan-forget', 'check_pace.py', 'check_run.forget(self.cache, item.name)', 'pass', (1, True)),
    ('plan-optional-forget', 'check_pace.py', 'if self.whole and not result.succeeded:',
     'if self.whole and not result.passed:', (0, True)),
    ('run-failure', 'proof_runs.py', '    return _keep(root, code(root, commit)',
     '    if not passed: return\n    return _keep(root, code(root, commit)', (0, True)),
    ('received', 'proofs.py', 'missing += [] if got else [_unmerged(root, commit, branch, record)]', 'pass', (0, 'done')),
    ('lost', 'proofs.py', 'missing += proof_places.lost(root, commit, branch or commit, proof_places.said_as(branch or home, quote(home)))[0]',
     'pass', (0, 'done')),
    ('group', 'checks/options.sh', 'elif [ -z "$CHECK_GROUP" ]; then', 'else', (0, True)),
    ('py-only', 'checks/options.sh', 'if $PY_ONLY || $TS_ONLY || $GO_ONLY || $SPEC_ONLY; then',
     'if $TS_ONLY || $GO_ONLY || $SPEC_ONLY; then', (0, True)),
    ('tasks', 'workflow.py', "if approval.get('task_digest') != current['task_digest']:", 'if False:', (0, None)),
    ('journal', 'workflow_store.py', 'if safe_fs.exists(root, JOURNAL):', 'if False:', (0, None)),
    ('cas', 'safe_fs.py', 'if read_text(root, relative) != expected:', 'if False:', (0, 3)),
    ('hook', 'workflow_ops.py', "holder['pending_hook'] = _started(event, feature.get('status'))", 'pass', (1, False)),
    ('hook', 'workflow_ops.py', "    outcome.update(_settle_hooks(root_path, feature, event, hooks))",
     "    with workflow_lock(root_path):\n        outcome.update(_settle_hooks(root_path, feature, event, hooks))", (1, False)),
    ('approve', 'workflow_cli.py', "if os.environ.get('SMFF_ORDER'):", 'if False:', (0, True)),
    ('waive', 'workflow_cli.py', "if os.environ.get('SMFF_ORDER'):", 'if False:', (0, 'waived')),
    ('verified', 'integrate.py', "if verified and proof_runs.runs(root).get(proof_code.code(root, candidate), {}).get('full') is True:",
     'if verified:', (0, False)),
    ('unsaved', 'integrate.py', 'if stops:', 'if False:', (2, True)),
]

# Source the actual flags and result scripts without starting project delivery. The scripts use
# ROOT_DIR both as the project and as their import path. Redirect only that import path.
OPTIONS = r'''
set -eu
lib=$1
shift
ROOT_DIR=$PWD
quality_mode=all
python3() {
    local file=$1
    shift
    command python3 -B "$lib/${file##*/}" "$@"
}
. "$lib/checks/options.sh"
. "$lib/checks/result.sh"
'''
WRITE = '''
import sys
sys.path.insert(0, sys.argv[1])
import workflow_store as store
try:
    store.write_state_json(".", sys.argv[2], '{"version": 1}\\n', dict(version=3))
except store.StateConflict:
    sys.exit(1)
'''


def commands(lib, no_pace):
    py = [sys.executable, '-B']
    return {'quality': [*py, lib / 'quality.py'], 'quality-no-pace': [*py, no_pace / 'quality.py'],
            'workflow': [*py, lib / 'workflow_cli.py'], 'integrate': [*py, lib / 'integrate.py'],
            'proof-end': [*py, lib / 'proof_runs.py'], 'options': ['bash', '-c', OPTIONS, 'proof', lib],
            'write-state': [*py, '-c', WRITE, lib]}


@contextmanager
def library(*, without_pace=False):
    with tempfile.TemporaryDirectory(prefix='gates-python-') as name:
        root = Path(name).resolve()
        lib = root / '.agents/lib'
        shutil.copytree(ROOT / '.agents/lib', lib, ignore=shutil.ignore_patterns('__pycache__'))
        for path in ('.agents/schemas/modules.json', 'docs/check-plan.md'):
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, root / path)
        if without_pace:
            catalogue = json.loads((root / '.agents/schemas/modules.json').read_bytes())
            for path in catalogue['modules']['pace']['paths']:
                item = (root / path).resolve()
                item.relative_to(root)
                item.unlink()
        yield lib


class Protections(unittest.TestCase):
    def test_r3_integrate_checks_out_the_filtered_topic_on_both_sides(self):
        trial = TRIALS['filtered']
        with projects.temporary(trial.project) as world:
            self.assertFalse((world / 'project/one').exists())
            self.assertIn(b'oid sha256:', projects.git(world, 'show', 'feat/one:one'))
            ask(world, trial, [sys.executable, '-B', ROOT / '.agents/lib/integrate.py'])
            self.assertEqual(projects.git(world, 'rev-parse', 'main^2'), projects.git(world, 'rev-parse', 'feat/one'))
            self.assertEqual(projects.git(world, 'status', '--porcelain'), b'')

    def test_r2_each_removed_protection_changes_the_answer(self):
        with library() as lib, library(without_pace=True) as no_pace:
            prefixes = commands(lib, no_pace)
            for name, file, old, new, expected in FAULTS:
                trial = TRIALS[name]
                with self.subTest(name=name, file=file, before=old), tempfile.TemporaryDirectory() as d:
                    area = Path(d).resolve()
                    seed = area / 'seed'
                    projects.prepare(seed, trial.project)
                    prefix = prefixes[trial.gate]
                    target = (no_pace if trial.gate == 'quality-no-pace' else lib) / file
                    source = target.read_text()
                    self.assertEqual(source.count(old), 1)
                    try:
                        observe.copy(seed, area / 'intact')
                        normal = ask(area / 'intact', trial, prefix)
                        target.write_text(source.replace(old, new))
                        observe.copy(seed, area / 'fault')
                        changed = ask(area / 'fault', trial, prefix, intact=False)
                        self.assertEqual(changed, expected)
                        self.assertNotEqual(changed, normal)
                    finally:
                        target.write_text(source)

    def test_r2_done_really_closes_all_clean_receipts(self):
        for kind in ('merged', 'fast-forward', 'squashed', 'rebased'):
            with self.subTest(project=kind), projects.temporary(kind) as world:
                ask(world, TRIALS[kind], [sys.executable, '-B', ROOT / '.agents/lib/workflow_cli.py'])
