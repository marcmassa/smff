"""Revalidate all stored workflow state; run by check.sh through workflow-check.

Missing managed state fails: an active team_policy with no feature_list.json,
a symlinked or malformed record, an unrecovered hook, or a feature in a gated
status without a record. The only exception is a historical feature that was
already done at the policy's adoption_revision, before team_policy existed.
"""
from pathlib import Path

import optional
import proofs
from safe_fs import list_directory
from workflow import (active_policy, effective_max_concurrent, find_feature, spec_directory,
                      validate_feature_list, verify_spec_approval)
from workflow_store import FEATURE_LIST, read_state_json, refuse_incomplete

WORK = 'progress/work'


def work_record_names(root_path):
    """Record file names; anything but a regular .json file under that name is refused."""
    names = []
    for name, kind in list_directory(root_path, WORK):
        if name.startswith('.') or not name.endswith('.json'):
            continue
        if kind != 'file':
            raise ValueError('{}/{} must be a regular file, not a {}'.format(WORK, name, kind))
        names.append(name)
    return names


def check_repository(root):
    root_path = Path(root).resolve()
    refuse_incomplete(root_path)
    policy = active_policy(root_path)
    records = work_record_names(root_path)
    _text, data = read_state_json(root_path, FEATURE_LIST)
    if data is None:
        if policy is not None:
            raise ValueError('feature_list.json is missing while team_policy is active')
        if records:
            raise ValueError('work records exist without feature_list.json')
        return '[SKIP] strict workflow (no feature_list.json and no team_policy)'
    validate_feature_list(data)
    unrecovered = [item.get('id') for item in data['features'] if item.get('pending_hook')]
    if unrecovered:
        raise ValueError('failed lifecycle hook for {} requires explicit recovery '
                         '(workflow-recover)'.format(', '.join(map(str, unrecovered))))
    in_progress = [item for item in data['features'] if item.get('status') == 'in_progress']
    limit = effective_max_concurrent(data, policy)
    # A reviewed feature gave its place to the next one. If changes are asked for, both go on, and the fix must be able to pass.
    building = [str(item.get('id')) for item in in_progress if policy or not proofs.decision(root_path, item)]
    if len(building) > limit:
        raise ValueError('maxConcurrent {} exceeded: {}'.format(limit, ', '.join(building)))
    if policy is None:
        if records:
            raise ValueError('work records require team_policy; examples are not active defaults')
        unusual, bound = proofs.exceptions(root_path, data['features']), 0
        for item in in_progress:
            if item.get('spec_approval') is not None and item.get('sdd') is not False:
                find_feature(data, item.get('id'))
                verify_spec_approval(item, spec_directory(root_path, item))
                bound += 1
        return ('[SKIP] strict workflow (no team_policy opt-in; declared in .agents/agentic.json); '
                '{} in-progress approved spec(s) unchanged{}'.format(bound, unusual and '\n  [WARN] not as usual: ' + unusual))
    return optional.gate('team', 'workflow_managed').check_managed(root_path, data, policy, records)
