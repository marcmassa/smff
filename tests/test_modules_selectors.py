"""A check that names a package selector, in a project with the module `pace` and in one without it."""
import json
from unittest import main

from test_modules_missing import PASS, MissingTest, absent

import affected  # noqa: E402
import optional  # noqa: E402
import update_modules  # noqa: E402


class SelectorTests(MissingTest):
    """The packages a change reaches come from `pace`, also for a project without a plan."""

    def refused(self, project, *args):
        """The exit code of a command that runs checks, and all it says."""
        result = self.command(*args, cwd=project, ok=False)
        return result.returncode, result.stdout + result.stderr

    def test_a_check_with_a_selector_is_refused_without_its_module(self):
        self.assertEqual(set(optional.SELECTORS), set(affected.SELECTORS))
        whole, part = self.project('none', ['pace']), self.project('part', [])
        (part / 'docs/check-plan.md').unlink()
        (whole / 'a.rs').write_text('')
        for project, files in ((whole, ()), (part, ('docs/check-plan.md',))):
            for selector, required in zip(optional.SELECTORS, (True, False)):  # also when it would be skipped
                self.manifest(project, quality_checks=[
                    {'id': 'tests', 'command': ['nowhere', selector], 'required': required, 'paths': ['**/*.rs'],
                     'when': ['edit', 'phase', 'delivery']},
                    {'id': 'other', 'command': ['sh', '-c', 'echo seen; exit 1'], 'when': ['edit', 'phase', 'delivery'],
                     'paths': ['**/*.rs', 'x']}])
                said = absent('tests: ' + selector, 'pace', *files)
                for args, code in ((('./check.sh', '--no-color'), 1), (('./check.sh', '--full', '--no-color'), 1),
                                   (('./.agents/bootstrap.sh', 'phase-checks'), 2),
                                   (('./.agents/bootstrap.sh', 'on-edit', '--file', 'a.rs'), 2)):
                    found, text = self.refused(project, *args)
                    self.assertEqual((found, said in text, 'seen' in text), (code, True, True), (args, text))

    def test_a_selector_of_any_stage_fails_check_sh_without_its_module(self):
        project = self.project(without=['pace'])
        for stage in ('edit', 'phase', 'full'):
            self.manifest(project, quality_checks=[{'id': 'tests', 'command': ['true', '{affected:cargo}'], 'when': [stage]}])
            self.assertEqual(self.checked(project), (1, '  [FAIL] modules: ' + absent('tests: {affected:cargo}', 'pace')))
        for checks in ([{'id': 'tests', 'command': ['true', '--workspace'], 'when': ['phase']}], [], None, [1, {'command': 1}]):
            self.manifest(project, quality_checks=checks)
            self.assertEqual(self.checked(project)[1], PASS)

    def test_the_plan_of_an_update_says_which_check_needs_the_module_it_removes(self):
        project = self.project(without=['pace'])
        self.manifest(project, modules=['factory'], quality_checks=[
            {'id': 'tests', 'command': ['true', '{affected:cargo}'], 'when': ['full']}])
        plan = {'actions': [{'action': 'remove', 'path': '.agents/lib/affected.py'}]}
        (goes, note) = update_modules.notes(project, self.release, plan)
        self.assertIn("the module 'pace' leaves", goes)
        self.assertIn("tests: {affected:cargo} is on in .agents/agentic.json and needs the module 'pace'", note)

    def test_what_is_suggested_needs_no_module_that_is_missing(self):
        for without, whole in ((['pace'], 3), ([], 0)):
            project = self.project('whole{}'.format(whole), without)
            (project / 'Cargo.toml').write_text('[workspace]\n')
            commands = [check['command'] for check in json.loads(self.bootstrap(project, 'suggest-checks')[1])]
            self.assertEqual(len(commands), 3)
            self.assertEqual(sum('--workspace' in command for command in commands), whole)
            self.assertEqual(sum(bool(set(command) & set(optional.SELECTORS)) for command in commands), 3 - whole)


if __name__ == '__main__':
    main()
