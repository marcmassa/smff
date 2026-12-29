"""What the documents say of the panel (R11, R21; R2, R3 and R14 of FEAT-014): docs/panel.md against the commands and the words of the
page, the module in the overview and in README.md, and its size with the document in it."""
import re
from pathlib import Path
from unittest import TestCase, main, mock

from panel_support import ROOT

import optional  # noqa: E402
import panel  # noqa: E402
import panel_actions  # noqa: E402
import panel_list  # noqa: E402
import panel_look  # noqa: E402
import reports  # noqa: E402

LIMITS = {'panel': 579836, 'measures': 60000}  # bytes of each module: R25 of FEAT-018 and R20 of FEAT-014
NUMBERS = ('none', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven')


def read(name):
    return (ROOT / name).read_text(encoding='utf-8')


PAGE = read('docs/panel.md')
WORDS = {said for folder in ('panel', 'measures', 'orders', 'create') for path in (ROOT / '.agents' / folder).glob('text*.js')
         for said in re.findall(r"(?m)^  '[^']+': \['[^']*', '([^']*)'\],$", path.read_text(encoding='utf-8'))}
NAMES = {name: said.replace('’', "'") for folder in ('panel', 'orders', 'create') for path in (ROOT / '.agents' / folder).glob('text*.js')
         for name, said in re.findall(r"(?m)^  'act\.name\.([\w-]+)': \['[^']*', '([^']*)'\],$", path.read_text(encoding='utf-8'))}  # of each action, on the page


class ModuleTests(TestCase):
    def test_r21_the_module_with_its_document_is_within_its_limit(self):
        self.assertIn('docs/panel.md', optional.catalogue()['panel']['paths'])
        for module, limit in LIMITS.items():
            files = {path for name in optional.catalogue()[module]['paths'] for path in ((ROOT / name).rglob('*') if name.endswith('/') else [ROOT / name])}
            self.assertLess(sum(path.stat().st_size for path in files if path.is_file()), limit, module)
        self.assertLess(len(PAGE.encode('utf-8')), 6000)

    def test_r20_every_file_of_tests_of_the_panel_runs_in_one_suite(self):
        ran = [name for path in (ROOT / 'tests').glob('test_*.sh') for name in re.findall(r'/tests/(test_panel\w*)\.py"', path.read_text(encoding='utf-8'))]
        self.assertEqual(sorted(ran), sorted(path.stem for path in (ROOT / 'tests').glob('test_panel*.py')))

    def test_r21_the_overview_and_the_readme_have_every_module_and_their_number(self):
        names = list(optional.catalogue())
        number = NUMBERS[len(names)]
        overview = read('docs/framework-overview.md').split('\n## Modules\n')[1]
        table = overview.split('| Module |')[1].split('\n\n')[0]
        self.assertEqual(re.findall(r'(?m)^\| `(\w+)` \|', table), names)
        self.assertIn('{} modules add the rest'.format(number.capitalize()), overview)
        self.assertEqual(set(re.findall(r'\ball (\w+)\b', overview)) & set(NUMBERS), {number})
        [said] = re.findall(r'(?s)a core plus (\w+) modules: (.*?)\. The agent', read('README.md'))
        self.assertEqual((said[0], re.findall(r'`(\w+)`', said[1])), (number, names))

    def test_r21_who_reads_the_overview_or_the_readme_finds_the_page(self):
        for name in ('docs/framework-overview.md', 'README.md'):
            self.assertIn('`docs/panel.md`', read(name), name)


class PageTests(TestCase):
    def test_r21_the_page_names_each_view_and_only_words_that_the_panel_shows(self):
        views = re.findall(r"'view\.\w+': \['[^']*', '([^']*)'\]", ''.join(
            read('.agents/' + name) for name in ('panel/text.js', 'panel/text-now.js', 'measures/text-measures.js', 'orders/text-orders.js', 'panel/text-modules.js')))
        table = PAGE.split('| View |')[1].split('\n\n')[0]
        self.assertEqual(re.findall(r'(?m)^\| (\w+) \|', table.split('|---|---|\n')[1]), views)
        self.assertEqual(len(views), 6)
        quoted = re.findall(r'"([A-Z][^"]*)"', PAGE.split('\n## When something is not seen\n')[1])
        self.assertEqual(len(quoted), 2)
        self.assertEqual(set(quoted) - WORDS, set())
        self.assertIn('Reports', WORDS)

    def test_r2_each_action_is_in_the_page_with_its_command(self):
        """By the name of its button. A new action without its row fails, and so does a row that no action has."""
        table = PAGE.split('| On the page |')[1].split('\n\n')[0].split('|---|---|\n')[1]
        rows = {name.split(' (')[0]: command.split() for name, command in re.findall(r'(?m)^\| ([^|]+) \| `([^`]+)` \|$', table)}
        self.assertEqual(len(rows), len(table.splitlines()), 'a row is repeated, or has another form')
        actions = panel_actions.ACTIONS  # those of the module `orders` too: `panel` adds them
        self.assertIn('order', actions)
        self.assertEqual(set(rows), {NAMES.get(name, name) for name in actions})
        for name, action in actions.items():
            words = [word.partition('=')[0] for word in action.command]
            self.assertEqual(rows[NAMES[name]][0], words[0], name)
            self.assertLessEqual(set(rows[NAMES[name]]), set(words), name)
        self.assertEqual(len({' '.join(command) for command in rows.values()}), len(rows), 'two rows have one command')

    def test_r3_r14_the_page_says_what_the_key_does_not_stop_and_what_each_permission_allows(self):
        said = ' '.join(PAGE.replace('**', '').split())
        for words in ('The key does not stop your own programs', 'approve in your name, send an order', 'The name proves nothing',
                      '"Only read": the agent changes nothing', '"Change files": in its folder, and Codex in `/tmp` too', '`docs/orders.md`',
                      "The project's hooks and settings, if loaded, run as you, with your variables, and the agent can change what they run: any command", 'Closing the panel stops its orders',
                      'An answer approves no spec', 'the agent of an order talks to its provider'):
            self.assertIn(words, said)
        self.assertLessEqual({'Only read', 'Change files', 'Changes', 'Mark as answered'}, WORDS)

    def test_r14_r19_r24_the_page_says_how_to_add_and_what_it_trusts_and_what_an_old_project_needs(self):
        [part] = re.findall(r'(?s)\n## Choose the projects\n(.*?)\n## ', PAGE)
        said = ' '.join(part.replace('**', '').split())
        for words in ('To look or search changes nothing', 'To add a project is to trust it: the panel and your orders may then run the programs that it names', 'Git settings and hooks before you confirm',
                      'it deletes nothing, and refuses while an order runs there', 'needs `update-adopt` once before it can be updated'):
            self.assertIn(words, said)
        for name in ('Add projects', 'Take off the list'):
            self.assertIn('"{}"'.format(name), said)
            self.assertIn(name, WORDS)
        for name in ('look', 'find', 'add', 'remove'):
            self.assertIn('panel --{} '.format(name), part)

    def test_r21_every_order_of_the_page_is_one_that_the_commands_take(self):
        orders = re.findall(r'(?m)^\./\.agents/bootstrap\.sh (panel|report)\b *([^#\n]*)', PAGE)
        self.assertEqual(len(orders), 6)
        asked = []
        note = lambda name: lambda *given, **more: asked.append(name) or []  # noqa: E731
        with mock.patch.object(panel_look, 'look', lambda *_: asked.append('--look') or dict.fromkeys(panel_look.FIELDS)), mock.patch.object(panel_list, 'add', note('--add')), mock.patch.object(panel_list, 'remove', note('--remove')), \
                mock.patch.object(panel_look, 'search', lambda *_: asked.append('--find') or panel_look.gathered([])), mock.patch.object(panel, 'serve', note('serve')), \
                mock.patch.object(reports, 'keep', note('report')), mock.patch('builtins.print'):
            for command, rest in orders:
                given = [quoted or word for quoted, word in re.findall(r'"([^"]*)"|(\S+)', rest)]
                self.assertEqual((reports if command == 'report' else panel).main(given), 0, rest)
            self.assertEqual(panel.main(re.findall(r'`(--port \d+)`', PAGE)[0].split()), 0)
        self.assertEqual(asked, ['serve', '--look', '--find', '--add', '--remove', 'report', 'serve'])

    def test_r21_the_numbers_and_places_of_the_page_are_those_of_the_code(self):
        for said in ('port {} is taken'.format(panel.PORT), '{} KB'.format(reports.LIMIT // 1024), 'newest {}'.format(reports.KEEP)):
            self.assertIn(said, ' '.join(PAGE.split()))
        with mock.patch.dict('os.environ', {'XDG_CONFIG_HOME': '', 'HOME': '/home/one'}):
            self.assertIn('`{}`'.format(Path(panel_list.path()).as_posix().replace('/home/one', '~')), PAGE)


if __name__ == '__main__':
    main()
