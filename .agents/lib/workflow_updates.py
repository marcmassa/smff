"""Operations on the work record: creation, approval, scope, evidence, checks, review, recovery.

A project has work records only under a team policy. Each change applies to the record as it is
on disk under the workflow lock (workflow_io.update_record), so concurrent commands cannot lose
updates.
"""
from pathlib import Path
import subprocess

from approval import task_structure_digest
from approval_managed import PENDING
from classification import (require_human_decision, require_lightweight_history, require_new_record,
                            validate_classification)
from evidence import requirement_ids, validate_evidence_item
import git_candidate
import git_state
import ownership
import safe_fs
from spec_paths import gate_spec_dir
from team_policy import (HIGH_RISK, authorize, load_active_policy, validate_exception,
                         validate_repository_review)
from workflow import find_feature, spec_directory, spec_state
from workflow_io import UNMANAGED, _allowed_journal_path, create_exclusive, managed, update_record, validate_record
from workflow_state import _recovery, read_record_text, record_relative
from workflow_store import JOURNAL, parse_json, render_json, workflow_lock


def _require_in_progress(feature):
    if feature['status'] != 'in_progress':
        raise ValueError('closing evidence requires an in_progress feature')


def create_record(root, feature_id, owner, branch, worktree, dependencies=(), lightweight=None):
    """Register work before it starts; a deleted record is restored, never re-registered."""
    with workflow_lock(root):
        root_path, _text, data, policy = managed(root)
        feature = find_feature(data, feature_id)
        relative = record_relative(feature)
        full = feature.get('sdd') is not False
        status = feature.get('status')
        if full and lightweight:
            raise ValueError('sdd features use the full route; lightweight fields do not apply')
        if full and status not in ('pending', 'spec_ready'):
            raise ValueError('a full SDD record is created before implementation (pending or '
                             'spec_ready); {} is {}'.format(feature_id, status))
        if safe_fs.exists(root_path, relative):
            raise ValueError('work record already exists; existing owner was not replaced')
        require_new_record(root_path, relative, feature)
        ownership.check_dependencies({item.get('id') for item in data['features']}, feature['id'],
                                     list(dependencies))
        revision = git_state.head(root_path)
        record = {'format_version': 1, 'feature_id': feature['id'], 'status': status,
                  'owner': owner, 'claim': ownership.new_claim(owner, revision),
                  'branch': branch, 'worktree': worktree,
                  'dependencies': list(dependencies), 'revision': revision,
                  'risk': 'full' if full else 'lightweight',
                  'spec_dir': gate_spec_dir(root_path, feature) if full else None,
                  'approval': None, 'handoff': None, 'evidence': []}
        if not full:
            record['lightweight'] = _lightweight_intake(root_path, policy, feature, status,
                                                        lightweight)
        validate_record(record)
        try:
            create_exclusive(root_path, relative, render_json(record))
        except FileExistsError:
            raise ValueError('work record already exists; existing owner was not replaced')
    return {'created': relative, 'risk': record['risk']}


def _lightweight_intake(root_path, policy, feature, status, lightweight):
    if not lightweight:
        raise ValueError('non-sdd work requires scope, rationale, author role, and a human '
                         'classification decision')
    if status != 'pending':
        raise ValueError('lightweight classification is recorded before work starts; {} is {}'
                         .format(feature['id'], status))
    classification = {'decision': 'lightweight', 'authorized_by': lightweight.get('classified_by'),
                      'evidence_ref': lightweight.get('classification_ref'),
                      'risk_flags_declared_false': sorted(HIGH_RISK)}
    intake = {'scope': lightweight.get('scope'), 'risk_rationale': lightweight.get('risk_rationale'),
              'author_role': lightweight.get('author_role'),
              'risk_flags': {flag: False for flag in sorted(HIGH_RISK)},
              'classification': classification}
    validate_classification(policy, intake)
    require_lightweight_history(root_path, feature)
    return intake


def record_approval(root, feature_id, reviewer, role, evidence_ref, pull_request=None, read=None):
    """Store a declared human decision bound to current spec bytes. Not authentication.

    In repository mode the decision names the pull request whose provider review
    the trusted verifier will check; until then it is pending-trusted-verification.
    """
    def mutate(root_path, feature, policy, record):
        if record['risk'] != 'full':
            raise ValueError('lightweight work has no spec approval')
        if feature['status'] not in ('spec_ready', 'in_progress', 'blocked'):
            raise ValueError('approval requires a spec_ready, in_progress, or blocked feature')
        require_human_decision(policy, 'spec_approval', role, evidence_ref)
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError('approval reviewer is required')
        spec_dir = spec_directory(root_path, feature)
        decision = {**spec_state(spec_dir, read), 'review_mode': policy['review_mode'], 'reviewer': reviewer, 'role': role,
                    'evidence_ref': evidence_ref, 'approved_revision': git_state.head(root_path),
                    'assurance': 'declared-local-decision'}
        if policy['review_mode'] == 'repository':
            config = validate_repository_review(policy.get('repository_review'))
            if not isinstance(pull_request, int) or isinstance(pull_request, bool) or pull_request < 1:
                raise ValueError('repository mode approval requires --pull-request: the reviewed PR')
            if reviewer.casefold() not in {item.casefold() for item in config['allowed_reviewers']}:
                raise ValueError('repository mode reviewer must be an allowed provider login')
            decision.update(pull_request=pull_request, assurance=PENDING)
        elif pull_request is not None:
            raise ValueError('--pull-request applies only to repository review mode')
        if record.get('approval'):
            record.setdefault('approval_history', []).append(record['approval'])
        record['approval'] = decision
        return {'approved': feature_id, 'spec_digest': decision['spec_digest'],
                'assurance': decision['assurance']}
    return update_record(root, feature_id, mutate)


def record_scope_change(root, feature_id, reason, authorized_by, affected_controls, reapproval):
    def mutate(root_path, feature, policy, record):
        spec_dir = spec_directory(root_path, feature)
        change = {'reason': reason, 'human_authorizer': authorized_by,
                  'affected_controls': list(affected_controls), 'reapproval_decision': reapproval,
                  'task_digest': task_structure_digest((spec_dir / 'tasks.md').read_bytes())}
        validate_exception(policy, change)
        record.setdefault('scope_changes', []).append(change)
        return {'recorded_scope_change': feature_id, 'reapproval_decision': reapproval}
    return update_record(root, feature_id, mutate)


def _supersede(record, keep, revision, reason):
    current, superseded = [], []
    for existing in record['evidence']:
        (current if keep(existing) else superseded).append(existing)
    record['evidence'] = current
    if superseded:
        record.setdefault('superseded_evidence', []).extend(
            dict(item, superseded_at=revision, superseded_reason=reason) for item in superseded)
    return len(superseded)


def add_evidence(root, feature_id, item):
    """Record evidence for HEAD; entries for older revisions move to superseded_evidence."""
    def mutate(root_path, feature, policy, record):
        _require_in_progress(feature)
        if record['risk'] != 'full':
            raise ValueError('requirement evidence applies to full SDD work')
        revision = git_state.head(root_path)
        entry = dict(item, revision=revision)
        spec_dir = spec_directory(root_path, feature)
        identifiers = requirement_ids((spec_dir / 'requirements.md').read_text(encoding='utf-8'))
        validate_evidence_item(entry, identifiers, revision, root_path, policy, record['owner'])
        key = (entry['requirement_id'], entry['source'])
        count = _supersede(record, lambda old: old.get('revision') == revision and (
            old.get('requirement_id'), old.get('source')) != key, revision,
            'replaced or recorded for an older revision')
        record['evidence'].append(entry)
        return {'recorded_evidence': entry['requirement_id'], 'revision': revision,
                'superseded': count}
    return update_record(root, feature_id, mutate)


def remove_evidence(root, feature_id, requirement, source, reason):
    """Retire a wrong or renamed entry explicitly; it stays in superseded_evidence."""
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError('removing evidence requires a reason')

    def mutate(root_path, feature, policy, record):
        _require_in_progress(feature)
        count = _supersede(record, lambda old: (old.get('requirement_id'), old.get('source')) !=
                           (requirement, source), git_state.head(root_path), reason)
        if not count:
            raise ValueError('no evidence entry matches {} {}'.format(requirement, source))
        return {'removed_evidence': requirement, 'source': source, 'count': count}
    return update_record(root, feature_id, mutate)


def run_checks(root, feature_id):
    """Execute check.sh itself so the stored result is observed, not declared."""
    root_path, _text, data, _policy = managed(root)
    feature = find_feature(data, feature_id)
    _require_in_progress(feature)
    if read_record_text(root_path, feature)[1] is None:
        raise ValueError('no work record for {}; run workflow-init first'.format(feature_id))
    dirty = git_candidate.candidate_paths_dirty(root_path)
    if dirty:
        raise ValueError('commit the candidate before checks: ' + ', '.join(sorted(dirty)[:10]))
    revision = git_state.head(root_path)
    result = subprocess.run(['./check.sh'], cwd=str(root_path), stdout=subprocess.DEVNULL,
                            stderr=subprocess.STDOUT)
    entry = {'id': 'check.sh', 'required': True, 'command': './check.sh', 'revision': revision,
             'result': 'passed' if result.returncode == 0 else 'failed', 'source': 'observed'}

    def mutate(root_path, feature, policy, record):
        _require_in_progress(feature)
        if git_state.head(root_path) != revision or git_candidate.candidate_paths_dirty(root_path):
            raise ValueError('candidate changed while checks were running; nothing recorded')
        record['checks'] = [check for check in record.get('checks') or []
                            if check.get('id') != 'check.sh'] + [entry]
        return {'check': entry['result'], 'revision': revision, 'exit_code': result.returncode}
    return update_record(root, feature_id, mutate)


def record_review(root, feature_id, reviewer, role, decision, evidence_ref, acceptance_evidence=None):
    def mutate(root_path, feature, policy, record):
        _require_in_progress(feature)
        authorize(policy, 'technical_review', role)
        if decision not in ('approved', 'changes_requested'):
            raise ValueError('review decision must be approved or changes_requested')
        if record['risk'] == 'lightweight':
            if not acceptance_evidence:
                raise ValueError('lightweight closing review requires acceptance evidence')
            record['lightweight']['acceptance_evidence'] = acceptance_evidence
        record['closing_review'] = {'reviewer': reviewer, 'role': role, 'decision': decision,
                                    'evidence_ref': evidence_ref,
                                    'revision': git_state.head(root_path),
                                    'assurance': 'declared-local-decision'}
        return {'review': decision, 'assurance': 'declared-local-decision'}
    return update_record(root, feature_id, mutate)


def recover_hook(root, feature_id, event, authorized_by, evidence_ref):
    """Record a human decision to continue; side effects are deliberately not rerun."""
    def mutate(root_path, feature, policy, record):
        require_human_decision(policy, 'scope', authorized_by, evidence_ref)
        pending = record.get('pending_hook')
        if not isinstance(pending, dict) or pending.get('event') != event:
            raise ValueError('matching failed hook event is not pending')
        record.setdefault('hook_recoveries', []).append(
            _recovery(event, authorized_by, evidence_ref, 'declared-local-decision'))
        record.pop('pending_hook')
        return {'recovered': event, 'side_effects': 'not-rerun'}
    return update_record(root, feature_id, mutate)


def _journal_entries(text):
    journal = parse_json(text, JOURNAL)
    if not isinstance(journal, dict) or journal.get('format_version') != 1:
        raise ValueError('unsupported or malformed transition journal; resolve it manually')
    entries = journal.get('files')
    if not isinstance(entries, list) or not entries or not isinstance(journal.get('feature_id'), str):
        raise ValueError('unsupported or malformed transition journal; resolve it manually')
    seen = set()
    for entry in entries:
        relative = entry.get('path') if isinstance(entry, dict) else None
        if not isinstance(relative, str) or not _allowed_journal_path(relative):
            raise ValueError('transition journal names a path outside workflow state')
        if relative in seen:
            raise ValueError('transition journal names a file twice')
        seen.add(relative)
        for side in ('before', 'after'):
            if not isinstance(entry.get(side), str):
                raise ValueError('transition journal entry is incomplete')
            if not isinstance(parse_json(entry[side], '{} {} text'.format(relative, side)), dict):
                raise ValueError('transition journal {} text of {} is not an object'.format(
                    side, relative))
    return journal, entries


def rollback_incomplete(root):
    """Restore pre-mutation contents; refuse if anything changed beyond the journal."""
    with workflow_lock(root):
        if not safe_fs.exists(root, JOURNAL):
            raise ValueError('no incomplete workflow mutation is recorded')
        text = safe_fs.read_text(root, JOURNAL)
        journal, entries = _journal_entries(text)
        for entry in entries:
            current = safe_fs.read_text(root, entry['path'])
            if current not in (entry['before'], entry['after']):
                raise ValueError('{} changed after the interrupted mutation; resolve it manually'
                                 .format(entry['path']))
        for entry in entries:
            safe_fs.write_text(root, entry['path'], entry['before'])
        safe_fs.unlink(root, JOURNAL)
    return {'rolled_back': journal['feature_id'], 'attempted_target': journal.get('target')}


def rollback_mutation(root, authorized_by, evidence_ref):
    root_path = Path(root).resolve()
    policy = load_active_policy(root_path)
    if policy is None:
        raise ValueError(UNMANAGED)
    require_human_decision(policy, 'scope', authorized_by, evidence_ref)
    return rollback_incomplete(root_path)
