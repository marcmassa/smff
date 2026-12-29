"""One project and argv per protection. The caller supplies command prefixes, including any test probes."""
from dataclasses import dataclass
import json

from . import observe, projects


@dataclass(frozen=True)
class Trial:
    project: str
    gate: str
    args: tuple
    # Compare an exit code plus one observable effect. A timing difference is never evidence.
    expected: tuple
    effect: str = ''
    contains: str = ''

    def case(self):
        env = {}
        if self.gate.startswith('quality'):
            # Inside an admitted run. Leave process admission and session tests to 6 and 12.
            env['HARNESS_CHECK_SESSION'] = 'nested'
        if self.args and self.args[0] in ('approve', 'review'):
            env['SMFF_ORDER'] = 'one'
        return dict(project=self.project, env=env, args=list(self.args))


FEATURE = ('--feature-id', 'F-1')
DONE = ('transition', *FEATURE, '--target', 'done')
HUMAN = (*FEATURE, '--reviewer', 'A', '--evidence-ref', 'review')
Q = ('--root', '.')
FULL = (*Q, '--full')
TRIALS = {
    'selector': Trial('selector-missing', 'quality-no-pace', Q, (1, None), contains="needs the module 'pace'"),
    'inputs': Trial('changed-input', 'quality', Q, (1, True), 'ran'),
    'forget': Trial('full-failure', 'quality', FULL, (1, False), 'cache'),
    'optional-forget': Trial('optional-failure', 'quality', FULL, (0, False), 'cache', '[FAIL] check (optional)'),
    'needs': Trial('failed-need', 'quality', Q, (1, False), 'ran', 'not run, it needs need'),
    'required': Trial('required-light', 'quality', Q, (1, False), 'ran', 'light stage failed'),
    'optional': Trial('optional-light', 'quality', Q, (0, True), 'ran'),
    'fresh': Trial('plan-full', 'quality', FULL, (0, True), 'ran'),
    'broken': Trial('broken-worker', 'quality', Q, (1, None), contains='[FAIL] worker'),
    'plan-forget': Trial('plan-failure', 'quality', FULL, (1, False), 'cache'),
    'plan-optional-forget': Trial('plan-optional-failure', 'quality', FULL, (0, False), 'cache', '[FAIL] check (optional)'),
    'run-failure': Trial('kept-run', 'proof-end', ('end', '.', '{began}', '1'), (0, False), 'proof'),
    'received': Trial('resolved', 'workflow', DONE, (1, 'in_progress'), 'status', 'has not received'),
    'lost': Trial('lost', 'workflow', DONE, (1, 'in_progress'), 'status', 'left out all the code'),
    'group': Trial('partial-run', 'options', ('--group', 'suite'), (0, False), 'proof'),
    'py-only': Trial('partial-run', 'options', ('--py-only',), (0, False), 'proof'),
    'tasks': Trial('tasks-edited', 'workflow', ('validate', *FEATURE, '--target', 'in_progress'),
                   (1, None), contains='tasks.md changed'),
    'journal': Trial('journal', 'workflow', ('validate', *FEATURE, '--target', 'blocked', '--reason', 'pause'),
                     (1, None), contains='incomplete workflow mutation'),
    'cas': Trial('stale-state', 'write-state', ('progress/work/one.json',), (1, 2), 'version'),
    'hook': Trial('hook-mark', 'workflow', ('run-hook', *FEATURE, '--event', 'on_review_start'), (0, True), 'mark'),
    'approve': Trial('spec_ready', 'workflow', ('approve', *HUMAN), (1, False), 'approved', 'an order cannot approve'),
    'waive': Trial('review-stale', 'workflow', ('review', *HUMAN, '--decision', 'waived', '--reason', 'owner'),
                   (1, 'approved'), 'review', 'an order cannot waive'),
    'verified': Trial('verified-only', 'integrate', ('feat/one',), (0, True), 'verified', 'full verification of'),
    'filtered': Trial('lfs', 'integrate', ('feat/one',), (0, True), 'filtered', 'full verification of'),
    'unsaved': Trial('unsaved', 'integrate', ('feat/one',), (1, False), 'verified', 'nothing was checked'),
}
for kind in ('merged', 'fast-forward', 'squashed', 'rebased'):
    TRIALS[kind] = Trial(kind, 'workflow', DONE, (0, 'done'), 'status')


def effect(world, name):
    root = world / 'project'
    if not name:
        return None
    if name == 'ran':
        return (root / 'ran').exists()
    if name == 'cache':
        return 'check' in json.loads((root / '.harness/check-cache.json').read_bytes())
    if name == 'proof':
        path = root / '.git/smff/checks.json'
        return path.exists() and bool(json.loads(path.read_bytes()))
    if name == 'verified':
        return any((world / 'verify/logs').glob('*.log'))
    if name == 'filtered':
        return all((world / checkout / 'one').read_bytes() == b'a\n' for checkout in ('project', 'verify/tree'))
    if name == 'mark':
        return (world / 'home/saw-mark').exists()
    if name == 'version':
        return json.loads((root / 'progress/work/one.json').read_bytes())['version']
    if name == 'review':
        return json.loads((root / 'progress/proofs/one.json').read_bytes())['review']['decision']
    row = json.loads((root / 'feature_list.json').read_bytes())['features'][0]
    if name == 'approved':
        return 'spec_approval' in row
    if name == 'status':
        return row['status']
    raise ValueError(name)


def ask(world, trial, prefix, *, intact=True):
    """Run exactly one gate, also usable with a Rust command prefix."""
    args = ['began ' + projects.git(world, 'rev-parse', 'HEAD').decode().strip() if arg == '{began}' else arg
            for arg in trial.args]
    _, status, out, err = observe.run(world, [*prefix, *args], case=trial.case(), timeout=12)
    answer = status, effect(world, trial.effect)
    if b'Traceback (most recent call last)' in err or intact and (
            answer != trial.expected or trial.contains.encode() not in out + err):
        raise observe.Failure(f'{trial.project}: {answer} instead of {trial.expected}: {out!r} {err!r}')
    return answer


def check(commands):
    """Use only the supplied commands. No compiler, installed program or default language."""
    for trial in TRIALS.values():
        with projects.temporary(trial.project) as world:
            ask(world, trial, commands[trial.gate])
