"""The commands of `workflow_cli.py` that only a project with a team policy has: those on a work record."""
import handoffs
from workflow_cli import _command, _emit, _human_decision
import workflow_updates


def _init(args):
    lightweight = None
    if (args.scope or args.risk_rationale or args.author_role or args.no_high_risk
            or args.classified_by or args.classification_ref):
        if not args.no_high_risk:
            raise ValueError('lightweight work must state --no-high-risk explicitly')
        lightweight = {'scope': args.scope, 'risk_rationale': args.risk_rationale,
                       'author_role': args.author_role, 'classified_by': args.classified_by,
                       'classification_ref': args.classification_ref}
    return _emit(workflow_updates.create_record(args.root, args.feature_id, args.owner, args.branch,
                                                args.worktree, args.dependency, lightweight))


def _scope_change(args):
    return _emit(workflow_updates.record_scope_change(args.root, args.feature_id, args.reason,
                                                      args.authorized_by, args.affected_control,
                                                      args.reapproval))


def _evidence(args):
    item = {'requirement_id': args.requirement, 'kind': args.kind, 'source': args.source,
            'result': args.result, 'check_command': args.check_command,
            'reviewer': args.reviewer, 'reviewer_role': args.reviewer_role}
    return _emit(workflow_updates.add_evidence(args.root, args.feature_id, {
        key: value for key, value in item.items() if value is not None}))


def _evidence_remove(args):
    return _emit(workflow_updates.remove_evidence(args.root, args.feature_id, args.requirement, args.source,
                                                  args.reason))


def _run_checks(args):
    result = workflow_updates.run_checks(args.root, args.feature_id)
    _emit(result)
    return 0 if result['check'] == 'passed' else 1


def review(args):
    """`workflow-review`, a command of the core, under a team policy."""
    if args.reason or args.revision or args.only_records:
        raise ValueError('--reason, --revision and --only-records are for a project without a team_policy: take them out')
    if not args.role:
        raise ValueError('under a team_policy workflow-review needs --role, the policy role of the reviewer')
    return _emit(workflow_updates.record_review(args.root, args.feature_id, args.reviewer, args.role,
                                                args.decision, args.evidence_ref, args.acceptance_evidence))


def _rollback(args):
    return _emit(workflow_updates.rollback_mutation(args.root, args.authorized_by, args.evidence_ref))


def _claim(args):
    return _emit(handoffs.claim(args.root, args.feature_id, args.owner))


def _reassign(args):
    return _emit(handoffs.reassign(args.root, args.feature_id, args.new_owner, args.authorized_by,
                                   args.evidence_ref, args.reason, args.branch, args.worktree))


def _handoff(args):
    fields = {'objective': args.objective, 'changes': args.changes, 'checks': args.checks,
              'pending': args.pending, 'next_action': args.next_action}
    return _emit(handoffs.record_handoff(args.root, args.feature_id, fields))


def _resume(args):
    return _emit(handoffs.resume(args.root, args.feature_id, args.owner, args.branch, args.worktree))


def _migrate_session(args):
    return _emit(handoffs.migrate_session(args.root, args.feature_id))


def add(sub):
    """Give them to the parser of the core."""
    init = _command(sub, 'init', _init)
    init.add_argument('--owner', required=True)
    init.add_argument('--branch')
    init.add_argument('--worktree')
    init.add_argument('--dependency', action='append', default=[])
    init.add_argument('--scope')
    init.add_argument('--risk-rationale')
    init.add_argument('--author-role')
    init.add_argument('--no-high-risk', action='store_true',
                      help='the classifying human states that no high-risk flag applies')
    init.add_argument('--classified-by', help='policy scope role of the classifying human')
    init.add_argument('--classification-ref', help='reference to the classification decision')
    scope = _command(sub, 'scope-change', _scope_change)
    scope.add_argument('--reason', required=True)
    scope.add_argument('--authorized-by', required=True)
    scope.add_argument('--affected-control', action='append', required=True)
    scope.add_argument('--reapproval', required=True, choices=('required', 'not-required'))
    evidence = _command(sub, 'evidence', _evidence)
    evidence.add_argument('--requirement', required=True)
    evidence.add_argument('--kind', required=True, choices=('automated', 'manual'))
    evidence.add_argument('--source', required=True)
    evidence.add_argument('--result', required=True, choices=('passed', 'failed', 'reviewed'))
    evidence.add_argument('--check-command')
    evidence.add_argument('--reviewer')
    evidence.add_argument('--reviewer-role')
    remove = _command(sub, 'evidence-remove', _evidence_remove)
    remove.add_argument('--requirement', required=True)
    remove.add_argument('--source', required=True)
    remove.add_argument('--reason', required=True)
    _command(sub, 'run-checks', _run_checks)
    _human_decision(_command(sub, 'rollback', _rollback, feature=False))
    _command(sub, 'claim', _claim).add_argument('--owner', required=True)
    reassign = _command(sub, 'reassign', _reassign)
    reassign.add_argument('--new-owner', required=True)
    reassign.add_argument('--reason', required=True)
    _human_decision(reassign)
    handoff = _command(sub, 'handoff', _handoff)
    for name in ('objective', 'changes', 'checks', 'pending', 'next-action'):
        handoff.add_argument('--' + name, required=True)
    resume = _command(sub, 'resume', _resume)
    resume.add_argument('--owner', required=True)
    for command in (reassign, resume):
        command.add_argument('--branch')
        command.add_argument('--worktree')
    _command(sub, 'migrate-session', _migrate_session)
