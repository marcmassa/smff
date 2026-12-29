"""Shared SDD transition validation; no function in this module mutates state."""
from pathlib import Path
import re

from approval import digest_from_spec_dir, task_structure_digest
import optional
import proofs
from spec_paths import gate_spec_dir
from spec_text import validate_tasks
from workflow_store import load_json, refuse_incomplete

STATUSES = {'pending', 'spec_ready', 'in_progress', 'done', 'blocked'}
GATE_STATUSES = {'spec_ready', 'in_progress', 'done'}
ARTIFACTS = ('requirements.md', 'design.md', 'tasks.md')
SAFE_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
FULL_EDGES = {('pending', 'spec_ready'), ('spec_ready', 'in_progress'), ('in_progress', 'done'),
              ('pending', 'blocked'), ('spec_ready', 'blocked'), ('in_progress', 'blocked')}
LIGHT_EDGES = {('pending', 'in_progress'), ('in_progress', 'done'),
               ('pending', 'blocked'), ('in_progress', 'blocked')}


def active_policy(root):
    """The validated team policy, or None when the manifest declares none: `team_policy` absent, null, false or empty.

    Nothing else reads as no policy. A manifest that cannot be read fails, and so does a declared
    policy without the module `team`, whose code is the only one that may judge the project.
    """
    manifest = Path(root) / '.agents/agentic.json'
    if not manifest.is_file() or not load_json(manifest).get('team_policy'):
        return None
    policy = optional.gate('team', 'workflow_managed').load_active_policy(root)
    if policy is None:
        raise ValueError('team_policy was removed from the manifest while it was read')
    return policy


def validate_feature_list(data):
    if not isinstance(data, dict) or not isinstance(data.get('features'), list) or not all(
            isinstance(item, dict) for item in data['features']):
        raise ValueError('feature_list.json must be an object with a features array of objects')
    return data


def feature_identity(feature):
    for field in ('id', 'name'):
        if not isinstance(feature.get(field), str) or not SAFE_NAME.match(feature[field]):
            raise ValueError('feature {} is not a safe identifier'.format(field))


def find_feature(feature_data, feature_id):
    validate_feature_list(feature_data)
    matches = [item for item in feature_data.get('features', []) if item.get('id') == feature_id]
    if len(matches) != 1:
        raise ValueError('feature not found or duplicated: ' + str(feature_id))
    feature_identity(matches[0])
    return matches[0]


def spec_directory(root, feature):
    """Return specs/<ID>-<name>, the only spec a feature may be judged against.

    The legacy specs/<name> stands in for it only while specs/<ID>-<name> does not exist.
    """
    root_path = Path(root).resolve()
    expected = root_path / gate_spec_dir(root_path, feature)
    if expected.resolve() != expected:
        raise ValueError('spec directory must not be redirected by a symlink')
    for name in ARTIFACTS:
        if (expected / name).is_symlink() or not (expected / name).is_file():
            raise ValueError('missing spec artifact: ' + name)
    return expected


def effective_max_concurrent(feature_data, policy):
    """An explicit team policy may raise the limit; otherwise honor feature_list rules."""
    if policy and 'max_concurrent' in policy:
        return policy['max_concurrent']
    limit = feature_data.get('rules', {}).get('maxConcurrent', 1)
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError('rules.maxConcurrent must be a positive integer')
    return limit


def _check_concurrency(feature, feature_data, policy, root=None):
    """Without a team policy, a feature whose review is done waits for the main line and holds no place."""
    if not isinstance(feature_data, dict):
        raise ValueError('concurrency cannot be checked without the feature list')
    others = [item.get('id') for item in feature_data.get('features', [])
              if item.get('status') == 'in_progress' and item.get('id') != feature.get('id')
              and (policy or proofs.decision(root, item) not in proofs.REVIEWED)]
    limit = effective_max_concurrent(feature_data, policy)
    if len(others) + 1 > limit:
        raise ValueError('maxConcurrent {} exceeded; already in_progress: {}'.format(
            limit, ', '.join(others)))


def _text_required(value, message):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(message)


def _check_edge(current, target, reason, blocked_from, edges):
    if target == current:
        if target not in GATE_STATUSES:
            raise ValueError('transition must change status')
    elif current == 'done':
        if target != 'in_progress':
            raise ValueError('done work may only reopen to in_progress')
        _text_required(reason, 'reopening done requires a reason')
    elif current == 'blocked':
        if blocked_from is not None and target != blocked_from:
            raise ValueError('blocked work may only return to its previous status')
        if target not in ('pending', 'spec_ready', 'in_progress'):
            raise ValueError('illegal SDD transition: blocked -> ' + target)
    elif (current, target) not in edges:
        raise ValueError('illegal SDD transition: {} -> {}'.format(current, target))
    if target == 'blocked':
        _text_required(reason, 'blocked transition requires a reason')


def spec_state(spec_dir, read=None):
    """Digests that bind an approval to the spec bytes; tasks.md ignores completion markers. `read`: the only one that counts."""
    digest = digest_from_spec_dir(spec_dir)
    if read is not None and read != digest:
        raise ValueError('this is not the text that was read: requirements.md or design.md changed; read them again')
    return {'spec_digest': digest,
            'task_digest': task_structure_digest((spec_dir / 'tasks.md').read_bytes())}


def verify_spec_approval(feature, spec_dir):
    """Without a team policy: a recorded approval must still match the spec. None = not recorded."""
    approval = feature.get('spec_approval')
    if approval is None:
        return None
    if not isinstance(approval, dict):
        raise ValueError('spec_approval must be an object')
    current = spec_state(spec_dir)
    if approval.get('spec_digest') != current['spec_digest']:
        raise ValueError('{}: approved requirements/design changed; a human must re-approve '
                         '(workflow-approve)'.format(feature.get('id')))
    if approval.get('task_digest') != current['task_digest']:
        raise ValueError('{}: tasks.md changed beyond completion markers; a human must re-approve '
                         '(workflow-approve)'.format(feature.get('id')))
    return approval


def _validate_unmanaged(feature, target, current, context, root):
    """Projects without a team policy keep the structural gates, labeled as such."""
    sdd = feature.get('sdd') is not False
    origin = feature.get('blocked_from')
    if current == 'blocked' and target != 'blocked' and not isinstance(origin, str):
        # Blocked by hand, so the origin is unknown: re-enter before the gates, never past them.
        origin = None
        if target not in (('pending', 'spec_ready') if sdd else ('pending',)):
            raise ValueError('blocked work with no recorded origin may only return to pending{}'
                             .format(' or spec_ready' if sdd else ''))
    _check_edge(current, target, context.get('reason'), origin, FULL_EDGES if sdd else LIGHT_EDGES)
    approval, closed = None, {}
    if target == 'in_progress' and (current != target or proofs.noted(root, feature)):  # else it only notes a start of before
        _check_concurrency(feature, context.get('feature_data'), None, root)
    if sdd and target in GATE_STATUSES:
        spec_dir = spec_directory(root, feature)
        if target != 'spec_ready':
            approval = verify_spec_approval(feature, spec_dir)
        if target == 'done':
            validate_tasks((spec_dir / 'tasks.md').read_text(encoding='utf-8'))
    if target == 'in_progress':
        proofs.check_start(root, feature, approval)
    elif target == 'done' and current != 'done':  # what is closed is not judged again
        missing, closed['closed'] = proofs.judge(root, feature, _full_required(root), context.get('revision'))
        if missing:
            raise ValueError('{} cannot be done yet:{}'.format(feature['id'], ''.join('\n  - ' + one for one in missing)))
    return {'legacy': True, 'current': current, 'target': target, **closed,
            'assurance': 'no-team-policy-structural-gates-only',
            'spec_approval': 'unchanged-since-approval' if approval else 'not-recorded'}


def _full_required(root):
    """`verification.require_full_before_done`: under a team policy HEAD (or its tree) must have passed `verify`; without one, only
    a run of `./check.sh --full` on the main line is a proof."""
    manifest = load_json(root / '.agents/agentic.json') if (root / '.agents/agentic.json').exists() else {}
    settings = (manifest or {}).get('verification') or {}
    if not isinstance(settings, dict):
        raise ValueError('verification must be an object')
    required = settings.get('require_full_before_done', False)
    if not isinstance(required, bool):
        raise ValueError('verification.require_full_before_done must be a boolean')
    return required


def validate_transition(feature, target, record, evidence, policy, context):
    """Return transition metadata or raise ValueError, without mutating anything."""
    if target not in STATUSES:
        raise ValueError('unsupported target status')
    current = feature.get('status')
    if current not in STATUSES:
        raise ValueError('feature status is invalid')
    feature_identity(feature)
    root = Path(context['root']).resolve()
    refuse_incomplete(root)
    active = active_policy(root)
    policy = active if active is not None else policy
    if target == 'done' and policy is not None and _full_required(root):
        ok, why = optional.gate('factory', 'verify').passed(root)
        if not ok:
            raise ValueError(why)
    pending = feature.get('pending_hook')
    if pending is not None and target != 'blocked':
        raise ValueError('failed lifecycle hook {} requires explicit recovery (workflow-recover)'
                         .format(pending.get('event') if isinstance(pending, dict) else pending))
    if policy is None:
        if record is not None:
            raise ValueError('work records require an active team_policy')
        return _validate_unmanaged(feature, target, current, context, root)
    return optional.gate('team', 'workflow_managed').validate_managed(feature, target, current, record, evidence,
                                                                      policy, context, root)
