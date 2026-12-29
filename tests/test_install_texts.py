"""The page an agent follows to install SMFF (.agents/INSTALL.md), checked against the code: its steps and their order,
the questions for the person, how the answers decide, and that every command, option and message it names exists."""
from pathlib import Path
import posixpath
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
PAGE = '.agents/INSTALL.md'
sys.path.insert(0, str(ROOT / '.agents/lib'))
sys.path.insert(0, str(ROOT / '.agents/adapters/_common'))

import optional  # noqa: E402
from render_adapters import RENDERERS  # noqa: E402

# Whole words in any case and number; "specification" or "roleplay" are other words.
FORBIDDEN = re.compile(r'\b(?:manifest|role|module|hook|adapter|spec|command|framework|smff)(?:e?s)?\b', re.I)
STEP = re.compile(r'^## (\d+)\. (.+)$', re.M)
FENCE = re.compile(r'^```[^\n]*\n(.*?)^```', re.M | re.S)
CALL = re.compile(r'bootstrap\.sh((?:[ \t]+[^\s`#]+)*)')
# What the page says a command prints, and where the code prints it when the words differ.
PRINTED = (
    ('Exported portable template to', None), ('Modules: ', None), ('Kept as it was:', None),
    ('Added to .gitignore:', 'Added to {IGNORE}:'), ('In the way there:', None),
    ('init: ADAPTING', None), ('places to write', 'place{} to write'), ('init: nothing left to write', None),
    ('init: COMPLETE', None), ('check.sh: PASS', None), ('the brief, PROJECT.md, comes first', None),
    ('SMFF has no record of writing', None), ('subagents[] is not empty', None), ('placeholders to replace', None),
    ("needs the module 'fleet'", 'needs the module {!r}'), ('does not exist', None),
    ('destination must not be inside the source repository', None),
    ('CLAUDE.md exists without an `@AGENTS.md` import', None))


def flat(text):
    """Prose as one line: a sentence may wrap anywhere."""
    return ' '.join(text.split())


def read(name):
    path = ROOT / name
    return path.read_text(encoding='utf-8') if path.is_file() else ''


def source():
    """The text of everything that can print what the page quotes."""
    names = sorted((ROOT / '.agents').rglob('*.py')) + sorted((ROOT / '.agents').rglob('*.sh')) + [ROOT / 'check.sh']
    return '\n'.join(path.read_text(encoding='utf-8') for path in names if '__pycache__' not in path.parts)


def steps(text):
    """{number: (title, body)} of each `## <n>. <title>` section."""
    return {int(match.group(1)): (match.group(2), text[match.end():_next_section(text, match.end())])
            for match in STEP.finditer(text)}


def _next_section(text, start):
    after = re.search(r'^## ', text[start:], re.M)
    return start + after.start() if after else len(text)


def section(text, title):
    """The body of the `## ` section whose heading holds `title`."""
    match = re.search(r'^## [^\n]*' + re.escape(title) + r'[^\n]*$', text, re.M)
    return text[match.end():_next_section(text, match.end())] if match else ''


def calls(text):
    """[(command, [options])] of each `bootstrap.sh <command> ...` the text names."""
    found = []
    for match in CALL.finditer(text):
        words = match.group(1).split()
        if words:
            options = [word.split('=')[0] for word in words[1:] if re.fullmatch(r'--[a-z][a-z-]*(=.*)?', word)]
            found.append((words[0], options))
    return found


def known_commands():
    script = read('.agents/bootstrap.sh')
    dispatch = script[script.index('case "${1:-help}" in'):]
    labels = re.findall(r'(?m)^\s{4}([a-z|*-]+|--[a-z|-]+(?:\|[a-z|-]+)*)\)', dispatch)
    return {name for label in labels for name in label.split('|')} | set(RENDERERS)


def documented_options():
    """{command: options} from the usage lines of bootstrap.sh."""
    found = {}
    for line in re.findall(r'(?m)^[ \t]+\./\.agents/bootstrap\.sh\s+(.*)$', read('.agents/lib/help.txt')):
        usage = line.split('#')[0].split()
        if usage:
            found.setdefault(usage[0], set()).update(re.findall(r'--[a-z][a-z-]*', ' '.join(usage[1:])))
    return found


class PageTest(unittest.TestCase):
    def setUp(self):
        self.text = read(PAGE)
        self.assertTrue(self.text, PAGE + ' is missing: it is the page an agent follows to install')
        self.steps = steps(self.text)

    def says(self, text, pattern, why=''):
        """Fail with a short message, not the whole text, when the prose does not match."""
        if not re.search(pattern, flat(text)):
            self.fail('the page does not say {!r} {}'.format(pattern, why))

    def step(self, test):
        """The number of the first step whose title and body pass `test`."""
        for number in sorted(self.steps):
            if test(*self.steps[number]):
                return number
        self.fail('no step does this: ' + test.__doc__)


class StepTests(PageTest):
    def test_r1_the_page_is_core_so_that_init_finds_it_in_every_project_and_is_read_at_once(self):
        self.assertIsNone(optional.owner(PAGE))
        self.assertLessEqual(len(self.text.encode('utf-8')), 17500)

    def test_r1_nobody_goes_on_with_changes_that_are_not_committed(self):
        self.says(self.text, 'changes that are not committed. Ask the person to commit them, or to let you; do not go on with them')

    def test_r1_the_steps_are_numbered_and_each_says_how_to_know_that_it_worked(self):
        self.assertEqual(sorted(self.steps), list(range(1, len(self.steps) + 1)))
        self.assertGreaterEqual(len(self.steps), 10)
        for number, (title, body) in self.steps.items():
            self.assertIn('Done when', body, '{}. {}'.format(number, title))
            talk = re.match(r'(Ask|Show|Wait|Tell)\b', title)
            if not talk:
                self.assertRegex(body, FENCE, '{}. {} has no command to run'.format(number, title))

    def test_r1_the_steps_go_from_the_folder_to_a_complete_installation_in_this_order(self):
        def runs(command):
            def test(_title, body):
                return any(command in block for block in FENCE.findall(body))
            test.__doc__ = 'runs ' + command
            return test

        def titled(word):
            def test(title, _body):
                return word in title.lower()
            test.__doc__ = 'is titled ' + word
            return test

        left, end = self.step(titled('left')), self.step(runs('./check.sh'))
        order = [self.step(runs('status --short')), self.step(titled('ask')), self.step(runs('bootstrap.sh export')),
                 self.step(titled('brief')), self.step(titled('show')), self.step(titled('wait')),
                 self.step(titled('agreement')), self.step(runs('init --apply')), left,
                 self.step(runs('suggest-checks')), end, self.step(titled('tell'))]
        self.assertEqual(order, sorted(set(order)), 'the steps are not in the order of the design')
        self.assertEqual(order[-1], max(self.steps))
        self.assertTrue(runs('init --pending')(*self.steps[left]), 'what is left is listed by init --pending')
        self.assertIn('init --pending', self.steps[end][1])
        self.says(self.steps[end][1], r'init --validate[^.]*COMPLETE', 'where it says not to rely on init --validate')

    def test_r1_every_command_and_option_it_names_exists(self):
        commands, options = known_commands(), documented_options()
        self.assertIn('--version', options['program'])
        named = calls(self.text)
        self.assertTrue({'export', 'init', 'suggest-checks', 'brief'} <= {name for name, _ in named}, named)
        for name, given in named:
            self.assertIn(name, commands, name)
            self.assertLessEqual(set(given), options.get(name, set()), '{} {}'.format(name, given))
        usage = re.search(r'Usage: \./check\.sh (.*)', read('check.sh')).group(1)
        for given in re.findall(r'\./check\.sh((?: --[a-z-]+)*)', self.text):
            self.assertLessEqual(set(given.split()), set(re.findall(r'--[a-z-]+', usage)), given)

    def test_r1_every_cli_the_renderer_knows_is_named_and_no_other(self):
        clis = section(self.text, 'Shape the installation')
        for cli in RENDERERS:
            self.assertIn('`{}`'.format(cli), clis, cli)
        for given in re.findall(r'--clis ([^\s`<]+)', self.text):
            self.assertLessEqual(set(given.split(',')), set(RENDERERS), given)

    def test_r1_what_it_says_a_command_prints_is_what_the_code_prints(self):
        code = source()
        for said, printed in PRINTED:
            self.says(self.text, re.escape(said))
            self.assertTrue((printed or said) in code, 'the code no longer prints ' + (printed or said))

    def test_r1_every_reason_for_a_file_in_the_way_has_what_to_do(self):
        install = read('.agents/adapters/_common/render_install.py')
        record = read('.agents/adapters/_common/render_record.py')
        reasons = []
        for name in ('_refuses_lines', '_in_the_way', '_compare'):
            body = re.search(r'def {}\(.*?(?=\n(?:def |@|class ))'.format(name), install, re.S).group()
            reasons += re.findall(r'(?:return|why =|else|\()\s*f?"((?:a |no |not |another |the same )[^"]*)"', body)
            reasons += re.findall(r'\} \(([a-z][^)]+)\)"', body)
        body = re.search(r'def taken\(.*?(?=\ndef )', record, re.S).group()
        reasons += re.findall(r'f"\{place\} \(([^)]+)\)"', body)
        self.assertGreaterEqual(len(set(reasons)), 10, reasons)
        way = section(self.text, 'Something is in the way')
        for reason in reasons:
            pattern = re.escape(reason).replace(r'\{ours\.name\}', '.+?')
            self.says(way, pattern, 'in "Something is in the way"')

    def test_r1_it_never_tells_to_delete_or_overwrite_a_file_of_the_team(self):
        for block in FENCE.findall(self.text):
            for line in block.splitlines():
                self.assertNotRegex(line, r'(^|\s)(rm|git rm|git clean|git reset|git checkout)\s|--force|\s>\s',
                                    line)
        way = section(self.text, 'Something is in the way')
        self.assertIn('git mv', way)
        self.says(way, r'yes')
        self.says(self.text, r'Never delete or overwrite a file')

    def test_r1_its_links_resolve(self):
        for target in re.findall(r'\]\(([^)\s#]+)', self.text):
            if not re.match('[a-z]+:', target):
                path = posixpath.normpath(posixpath.join(posixpath.dirname(PAGE), target))
                self.assertTrue((ROOT / path).exists(), target)
        headings = {re.sub(r'[^a-z0-9 _-]', '', title.lower()).replace(' ', '-')
                    for title in re.findall(r'(?m)^#+ (.+)$', self.text)}
        for anchor in re.findall(r'\]\(#([^)]+)\)', self.text):
            self.assertIn(anchor, headings)

    def test_r1_the_readme_gives_one_sentence_and_init_sends_the_agent_to_the_page(self):
        said = [line for line in read('README.md').splitlines() if line.startswith('>') and PAGE in line]
        self.assertEqual(len(said), 1, 'one sentence for the person to say')
        self.assertEqual(len(re.findall(r'[.!?](?:\s|"|$)', said[0].replace(PAGE, ''))), 1, said[0])
        self.assertIn(PAGE, read('.agents/commands/init.md'))


class QuestionTests(PageTest):
    def questions(self):
        body = section(self.text, 'Ask about the project')
        blocks = FENCE.findall(body)
        self.assertEqual(len(blocks), 1, 'one block of questions')
        return body, blocks[0]

    def test_r2_one_block_of_at_most_six_questions_without_the_words_of_the_framework(self):
        _body, block = self.questions()
        asked = re.findall(r'(?m)^\d+\. (.+)$', block)
        self.assertTrue(1 <= len(asked) <= 6, asked)
        self.assertEqual(len(asked), len(block.strip().splitlines()), 'only questions in the block')
        self.assertTrue(all('?' in question for question in asked), asked)
        self.assertEqual(FORBIDDEN.findall(block), [])

    def test_r2_they_are_asked_in_the_language_of_the_person_and_i_do_not_know_gets_a_proposal(self):
        body, _block = self.questions()
        self.says(body, r"in (?:the person's|their) (?:own )?language")
        self.says(body, r'"I do not know"[^.]*propose')


class WordTests(unittest.TestCase):
    def test_r2_the_forbidden_words_are_found_in_any_case_and_number(self):
        for word in ('Manifest', 'roles', 'MODULES', 'hook', 'Adapters', 'spec', 'specs', 'commands', 'Frameworks',
                     'SMFF', "smff's"):
            self.assertTrue(FORBIDDEN.search('Which {} do you use?'.format(word)), word)
        for word in ('specification', 'roleplay', 'hooked', 'commander', 'modular'):
            self.assertFalse(FORBIDDEN.search('Which {} do you use?'.format(word)), word)


class AgreementTests(PageTest):
    def test_r4_the_brief_is_shown_whole_then_the_answer_awaited_then_the_agreement_written_before_init(self):
        show = self.step(lambda title, _body: 'show' in title.lower())
        wait = self.step(lambda title, _body: 'wait' in title.lower())
        agree = self.step(lambda title, _body: 'agreement' in title.lower())
        apply = self.step(lambda _title, body: 'init --apply' in ''.join(FENCE.findall(body)))
        self.assertEqual([show, wait, agree], [show, show + 1, show + 2])
        self.assertLess(agree, apply)
        self.says(self.steps[show][1], r'whole')
        self.says(self.steps[wait][1], r'yes')

    def test_r4_the_agreement_line_is_forbidden_before_a_yes(self):
        agree = self.step(lambda title, _body: 'agreement' in title.lower())
        body = self.steps[agree][1]
        self.says(body, r'Never write it before (?:a|the|their) yes')
        self.assertRegex(body, r'^\s*Only (?:now|after)', 'the step starts from the yes')


class ChoiceTests(PageTest):
    def table(self):
        found = section(self.text, 'How the answers decide')
        self.assertTrue(found, 'a section that says how the answers decide')
        return found

    def test_r10_the_answers_decide_every_module_of_the_catalogue(self):
        table = self.table()
        catalogue = set(optional.catalogue())
        for module in catalogue:
            self.assertIn('`{}`'.format(module), table, module)
        for given in re.findall(r'--modules ([^\s`<]+)', self.text):
            self.assertLessEqual(set(given.split(',')), catalogue | {'none'}, given)

    def test_r10_the_answers_decide_the_implementers_and_the_checks(self):
        table = self.table()
        self.assertIn('--implementer', table)
        self.assertIn('suggest-checks', table)
        self.says(table, r'Technologies')

    def test_r10_the_person_hears_each_choice_in_one_plain_sentence(self):
        self.says(self.table(), r'each choice in one plain sentence')
        tell = self.step(lambda title, _body: 'tell' in title.lower())
        self.says(self.steps[tell][1], r'one plain sentence')


class FirstUseTests(unittest.TestCase):
    """What the person types first exists in their CLI."""

    def test_r9_the_first_feature_starts_the_way_each_cli_can(self):
        told = flat(steps(read(PAGE))[12][1])
        self.assertIn('`/harness-spec` in Cursor', told)
        self.assertNotRegex(told, r'`/harness-spec`[^;`]*Codex', 'Codex has no commands of a project')
        self.assertIn('in Codex and Antigravity, that asking "Follow .agents/commands/spec.md" does', told)
        self.assertTrue((ROOT / '.agents/commands/spec.md').is_file())
        self.assertIn('.agents/commands/spec.md', read('.agents/adapters/codex/README.md'))

    def test_r9_no_suggestion_does_not_mean_no_tests(self):
        told = flat(steps(read(PAGE))[10][1])
        self.assertIn('`[]` when it knows none', told)
        self.assertIn('tests that the project already has', told)


if __name__ == '__main__':
    unittest.main()
