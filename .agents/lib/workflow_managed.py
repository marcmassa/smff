"""What a team policy adds to a transition and to the check of the repository; no function here mutates state.

The core (workflow, workflow_ops, workflow_check) comes here through optional.gate when the project's
manifest declares a team policy, and never judges such a project without this file.
"""
import copy
import json

from approval import digest_from_spec_dir, task_structure_digest
from approval_managed import verify_approval
from classification import require_lightweight_history, validate_classification
from evidence import requirement_ids, validate_checks, validate_closing_review, validate_evidence
import git_candidate
import git_state
import ownership
from spec_paths import accepted_spec_dirs
from spec_text import validate_tasks
from team_policy import (HIGH_RISK, load_active_policy, validate_work,  # noqa: F401  (the core loads it from here)
                         verify_scenario_acceptance)
from workflow import (FULL_EDGES, GATE_STATUSES, LIGHT_EDGES, _check_concurrency, _check_edge, _text_required,
                      find_feature, spec_directory, validate_feature_list, validate_transition)
from workflow_check import WORK
from workflow_io import validate_record
from workflow_store import FEATURE_LIST, load_json, read_state_json, repository_path

NO_RECORD_ALLOWED = {'pending', 'spec_ready', 'blocked'}


def _candidate(root, record, context):
    """Bind closure to HEAD and a matching tree, or a stored record to its own revision."""
    if context.get('recorded_state'):
        revision = git_candidate.require_commit(root, record['revision'], 'record revision')
        git_candidate.require_ancestor(root, revision, git_state.head(root), 'record revision')
        return revision
    current = git_state.head(root)
    requested = context.get('revision')
    if requested and requested != current:
        raise ValueError('requested revision is not the current candidate: ' + current)
    dirty = git_candidate.candidate_paths_dirty(root)
    if dirty:
        raise ValueError('working tree differs from candidate: ' + ', '.join(sorted(dirty)[:10]))
    return current


def _verify_full_approval(record, policy, root, spec_dir, context, candidate):
    tasks = (spec_dir / 'tasks.md').read_bytes()
    assurance = verify_approval(record, digest_from_spec_dir(spec_dir), policy,
                                context.get('trusted_review'), task_structure_digest(tasks),
                                candidate)
    approved = git_candidate.require_commit(root, record['approval'].get('approved_revision'),
                                        'approved_revision')
    git_candidate.require_ancestor(root, approved, candidate, 'approved_revision')
    return assurance


def _validate_full(feature, target, record, evidence, policy, context, root):
    accepted = accepted_spec_dirs(root, feature)
    if record['spec_dir'] not in accepted:
        raise ValueError('work record spec_dir must be ' + ' or '.join(accepted))
    if target not in GATE_STATUSES:
        return {}
    spec_dir = spec_directory(root, feature)
    result = {'spec_digest': digest_from_spec_dir(spec_dir)}
    if target == 'spec_ready':
        return result
    candidate = _candidate(root, record, context) if target == 'done' else git_state.head(root)
    git_candidate.require_commit(root, record['revision'], 'record revision')
    result['approval'] = _verify_full_approval(record, policy, root, spec_dir, context, candidate)
    if target == 'done':
        identifiers = requirement_ids((spec_dir / 'requirements.md').read_text(encoding='utf-8'))
        validate_tasks((spec_dir / 'tasks.md').read_text(encoding='utf-8'))
        # A stored closure is judged in its own revision: later commits may rename its tests.
        validate_evidence(identifiers, evidence, candidate, root, policy, record['owner'],
                          working_tree=not context.get('recorded_state'))
        validate_checks(record.get('checks'), candidate)
        validate_closing_review(record.get('closing_review'), record['owner'], policy, candidate)
        result['revision'] = candidate
    return result


def _lightweight_intake(record, policy, root, feature):
    data = record.get('lightweight')
    if not isinstance(data, dict):
        raise ValueError('lightweight work requires a lightweight record')
    validate_classification(policy, data)
    require_lightweight_history(root, feature)
    for field in ('scope', 'risk_rationale', 'author_role'):
        _text_required(data.get(field), 'lightweight work missing ' + field)
    flags = data.get('risk_flags')
    if not isinstance(flags, dict) or set(flags) != HIGH_RISK or any(
            value is not False for value in flags.values()):
        raise ValueError('lightweight work requires explicit false risk flags')
    return data


def _validate_lightweight(feature, target, record, policy, context, root):
    if target not in ('in_progress', 'done'):
        return {}
    data = _lightweight_intake(record, policy, root, feature)
    if target != 'done':
        return {}
    candidate = _candidate(root, record, context)
    review = record.get('closing_review')
    validate_closing_review(review, record['owner'], policy, candidate, require_human=False)
    validate_checks(record.get('checks'), candidate)
    validate_work(policy, {'author': data['author_role'], 'risk': 'lightweight',
                           'scope': data['scope'], 'risk_rationale': data['risk_rationale'],
                           'acceptance_evidence': data.get('acceptance_evidence'),
                           'closing_reviewer': review.get('role'),
                           'risk_flags': data['risk_flags']})
    return {'revision': candidate}


def validate_managed(feature, target, current, record, evidence, policy, context, root):
    """The rest of workflow.validate_transition, for a project with a team policy."""
    if record is None:
        raise ValueError('active team policy requires a work record for ' + feature['id'])
    validate_record(record)
    if record['feature_id'] != feature['id']:
        raise ValueError('feature and work record identifiers differ')
    if record['status'] != current:
        raise ValueError('feature_list and work record status differ')
    if (record['risk'] == 'full') != (feature.get('sdd') is not False):
        raise ValueError('work record risk does not match the feature sdd classification')
    if record.get('pending_hook') and target != 'blocked':
        raise ValueError('failed lifecycle hook {} requires explicit recovery (workflow-recover)'
                         .format(record['pending_hook'].get('event')))
    full = record['risk'] == 'full'
    # A missing blocked_from must not widen the return path, hence the empty default.
    _check_edge(current, target, context.get('reason'), record.get('blocked_from', ''),
                FULL_EDGES if full else LIGHT_EDGES)
    if target == 'in_progress':
        _check_concurrency(feature, context.get('feature_data'), policy)
        ownership.check_start(root, feature, record, context.get('feature_data'))
    details = (_validate_full(feature, target, record, evidence, policy, context, root) if full
               else _validate_lightweight(feature, target, record, policy, context, root))
    details.update({'legacy': False, 'current': current, 'target': target})
    return details


def next_record(record, target, context, validation):
    """The work record once the transition has happened."""
    updated = copy.deepcopy(record)
    current = record['status']
    updated['status'] = target
    if target == 'blocked':
        updated['blocked_from'] = current
        updated['blocked_reason'] = context['reason']
    elif current == 'blocked':
        updated.pop('blocked_from', None)
        updated.pop('blocked_reason', None)
    if current == 'done' and target == 'in_progress':
        updated.setdefault('completion_history', []).append({
            'reason': context['reason'], 'revision': record['revision'],
            'evidence': record.get('evidence'), 'checks': record.get('checks'),
            'closing_review': record.get('closing_review')})
        updated['evidence'] = []
        updated.pop('checks', None)
        updated.pop('closing_review', None)
    if validation.get('revision'):
        updated['revision'] = validation['revision']
    return updated


def _verify_scenarios(root_path, policy):
    manifest = load_json(root_path / '.agents/agentic.json')
    configured = manifest.get('team_policy_scenarios')
    if not configured:
        raise ValueError('an active team_policy requires reviewed team_policy_scenarios')
    scenarios = load_json(repository_path(root_path, configured, 'team_policy_scenarios'))
    verify_scenario_acceptance(root_path, policy, scenarios)


def _json_at(root_path, revision, relative):
    content = git_candidate.optional_blob_at(root_path, revision, relative, relative)
    if content is None:
        return None
    try:
        return json.loads(content.decode('utf-8'))
    except ValueError:
        raise ValueError('{} at adoption_revision is not valid JSON'.format(relative))


def historical_exemptions(root_path, data, policy, recorded):
    """Features exempt from records: done before adoption, and still done now."""
    historical = policy.get('historical_features', [])
    if not historical:
        return set()
    baseline = git_candidate.require_commit(root_path, policy['adoption_revision'], 'adoption_revision')
    git_candidate.require_ancestor(root_path, baseline, git_state.head(root_path), 'adoption_revision')
    manifest = _json_at(root_path, baseline, '.agents/agentic.json')
    if isinstance(manifest, dict) and manifest.get('team_policy'):
        raise ValueError('adoption_revision must predate team_policy activation')
    before = _json_at(root_path, baseline, FEATURE_LIST)
    done_then = set()
    if before is not None:
        done_then = {item.get('id') for item in validate_feature_list(before)['features']
                     if item.get('status') == 'done'}
    for identifier in historical:
        if identifier in recorded:
            raise ValueError(identifier + ' is in historical_features but has a work record')
        if find_feature(data, identifier).get('status') != 'done':
            raise ValueError(identifier + ' is historical but not done; reopening it requires '
                             'a work record and the full gates')
        if identifier not in done_then:
            raise ValueError(identifier + ' was not done at adoption_revision; only work closed '
                             'before adoption may be historical')
    return set(historical)


def _validate_record_file(root_path, data, policy, name):
    text, record = read_state_json(root_path, '{}/{}'.format(WORK, name))
    validate_record(record)
    feature = find_feature(data, record['feature_id'])
    if name != feature['name'] + '.json':
        raise ValueError('{} must be named {}.json'.format(name, feature['name']))
    pending = record.get('pending_hook')
    if pending:
        raise ValueError('{}: failed lifecycle hook {} requires explicit recovery '
                         '(workflow-recover)'.format(feature['id'], pending.get('event')))
    status = feature.get('status')
    if status not in ('spec_ready', 'in_progress', 'done'):
        if record['status'] != status:
            raise ValueError(feature['id'] + ': feature_list and work record status differ')
        return feature, record, None
    result = validate_transition(feature, status, record, record.get('evidence'), policy, {
        'root': root_path, 'feature_data': data, 'recorded_state': True})
    return feature, record, result


def check_managed(root_path, data, policy, records):
    """The rest of workflow_check.check_repository, for a project with a team policy."""
    _verify_scenarios(root_path, policy)
    seen, pending_trust = {}, 0
    for name in records:
        feature, record, result = _validate_record_file(root_path, data, policy, name)
        seen[feature['id']] = record
        if result and result.get('approval', {}).get('assurance') == 'pending-trusted-verification':
            pending_trust += 1
    ownership.validate_repository(root_path, data, seen)
    historical = historical_exemptions(root_path, data, policy, seen)
    committed = git_candidate.paths_in_history(root_path, WORK + '/')
    for feature in data['features']:
        if feature.get('id') in seen or feature.get('id') in historical:
            continue
        if '{}/{}.json'.format(WORK, feature.get('name')) in committed:
            raise ValueError('{}: its committed work record is missing; restore it with git'
                             .format(feature.get('id')))
        if feature.get('status') not in NO_RECORD_ALLOWED:
            raise ValueError('{} is {} with no work record under the active team policy'.format(
                feature.get('id'), feature.get('status')))
    message = '[PASS] team policy and {} work record(s) validated'.format(len(seen))
    if pending_trust:
        message += ('; {} repository-mode approval(s) are pending-trusted-verification: only the '
                    'required trusted CI check at merge authenticates them'.format(pending_trust))
    return message
