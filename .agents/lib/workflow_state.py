"""State and work records as they are on disk, and the approval and recovery of a project without a team policy.

The caller of a function that takes `text` holds the workflow lock, and the write goes
through only if the file still has that text.
"""
from pathlib import Path

import optional
from workflow import active_policy, find_feature, spec_directory, spec_state, validate_feature_list
from workflow_store import FEATURE_LIST, read_state_json, write_state_json


def record_relative(feature):
    return 'progress/work/{}.json'.format(feature['name'])


def load_state_text(root):
    root_path = Path(root).resolve()
    text, data = read_state_json(root_path, FEATURE_LIST)
    if text is None:
        raise ValueError('feature_list.json not found')
    return root_path, text, validate_feature_list(data)


def load_state(root):
    root_path, _text, data = load_state_text(root)
    return root_path, data


def check_record(root_path, record):
    """Only a team policy reads what a record says: a project without one refuses that there is a record."""
    if active_policy(root_path) is not None:
        optional.gate('team', 'workflow_io').validate_record(record)
    elif not isinstance(record, dict):
        raise ValueError('work record must be an object')


def read_record_text(root_path, feature):
    """Return (text, record) or (None, None); symlinks and malformed JSON are refused."""
    text, record = read_state_json(root_path, record_relative(feature))
    if text is not None:
        check_record(root_path, record)
    return text, record


def read_record(root_path, feature):
    return read_record_text(root_path, feature)[1]


def _approve_unmanaged(root_path, text, data, feature_id, reviewer, evidence_ref, pull_request, read=None):
    """Without a policy there are no roles: bind the declared decision to the spec bytes."""
    feature = find_feature(data, feature_id)
    if feature.get('sdd') is False:
        raise ValueError('non-sdd work has no spec approval')
    if feature.get('status') not in ('spec_ready', 'in_progress', 'blocked', 'done'):
        raise ValueError('approval requires a spec_ready, in_progress, blocked, or done feature')
    if pull_request is not None:
        raise ValueError('--pull-request applies only to repository review mode')
    for value in (reviewer, evidence_ref):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('approval requires a declared reviewer and evidence reference')
    feature['spec_approval'] = dict(spec_state(spec_directory(root_path, feature), read),
                                    reviewer=reviewer, evidence_ref=evidence_ref,
                                    assurance='declared-unmanaged-no-roles')
    write_state_json(root_path, FEATURE_LIST, text, data)
    return {'approved': feature_id, 'spec_digest': feature['spec_approval']['spec_digest'],
            'assurance': 'declared-unmanaged-no-roles'}


def _recovery(event, authorized_by, evidence_ref, assurance):
    return {'event': event, 'authorized_by': authorized_by, 'evidence_ref': evidence_ref,
            'decision': 'human-confirmed-no-automatic-rerun', 'assurance': assurance}


def _recover_unmanaged(root_path, text, data, feature_id, event, authorized_by, evidence_ref):
    """Without a policy there are no roles; the decision is recorded as declared text."""
    feature = find_feature(data, feature_id)
    pending = feature.get('pending_hook')
    if not isinstance(pending, dict) or pending.get('event') != event:
        raise ValueError('matching failed hook event is not pending')
    for value in (authorized_by, evidence_ref):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('recovery requires a declared authorizer and evidence reference')
    feature.pop('pending_hook')
    feature['last_hook_recovery'] = _recovery(event, authorized_by, evidence_ref,
                                              'declared-unmanaged-no-roles')
    write_state_json(root_path, FEATURE_LIST, text, data)
    return {'recovered': event, 'side_effects': 'not-rerun', 'assurance': 'declared-unmanaged-no-roles'}
