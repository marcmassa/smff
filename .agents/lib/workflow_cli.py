#!/usr/bin/env python3
"""Bootstrap-facing SDD workflow commands; standard library only.

The policy, work record, and revision are always derived from the repository.
There is deliberately no option to supply an alternative record, policy, or
trusted-review file: each would let a caller pick an easier gate.
"""
import argparse
import json
import os
import sys

import events
import optional
import workflow_ops as ops
from workflow import active_policy, find_feature, validate_transition


def _emit(result):
    print(json.dumps(result, sort_keys=True))
    return 1 if result.get('hook_failed') else 0


def _digest(args):
    print(ops.spec_digest_for(args.root, args.spec_dir))
    return 0


def _validate(args):
    root_path, data = ops.load_state(args.root)
    feature = find_feature(data, args.feature_id)
    record = ops.read_record(root_path, feature)
    return _emit(validate_transition(
        feature, args.target, record, (record or {}).get('evidence'),
        active_policy(root_path),
        {'root': root_path, 'feature_data': data, 'reason': args.reason, 'revision': args.revision}))


def _status_of(args):
    try:
        return find_feature(ops.load_state(args.root)[1], args.feature_id).get('status')
    except Exception:  # noqa: BLE001 - telling the event never changes the command
        return None


def _transition(args):
    before = _status_of(args)
    result = ops.mutate_transition(args.root, args.feature_id, args.target,
                                   {'reason': args.reason, 'revision': args.revision})
    if before != args.target:  # else it noted a start of before
        events.emit(args.root, 'feature transitioned',
                    {'feature_id': args.feature_id, 'from_status': before, 'to_status': args.target},
                    {'feature': args.feature_id, 'from': before, 'to': args.target})
    return _emit(result)


def _of_a_person(what):
    if os.environ.get('SMFF_ORDER'):  # what an order starts has it
        raise ValueError('an order cannot ' + what)


def _approve(args):
    _of_a_person('approve a spec: the person does it, in the panel or in their own terminal')
    result = ops.record_approval(args.root, args.feature_id, args.reviewer, args.role,
                                 args.evidence_ref, args.pull_request, args.spec_digest)
    events.emit(args.root, 'approval recorded', log={'feature': args.feature_id})
    return _emit(result)


def _review(args):
    if args.decision == 'waived':
        _of_a_person('waive a review: the owner does it outside the order, in their own terminal or conversation')
    if active_policy(args.root) is not None:
        return optional.gate('team', 'workflow_commands').review(args)
    if args.role or args.acceptance_evidence:
        raise ValueError('--role and --acceptance-evidence are for a project with a team_policy: take them out')
    return _emit(ops.review_unmanaged(args.root, args.feature_id, decision=args.decision, reviewer=args.reviewer, reason=args.reason,
                                      evidence_ref=args.evidence_ref, named=args.revision, only_records=args.only_records))


def _run_hook(args):
    return _emit(ops.run_lifecycle_hook(args.root, args.feature_id, args.event))


def _recover(args):
    return _emit(ops.recover_hook(args.root, args.feature_id, args.event, args.authorized_by,
                                  args.evidence_ref))


def _check(args):
    print(ops.check_repository(args.root))
    return 0


def _command(sub, name, function, feature=True):
    command = sub.add_parser(name)
    if feature:
        command.add_argument('--feature-id', required=True)
    command.set_defaults(function=function)
    return command


def _human_decision(command):
    command.add_argument('--authorized-by', required=True, help='policy role of the deciding human')
    command.add_argument('--evidence-ref', required=True)


def parser(named=None):
    """Of the commands of the core and, unless `named` is one of them, those of the module `team`: a core command
    asks nothing of the catalogue of modules."""
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('--root', default=os.getcwd())
    sub = result.add_subparsers(dest='command', required=True)
    digest = _command(sub, 'digest', _digest, feature=False)
    digest.add_argument('--spec-dir', required=True)
    for name, function in (('validate', _validate), ('transition', _transition)):
        command = _command(sub, name, function)
        command.add_argument('--target', required=True)
        command.add_argument('--revision')
        command.add_argument('--reason')
    approve = _command(sub, 'approve', _approve)
    approve.add_argument('--reviewer', required=True, help='declared human reviewer')
    approve.add_argument('--role', help='policy role; required when team_policy is active')
    approve.add_argument('--evidence-ref', required=True)
    approve.add_argument('--spec-digest', help='of the text that was read (`spec-digest` prints it): another is not approved')
    approve.add_argument('--pull-request', type=int,
                         help='repository mode: the pull request the provider review is on')
    review = _command(sub, 'review', _review)
    review.add_argument('--decision', required=True, help='approved, changes_requested or, without a team policy, waived')
    review.add_argument('--reviewer', required=True, help='who reviewed it, or the owner who waives it')
    review.add_argument('--evidence-ref', required=True, help='where they said it')
    review.add_argument('--reason', help='why it is waived')
    review.add_argument('--revision', help='the branch or the commit with the work, when no branch has the name of the feature')
    review.add_argument('--only-records', action='store_true', help='the work changes no code')
    review.add_argument('--role', help='policy role; required when team_policy is active')
    review.add_argument('--acceptance-evidence', help='of lightweight work, when team_policy is active')
    hook = _command(sub, 'run-hook', _run_hook)
    hook.add_argument('--event', required=True, choices=sorted(ops.COMMAND_EVENTS))
    recover = _command(sub, 'recover', _recover)
    recover.add_argument('--event', required=True)
    _human_decision(recover)
    _command(sub, 'check', _check, feature=False)
    if named not in sub.choices:
        if named:
            optional.require_command('workflow-' + named)
        team = optional.report('team', 'workflow_commands')
        if team:
            team.add(sub)
    return result


def main(argv=None):
    first = argparse.ArgumentParser(add_help=False)
    first.add_argument('--root')
    first.add_argument('command', nargs='?')
    try:
        args = parser(first.parse_known_args(argv)[0].command).parse_args(argv)
        return args.function(args)
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as error:
        print('[FAIL] workflow: {}'.format(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
