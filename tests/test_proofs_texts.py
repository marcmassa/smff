"""What the texts say of the proofs of a feature (docs/workflow-contract.md, "Closing with evidence"): the order of the steps, that each command
and option exists, who can waive a review, and that no text still says that nobody asks for it."""
import argparse
from pathlib import Path
import re
import subprocess
from unittest import TestCase, main

from proofs_support import ROOT, proof_code, workflow_cli
import integrate
import trace
import work_brief

COMMANDS = ROOT / '.agents/commands'
CALL = re.compile(r'bootstrap\.sh (workflow-[a-z-]+|trace|integrate|review-copy|review-brief)([^`\n]*)`')
WAIVE = '--decision waived'


def options(parser, command=None):
    """The options that a command takes, as `--help` says them."""
    if command:
        parser = next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction)).choices[command]
    return {option for action in parser._actions for option in action.option_strings}


def said(module):
    """The options of a file whose parser is inside its main."""
    return set(re.findall(r"add_argument\('(--[a-z-]+)'", Path(module.__file__).read_text(encoding='utf-8')))


def documents():
    """Every text for a person or an agent, but the records and the specs of this repository."""
    names = subprocess.run(['git', '-C', str(ROOT), 'ls-files', '*.md'], stdout=subprocess.PIPE, text=True, check=True).stdout.splitlines()
    return {name: ' '.join((ROOT / name).read_text(encoding='utf-8').split()) for name in names
            if not name.startswith(('progress/', 'specs/', 'examples/', 'docs/pilots/', 'releases/')) and (ROOT / name).is_file()}


class ProofTextTests(TestCase):
    def text(self, name):
        return (COMMANDS / (name + '.md')).read_text(encoding='utf-8')

    def order(self, text, *parts):
        """Each part is in the text, after the one before it."""
        at = 0
        for part in parts:
            found = text.find(part, at)
            self.assertGreaterEqual(found, 0, '{!r} is not there after the part before it'.format(part))
            at = found + len(part)

    def test_r19_done_asks_for_each_proof_in_the_order_that_works(self):
        steps = self.text('done').split('\n## Steps\n')[1].split('\n## ')[0]
        self.order(steps, 'bootstrap.sh trace', 'git diff <main>...<branch>', 'Commit everything', './check.sh --quiet', 'review-copy', 'review-brief',
                   '--decision changes_requested', 'git diff <revision> <branch>', './check.sh --quiet` again', '--decision approved', 'Closure',
                   'Do not delete the branch yet', 'bootstrap.sh integrate <branch>', 'git switch <main>', 'git merge --no-ff <branch>',
                   'only takes pull requests', 'stop here', 'from this same branch', 'git pull --ff-only',
                   'git merge <main>', '--target done', 'commit the records', 'git worktree remove', 'git branch -d')
        for once in ('--decision approved', '--target done', 'git merge --no-ff', 'git branch -d'):
            self.assertEqual(steps.count(once), 1, once)
        self.assertEqual([number for number in re.findall(r'(?m)^(\d+)\. ', steps)], [str(number) for number in range(1, 12)])

    def test_r19_done_says_what_a_merge_left_out_and_that_the_proofs_go_with_the_project(self):
        steps = ' '.join(self.text('done').split())
        self.order(steps, '--decision approved', '`left_out`', 'and record their answer again', '6. Mark each task')
        self.order(steps, '--target done', '9. ', 'git check-ignore progress/proofs/<name>.json', 'must print nothing',
                   'git add -f progress/proofs/<name>.json', 'commit the records')
        self.assertRegex(documents()['docs/workflow-contract.md'], r'\| `workflow-review` prints `left_out` \| [^|]*record again')

    def test_r19_a_push_and_a_waiver_are_of_the_human(self):
        done = ' '.join(self.text('done').split())
        self.assertEqual(done.count(WAIVE), 1)
        self.order(done, 'Guardrails', 'Only the human can waive the review. Do not ask for it', WAIVE, '--reason', 'Never push without the human')
        self.assertIn("with the human's yes, `git push", done)
        for name in ('approve', 'implement', 'status', 'spec', 'fix', 'check', 'init'):
            self.assertNotIn(WAIVE, self.text(name), name)
        for name, text in documents().items():
            for at in (match.start() for match in re.finditer(WAIVE, text)):
                self.assertRegex(text[max(0, at - 260):at], r'[Oo]nly (?:the human|they|the owner)', name)
        self.assertIn('Only the human can waive a review', documents()['AGENTS.md'])

    def test_r19_approve_and_implement_ask_for_the_approval_and_the_noted_start(self):
        self.order(self.text('approve'), 'Confirm the human has explicitly approved', 'workflow-approve', '--target in_progress', '"main_line"',
                   'its start was not noted')
        self.assertNotIn('does **not** refuse', self.text('approve'))
        self.order(self.text('implement'), 'its start was not noted', '.agents/commands/approve.md', 'workflow-validate', 'git switch -c feat/<name>',
                   'git worktree add', 'next-phase', 'hand off to `/done`')
        for name in ('done', 'implement'):  # the steps that they point to
            self.assertIn('steps 3 to 5', ' '.join(self.text(name).split()))
        self.assertRegex(self.text('approve'), r'(?s)\n3\. Confirm the human.*\n4\. Record who approved.*\n5\. Run ')

    def test_r19_each_command_and_option_that_they_name_exists(self):
        parser, seen = workflow_cli.parser(), set()
        taken = {'integrate': said(integrate), 'trace': said(trace), 'review-copy': said(work_brief), 'review-brief': said(work_brief)}
        texts = {**{path.name: path.read_text(encoding='utf-8') for path in COMMANDS.glob('*.md')},
                 'contract': (ROOT / 'docs/workflow-contract.md').read_text(encoding='utf-8')}
        for name, text in texts.items():
            for command, rest in CALL.findall(text):
                known = options(parser, command[len('workflow-'):]) if command.startswith('workflow-') else taken[command]
                self.assertEqual(set(re.findall(r'(?<![\w-])--[a-z][a-z-]*', rest)) - known, set(), (name, command))
                seen.add(command)
        self.assertTrue({'workflow-review', 'workflow-transition', 'workflow-approve', 'integrate', 'trace'} <= seen, seen)
        self.assertTrue({'--revision', '--only-records', '--reason'} <= options(parser, 'review'))

    def test_r19_a_fix_asks_for_no_proof(self):
        text = self.text('fix')
        for word in ('workflow-', 'proofs', '--decision', '`done`', 'waive'):
            self.assertNotIn(word, text)
        self.assertRegex(documents()['AGENTS.md'], r'Without that file, the same by hand: a branch `fix/<item>`, a test that fails, the smallest change, '
                                                   r'`\./check\.sh`, and the merge')

    def test_r19_the_contract_has_every_setting_and_says_what_it_cannot_prevent(self):
        text = (ROOT / 'docs/workflow-contract.md').read_text(encoding='utf-8')
        part = text[text.index('\n## Closing with evidence'):text.index('\n## Starting, blocking')]
        for name in proof_code.GATES + ('main_line',):
            self.assertIn('"{}": '.format(name), part)
        for gate in proof_code.GATES:
            self.assertRegex(part, r'(?m)^\| `{}` \|'.format(gate))
        part = ' '.join(part.split())
        for words in ('git fetch --unshallow', 'git show --remerge-diff <merge>', 'only takes pull requests', '`"required": false`', 'before 2.38',
                      '### What this cannot prevent', 'declared, not authenticated', 'the rule looks at one commit', 'it looks like a fast-forward',
                      'In a clone without the reviewed commit'):
            self.assertIn(words, part)

    def test_r19_no_text_says_that_nobody_asks_for_it(self):
        old = re.compile(r'without a (?:recorded approval|`?team.policy`?)[^.]{0,120}(?:can become|does not (?:demand|check|refuse)|are not enforced)|structural gates only|'
                         r'does \*\*not\*\* refuse|nothing else notices|Agent instructions require spec approval|No approval or review is recorded', re.I)
        self.assertEqual([(name, match.group()) for name, text in documents().items() for match in old.finditer(text)], [])
        self.assertTrue(old.search('A feature without a recorded approval can become `in_progress`'))


if __name__ == '__main__':
    main()
