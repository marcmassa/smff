"""State-changing workflow operations; each one validates the state it writes.

Transitions, command hooks, approval and hook recovery live here. What needs a work
record is in workflow_updates (module `team`). Repository validation is in
workflow_check, re-exported so existing callers keep one entry point.
"""
import copy
from pathlib import Path
import subprocess

from approval import digest_from_spec_dir
import optional
import proofs
from workflow import (active_policy, find_feature, spec_directory, spec_state, validate_transition)
from workflow_check import check_repository  # noqa: F401
from workflow_state import (_approve_unmanaged, _recover_unmanaged, check_record, load_state,  # noqa: F401
                            load_state_text, read_record, read_record_text, record_relative)
from workflow_store import (FEATURE_LIST, StateConflict, load_json, refuse_incomplete, render_json,
                            repository_path, workflow_lock, write_state_json)

HOOKS = {'spec_ready': 'on_spec_created', 'in_progress': 'on_spec_approved',
         'done': 'on_feature_done'}
COMMAND_EVENTS = {'on_implementation_start', 'on_implementation_complete', 'on_review_start',
                  'on_review_complete', 'on_check_pass'}


def registered_hooks(root_path, event):
    manifest = root_path / '.agents/agentic.json'
    if not event or not manifest.is_file():
        return []
    return [hook for hook in load_json(manifest).get('hooks', []) if hook.get('event') == event]


def _run_hooks(root_path, event, feature):
    command = [str(root_path / 'hooks/run-hooks.sh'), event, '--feature-id', feature['id'],
               '--feature-name', feature['name']]
    try:
        result = subprocess.run(command, cwd=str(root_path), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, universal_newlines=True)
    except OSError as error:
        return 1, str(error)
    return result.returncode, result.stdout


def _started(event, target):
    return {'event': event, 'target': target, 'state': 'started',
            'recovery': 'human-confirmation-required'}


def _settle_hooks(root_path, feature, event, hooks):
    """Run hooks once, outside the lock; then record only their outcome on current state.

    A crash leaves the 'started' marker, which blocks like a failure. If the hook
    itself changed workflow state, the outcome is not guessed: an error is raised
    and the remaining marker requires workflow-recover.
    """
    code, output = _run_hooks(root_path, event, feature)
    required = any(hook.get('on_failure') == 'error' for hook in hooks)
    failure = {'event': event, 'state': 'failed', 'error': output[-2000:],
               'recovery': 'human-confirmation-required'}
    with workflow_lock(root_path):
        _root, list_text, data = load_state_text(root_path)
        current = find_feature(data, feature['id'])
        record_text, record = read_record_text(root_path, current)
        holder = record if record is not None else current
        marker = holder.get('pending_hook')
        if not isinstance(marker, dict) or marker.get('event') != event or \
                marker.get('state') != 'started':
            raise StateConflict('workflow state changed while the {} hook ran (exit {}); its '
                                'outcome was not recorded, inspect and run workflow-recover'
                                .format(event, code))
        failure['target'] = marker.get('target')
        if code == 0:
            holder.pop('pending_hook')
            outcome = {'hook_failed': False}
        elif required:
            holder['pending_hook'] = failure
            if record is not None:
                record.setdefault('hook_failures', []).append(failure)
            outcome = {'hook_failed': True, 'event': event}
        else:
            holder.pop('pending_hook')
            if record is not None:
                record.setdefault('hook_warnings', []).append(failure)
            outcome = {'hook_failed': False, 'hook_warning': event}
        if record is not None:
            check_record(root_path, record)
            write_state_json(root_path, record_relative(current), record_text, record)
        else:
            write_state_json(root_path, FEATURE_LIST, list_text, data)
    return outcome


def mutate_transition(root, feature_id, target, context=None):
    """Validate the on-disk state under the lock, commit it with CAS, then run hooks."""
    root_path = Path(root).resolve()
    optional.require_configured(root_path)
    with workflow_lock(root_path):
        _root, list_text, data = load_state_text(root_path)
        refuse_incomplete(root_path)
        feature = find_feature(data, feature_id)
        policy, same = active_policy(root_path), target == feature.get('status')
        if same and not (policy is None and target == 'in_progress' and not proofs.noted(root_path, feature)):
            raise ValueError('transition must change status')
        record_text, record = read_record_text(root_path, feature)
        if policy is None and record is not None:
            raise ValueError('work records exist but team_policy is not active')
        merged = dict(context or {}, root=root_path, feature_data=data)
        validation = validate_transition(feature, target, record, (record or {}).get('evidence'),
                                         policy, merged)
        updated = copy.deepcopy(data)
        updated_feature = find_feature(updated, feature_id)
        updated_feature['status'] = target
        event = HOOKS.get(target)
        hooks = [] if same else registered_hooks(root_path, event)
        if record is None:
            # Without a record the origin lives on the feature, so blocking cannot skip a gate.
            updated_feature.pop('blocked_from', None)
            if target == 'blocked':
                updated_feature['blocked_from'] = feature['status']
            if target == 'in_progress' and feature.get('sdd') is not False \
                    and 'spec_approval' not in feature:
                # Bind the spec as it stands when implementation starts; later edits are caught.
                updated_feature['spec_approval'] = dict(
                    spec_state(spec_directory(root_path, feature)),
                    assurance='recorded-at-transition-not-a-human-decision')
            if hooks:
                updated_feature['pending_hook'] = _started(event, target)
            if target == 'in_progress':
                updated_feature['proofs'] = proofs.start(root_path, feature)
            elif target == 'done':
                proofs.close(root_path, feature, validation['closed'])
            write_state_json(root_path, FEATURE_LIST, list_text, updated)
        else:
            new_record = optional.gate('team', 'workflow_managed').next_record(record, target, merged, validation)
            if hooks:
                new_record['pending_hook'] = _started(event, target)
            optional.gate('team', 'workflow_io').commit_transition(root_path, feature_id, target, [
                (record_relative(feature), record_text, render_json(new_record)),
                (FEATURE_LIST, list_text, render_json(updated))])
    outcome = {'status': target, 'hook_failed': False, 'legacy': validation['legacy']}
    if 'approval' in validation:
        outcome['assurance'] = validation['approval']['assurance']
    elif validation['legacy']:
        outcome['assurance'] = validation['assurance']
    if 'closed' in validation:
        outcome['closed'] = validation['closed']
    if hooks:
        outcome.update(_settle_hooks(root_path, updated_feature, event, hooks))
    return outcome


def run_lifecycle_hook(root, feature_id, event):
    """Run a command-level hook (review, implementation) with the same failure record."""
    if event not in COMMAND_EVENTS:
        raise ValueError('unsupported command hook event: ' + str(event))
    root_path = Path(root).resolve()
    hooks = registered_hooks(root_path, event)
    with workflow_lock(root_path):
        _root, list_text, data = load_state_text(root_path)
        refuse_incomplete(root_path)
        feature = find_feature(data, feature_id)
        record_text, record = read_record_text(root_path, feature)
        if active_policy(root_path) is not None and record is None:
            raise ValueError('active team policy requires a work record for ' + feature_id)
        holder = record if record is not None else feature
        if holder.get('pending_hook'):
            raise ValueError('a failed lifecycle hook is pending; run workflow-recover first')
        if not hooks:
            return {'event': event, 'hooks': 0, 'hook_failed': False}
        holder['pending_hook'] = _started(event, feature.get('status'))
        if record is not None:
            write_state_json(root_path, record_relative(feature), record_text, record)
        else:
            write_state_json(root_path, FEATURE_LIST, list_text, data)
    outcome = {'event': event, 'hooks': len(hooks)}
    outcome.update(_settle_hooks(root_path, feature, event, hooks))
    return outcome


def record_approval(root, feature_id, reviewer, role, evidence_ref, pull_request=None, read=None):
    """Store a declared human decision bound to current spec bytes, those of the digest `read` if it is given. Not authentication.

    In repository mode the decision names the pull request whose provider review
    the trusted verifier will check; until then it is pending-trusted-verification.
    """
    with workflow_lock(root):
        root_path, text, data = load_state_text(root)
        if active_policy(root_path) is None:
            return _approve_unmanaged(root_path, text, data, feature_id, reviewer, evidence_ref,
                                      pull_request, read)
    return optional.gate('team', 'workflow_updates').record_approval(root, feature_id, reviewer, role, evidence_ref,
                                                                     pull_request, read)


def review_unmanaged(root, feature_id, **said):
    """Record the review of a feature, or who waived it, in a project without a team policy."""
    with workflow_lock(root):
        root_path, _text, data = load_state_text(root)
        refuse_incomplete(root_path)
        feature = find_feature(data, feature_id)
        if feature.get('status') != 'in_progress':
            raise ValueError('{} is {}: only a feature in progress is reviewed'.format(feature_id, feature.get('status')))
        return proofs.review(root_path, feature, **said)


def recover_hook(root, feature_id, event, authorized_by, evidence_ref):
    """Record a human decision to continue; side effects are deliberately not rerun."""
    with workflow_lock(root):
        root_path, text, data = load_state_text(root)
        if active_policy(root_path) is None:
            return _recover_unmanaged(root_path, text, data, feature_id, event, authorized_by,
                                      evidence_ref)
    return optional.gate('team', 'workflow_updates').recover_hook(root, feature_id, event, authorized_by, evidence_ref)


def spec_digest_for(root, relative):
    root_path = Path(root).resolve()
    return digest_from_spec_dir(repository_path(root_path, relative, 'spec directory'))
