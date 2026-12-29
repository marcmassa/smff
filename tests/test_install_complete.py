"""An installation is complete or not: `init --apply` needs a finished brief, and what is left to write is said by
`init --apply`, ./check.sh and `brief` in a new project, and in no other."""
import json
from unittest import main

from install_support import TEXT, add_feature, complete, fill_markers
from test_modules_install import InstallTest

import inventory  # noqa: E402
import pending  # noqa: E402

BOOTSTRAP = './.agents/bootstrap.sh'
APPLY = ('init', '--apply', '--clis', 'claude-code')
AGREEMENT = '## Agreement\n'
SHAPED = 'init --apply: sub-agents: architect-qa, implementer | CLIs: claude-code\n'
COMPLETE = 'init: COMPLETE. Run ./check.sh --quiet, then restart your CLI to load the adapter.\n'
ADAPTING = 'init: ADAPTING, {} to write. ' + BOOTSTRAP + ' init --pending lists them; ./check.sh fails until none is left.\n'
IN_BRIEF = 'init: ADAPTING — left to write: {} (' + BOOTSTRAP + ' init --pending)'
IN_CHECK = '  [FAIL] This project is not complete: something is left to write in it (' + BOOTSTRAP + ' init --pending)'


class CompleteTest(InstallTest):
    def setUp(self):
        super().setUp()
        self.env['PYTHONDONTWRITEBYTECODE'] = '1'  # so that a refusal can be asked to leave no file at all
        self.project = self.copy('project')

    def run_in(self, *args):
        result = self.command(*args, cwd=self.project, ok=False)
        return result.returncode, result.stdout, result.stderr

    def everything(self):
        """{path: (mode, bytes)} of the whole project, folders included, with nothing left out."""
        return {path.relative_to(self.project).as_posix(): (path.stat().st_mode, path.is_file() and path.read_bytes())
                for path in self.project.rglob('*')}

    def places(self):
        return ['{}:{}: {}'.format(*place) for place in pending.pending(self.project)]

    def write_brief(self):
        """Only PROJECT.md is written, as when a person has just said yes to it."""
        path = self.project / 'PROJECT.md'
        lines = path.read_text(encoding='utf-8').split('\n')
        path.write_text('\n'.join(TEXT if pending.MARKER.match(line) else line for line in lines), encoding='utf-8')

    def edit(self, name, old, new):
        path = self.project / name
        text = path.read_text(encoding='utf-8')
        self.assertIn(old, text)
        path.write_text(text.replace(old, new), encoding='utf-8')

    def init_lines(self):
        """The lines of the brief about the installation."""
        code, said, errors = self.run_in(BOOTSTRAP, 'brief')
        self.assertEqual((code, errors), (0, ''))
        return [line for line in said.splitlines() if line.startswith('init:')]

    def checked(self, *options):
        """The exit code of ./check.sh, and the lines after the one that says that something is left to write."""
        code, said, _errors = self.run_in('./check.sh', '--no-color', *options)
        lines = said.splitlines()
        self.assertLessEqual(lines.count(IN_CHECK), 1)
        if IN_CHECK not in lines:
            self.assertNotIn(' to write', said)
            return code, None
        lines = lines[lines.index(IN_CHECK) + 1:]
        return code, [line.strip() for line in lines[:lines.index('')]]


class BriefFirstTests(CompleteTest):
    def refused(self, listed):
        """Each form of `init --apply` lists these places, exits 1 and leaves every file as it was."""
        before = self.everything()
        for options in ((), ('--implementer', 'python=**/*.py', '--add', 'reviewer'), ('--dry-run',), ('--clis', 'nope')):
            code, said, errors = self.run_in(BOOTSTRAP, *APPLY, *options)
            self.assertEqual((code, said), (1, ''), options)
            first, *lines = errors.splitlines()
            self.assertRegex(first, r'^ERROR: .*PROJECT\.md.* nothing was changed')
            self.assertEqual(lines[:-1], listed, options)
            self.assertRegex(lines[-1], r'^init: {} places? to write$'.format(len(listed)))
            self.assertEqual(self.everything(), before, options)

    def test_r3_a_brief_with_a_place_to_write_refuses_init_and_changes_no_file(self):
        listed = [line for line in self.places() if line.startswith('PROJECT.md:')]
        self.assertGreater(len(listed), 5)
        self.refused(listed)

    def test_r3_the_agreement_alone_refuses_init(self):
        marker = [line for line in self.places() if 'agreed' in line]
        self.assertEqual(len(marker), 1)
        text = (self.project / 'PROJECT.md').read_text(encoding='utf-8')
        complete(self.project)
        self.edit('PROJECT.md', AGREEMENT + TEXT, text[text.index(AGREEMENT):].rstrip('\n'))
        self.refused(marker)

    def test_r3_an_empty_section_of_the_brief_refuses_init(self):
        complete(self.project)
        self.edit('PROJECT.md', '## Limits\n' + TEXT, '## Limits\n')
        listed = self.places()
        self.assertEqual((len(listed), '"Limits"' in listed[0]), (1, True))
        self.refused(listed)

    def test_r3_a_brief_that_is_missing_refuses_init(self):
        complete(self.project)
        (self.project / 'PROJECT.md').unlink()
        before = self.everything()
        code, said, errors = self.run_in(BOOTSTRAP, *APPLY)
        self.assertEqual((code, said), (1, ''))
        self.assertRegex(errors, r'(?m)^PROJECT\.md:1: This file is missing.*\.agents/skeletons/')
        self.assertEqual(self.everything(), before)

    def test_r3_an_empty_brief_is_a_missing_one(self):
        complete(self.project)
        (self.project / 'PROJECT.md').write_text('\n \n')
        before = self.everything()
        code, _said, errors = self.run_in(BOOTSTRAP, *APPLY)
        self.assertEqual(code, 1)
        self.assertRegex(errors, r'(?m)^PROJECT\.md:1: This file is missing or empty')
        self.assertEqual(self.everything(), before)

    def test_r3_a_feature_list_nobody_can_read_refuses_init_and_changes_no_file(self):
        self.write_brief()
        (self.project / 'feature_list.json').write_text('{broken')
        before = self.everything()
        code, said, errors = self.run_in(BOOTSTRAP, *APPLY)
        self.assertEqual((code, said), (1, ''))
        self.assertIn('feature_list.json is not a JSON object', errors)
        self.assertEqual(self.everything(), before)


class LeftTests(CompleteTest):
    def test_r7_an_installation_with_something_left_is_not_complete_until_it_is_written(self):
        self.assertEqual(self.init_lines(), ['init: FRESH — run /init before feature work'])
        self.assertEqual(self.checked(), (0, None), 'before init a fresh export passes')
        self.write_brief()
        places = self.places()
        self.assertGreater(len(places), 5)
        said = '{} places'.format(len(places))
        self.assertEqual(self.run_in(BOOTSTRAP, *APPLY), (0, SHAPED + ADAPTING.format(said), ''))
        self.assertEqual(self.places(), places, 'init writes none of them')
        self.assertEqual(self.run_in(BOOTSTRAP, 'init', '--validate')[0], 0, 'the manifest has its roles')
        self.assertEqual(self.init_lines(), [IN_BRIEF.format(len(places))])
        for options in ((), ('--quiet',)):
            self.assertEqual(self.checked(*options), (1, places + ['init: {} to write'.format(said)]), options)

        fill_markers(self.project)
        places = self.places()
        self.assertEqual([place.split(':')[0] for place in places], ['feature_list.json'])
        self.assertEqual(self.init_lines(), [IN_BRIEF.format(1)])
        self.assertEqual(self.checked(), (1, places + ['init: 1 place to write']))
        add_feature(self.project)
        self.assertEqual((self.init_lines(), self.checked()), ([], (0, None)))

    def test_r7_complete_is_said_when_nothing_is_left(self):
        complete(self.project)
        self.assertEqual(self.run_in(BOOTSTRAP, *APPLY), (0, SHAPED + COMPLETE, ''))
        self.assertEqual(self.init_lines(), [])

    def test_r7_a_place_that_comes_back_or_a_broken_role_does_not_hide_the_places(self):
        complete(self.project)
        self.run_in(BOOTSTRAP, *APPLY)
        (self.project / 'PROJECT.md').unlink()  # the inventory says that the project is new
        self.edit('DESIGN.md', TEXT, '<!-- smff:write Again -->')
        places = self.places()
        self.assertEqual({place.split(': ')[1] for place in places}, {'Again'})
        (self.project / '.agents/subagents/implementer/SUBAGENT.md').unlink()
        code, listed = self.checked()
        self.assertEqual((code, listed[:-1]), (1, places))
        self.assertEqual(self.init_lines(), [IN_BRIEF.format(len(places))])


class PresentProjectTests(CompleteTest):
    """A project from before the briefs: its documents may hold anything, markers included."""

    def setUp(self):
        super().setUp()
        (self.project / 'PROJECT.md').unlink()
        path = self.project / inventory.INVENTORY
        document = json.loads(path.read_text(encoding='utf-8'))
        del document['files']['PROJECT.md']
        path.write_text(json.dumps(document), encoding='utf-8')
        self.assertGreater(len(self.places()), 5)

    def test_r11_init_the_brief_and_the_check_give_their_present_results(self):
        self.assertEqual(self.init_lines(), ['init: FRESH — run /init before feature work'])
        self.assertEqual(self.checked(), (0, None))
        dry = 'init --apply (dry run, nothing written)' + SHAPED[len('init --apply'):]
        self.assertEqual(self.run_in(BOOTSTRAP, *APPLY, '--dry-run'), (0, dry, ''))
        self.assertEqual(self.run_in(BOOTSTRAP, *APPLY), (0, SHAPED + COMPLETE, ''))
        self.assertEqual((self.init_lines(), self.checked()), ([], (0, None)))
        self.assertFalse((self.project / 'PROJECT.md').exists())

    def test_r11_a_file_nobody_can_read_says_no_more_than_before(self):
        listed, installed = self.project / 'feature_list.json', self.project / inventory.INVENTORY
        text = listed.read_text(encoding='utf-8')
        listed.write_text('{broken')
        self.assertEqual(self.run_in(BOOTSTRAP, *APPLY), (0, SHAPED + COMPLETE, ''))
        self.assertEqual(self.checked(), (1, None))
        listed.write_text(text)
        installed.write_text('{broken')
        self.assertEqual((self.init_lines(), self.checked()), ([], (1, None)))
        installed.unlink()
        self.assertEqual((self.init_lines(), self.checked()), ([], (0, None)))


if __name__ == '__main__':
    main()
