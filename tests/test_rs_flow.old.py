"""R2. Run today's assertions, changing only the entry point and supplying a test installation."""
import json
from pathlib import Path
import subprocess as sp
import sys
import unittest
from unittest.mock import Mock, patch

import test_rs_flow as p
from test_rs_proofs_places import start
from twins.seed import document
import workflow_support
import test_proofs_start
import test_proofs_review
import test_proofs_shown
import test_orders_new

# The old fixtures predate the Judge. Give them a test program without
# overwriting their own Git exclusions or changing any tracked file.
def install(root):
    root = Path(root)
    if not (root / '.agents/program/source').exists():
        start(root)
        catalogue = root / '.agents/schemas/modules.json'
        if not catalogue.exists():
            document(catalogue, dict(format_version=1, modules=dict(
                factory=dict(purpose='merge', settings=[], commands=[], paths=['.agents/factory']))))
        top = next((d for d in [root, *root.parents] if (d / '.git').is_dir()), None)
        if top:
            with (top / '.git/info/exclude').open('a') as f:
                for path in ['rs/smff/Cargo.toml', '.agents/program/source', '.agents/schemas/modules.json', '.agents/factory']:
                    f.write('/' + (root / path).relative_to(top).as_posix() + '\n')
    return root


def bootstrap(test, name, *args, root=None):
    if name == 'spec-digest':
        args = ('--spec-dir', *args)
    return sp.run([p.PROGRAM, name, '--root', install(root or test.root), *args], env=workflow_support.clean_env(),
                  text=True, capture_output=True, timeout=15)


def entry(argv):
    flag, root, name, *args = argv
    assert flag == '--root'
    root = install(root)
    # EndTest mocks the module selection in Python. Mirror that selection
    # in the private catalogue when a full verification is required.
    if isinstance(p.optional.installed, Mock) and p.optional.installed('factory'):
        (root / '.agents/factory').touch()
    code, out, err = p.rust(root, name, *args)
    sys.stdout.write(out.decode())
    sys.stderr.write(err.decode())
    return code


def operation(root, name, *args):
    code, out, err = p.rust(install(root), name, *args)
    if code == 1 and not out:
        raise ValueError(err.decode())
    if code:
        raise AssertionError((code, out, err))
    return out.decode() if name == 'check' else json.loads(out)


def check(root):
    return operation(root, 'check')


def approve(root, feature, reviewer, role, evidence):
    assert role is None
    return operation(root, 'approve', '--feature-id', feature, '--reviewer', reviewer, '--evidence-ref', evidence)


def transition(root, feature, target, options=None):
    args = ['--' + key + '=' + value for key, value in (options or {}).items()]
    return operation(root, 'transition', '--feature-id', feature, '--target', target, *args)


class Ordered:
    # test_orders_new.ApprovingTests calls subprocess directly.
    @staticmethod
    def run(argv, **kwargs):
        assert argv[1].endswith('/workflow_cli.py')
        return sp.run([p.PROGRAM, p.command(argv[2]), '--root', install(kwargs['cwd']), *argv[3:]], **kwargs)


GROUPS = {
    'commands': ['test_workflow_characterization.WithoutPolicyTests',
                 'test_workflow_commands.BootstrapDispatchTests.test_spec_digest_matches_library',
                 'test_workflow_commands.UnmanagedProjectTests',
                 'test_orders_new.ApprovingTests']
                + ['test_spec_dir_gates.' + form + 'UnmanagedTests.test_the_structural_gates_read_the_resolved_spec'
                   for form in ('NewForm', 'LegacyForm', 'BothForms')],
    'start': ['test_proofs_start.' + name + 'Tests' for name in ('Approval', 'Note', 'Later', 'Setting', 'Place')],
    'review': ['test_proofs_review.ReviewTests'],
    'end': ['test_proofs_end.' + name + 'Tests' for name in ('Missing', 'Checks', 'Seen')],
    'gates': ['test_proofs_gates.' + name + 'Tests' for name in ('Gate', 'Clone', 'WithoutGit', 'Inside')]
             + ['test_proofs_shown.CheckedTests'],
    'advice': ['test_proofs_end.AdviceTests'],
    'large': ['test_proofs_gates.LargeTests'],
}

# Do not credit Python-only calls or replace assertions with weaker ones.
EXCEPTIONS = {
    'test_record_operations_refused_without_policy': 'only calls team create_record',
    'test_r8_a_review_waits_for_another_command': 'patches Python proofs.review',
    'test_r14_a_team_policy_has_its_own_rules': 'patches Python team policy',
    'test_r9_a_git_without_merge_tree_is_said_with_its_way_out': 'patches Python Git calls',
    'test_r9_a_git_that_is_older_still_says_the_same': 'patches Python Git calls',
    'test_r9_not_when_the_branch_changed_it_after_that_merge_or_nobody_asks': 'phase 16 still reports partial omissions',
}
for name in ('r7_a_merge_that_left_the_work_out_is_not_the_work', 'r7_after_the_way_out_the_work_can_change',
             'r7_nor_when_the_branch_is_gone', 'r7_the_way_out_ends_also_when_the_main_line_had_the_work',
             'r7_what_the_owner_can_decide_is_said', 'r9_a_first_part_that_a_merge_left_out_is_put_back'):
    EXCEPTIONS['test_'+name] = 'owner allows review of main with explicit left_out instead of mandatory rebase'


def cases(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from cases(test)
        elif test.id() == 'test_proofs_start.NoteTests.test_r2_stopped_between_the_file_and_the_status_it_can_be_repeated':
            print(test.id(), 'phase 16 preserves damaged proofs', file=sys.stderr)
        elif test._testMethodName in EXCEPTIONS:
            print(test.id(), EXCEPTIONS[test._testMethodName], file=sys.stderr)
        else:
            yield test


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in GROUPS:
        sys.exit('Choose one suite with --old ' + '|'.join(GROUPS))
    p.build()
    names = GROUPS[sys.argv[1]]
    suite = unittest.TestSuite(cases(unittest.defaultTestLoader.loadTestsFromNames(names)))
    with (patch.object(workflow_support.WorkflowTest, 'bootstrap', bootstrap),
          patch.multiple(workflow_support.ops, record_approval=approve, mutate_transition=transition, check_repository=check),
          patch.object(p.workflow_cli, 'main', entry),
          patch.object(test_orders_new, 'subprocess', Ordered),
          patch.object(test_proofs_start.PlaceTests, 'checked', lambda test: p.rust(test.shop, 'check')[0]),
          patch.object(test_proofs_shown, 'check_repository', check)):
        result = unittest.TextTestRunner().run(suite)
    sys.exit(not result.wasSuccessful())


if __name__ == '__main__':
    main()
