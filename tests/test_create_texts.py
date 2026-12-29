"""What docs/create.md says of the creation of a project, against the commands, the page and the other documents. No real agent program is started."""
import hashlib
import re
import subprocess
import sys
from unittest import main

from create_support import CreateTest, ROOT, write
from orders_support import CLAUDE_HELP, OrdersTest

import create_files  # noqa: E402
import optional  # noqa: E402

PAGE = (ROOT / 'docs/create.md').read_text(encoding='utf-8')
FLAT = ' '.join(PAGE.replace('**', '').split())
WORDS = ''.join(path.read_text(encoding='utf-8') for name in ('create', 'panel') for path in (ROOT / '.agents' / name).glob('text*.js'))


class PageTests(CreateTest):
    def test_r14_the_page_is_of_the_module_and_who_reads_the_others_finds_it(self):
        self.assertIn('docs/create.md', optional.catalogue()['create']['paths'])
        self.assertLessEqual(len(PAGE.encode()), 2500)
        for name in ('README.md', 'docs/framework-map.md', 'docs/framework-overview.md', 'docs/panel.md'):
            self.assertIn('`docs/create.md`', (ROOT / name).read_text(encoding='utf-8'), name)

    def test_r5_r11_r13_it_says_what_is_spent_how_to_undo_it_and_what_is_not_known(self):
        rows = re.findall(r'(?m)^\| ([^|]+) \| [^|]+ \| ([^|]+) \|$', PAGE)[1:]
        self.assertEqual(rows, [('Folder', 'No'), ('Page', 'One order'), ('You agree', 'One order for each change you ask for'), ('The rest', 'One order'), ('Check', 'No')])
        for step, _ in rows:
            self.assertRegex(WORDS, r"'create\.step\.\w+': \['[^']*', '{}'\]".format(step))
        for name in re.findall(r'"([A-Z][^"]*)"', PAGE.split('\n## In a terminal\n')[0]):
            self.assertIn("', '{}']".format(name), WORDS)
        for said in ('spends the quota of your account', 'Nothing is committed', 'take it off the list and delete the folder', 'iCloud', 'network disk', 'others are not known',
                     '`--mend`', 'It cannot be undone', *('`{}`'.format(name) for name in (create_files.PAGE, *create_files.REST[:2]))):
            self.assertIn(said, FLAT)

    def test_r5_r9_the_commands_of_the_page_make_a_project_that_is_ready(self):
        """Those of the page, as they are written, with an invented agent program."""
        first, last = re.findall(r'(?s)```sh\n(.*?)```', PAGE)
        begin, agree = first.split('./.agents/bootstrap.sh create --agree')
        order = begin[begin.index('./.agents/bootstrap.sh create --step="$P" |'):]
        self.bin, self.ran, home = self.root / 'bin', self.root / 'ran', self.root / 'home'
        for folder in (self.bin, self.ran, home):
            folder.mkdir()
        (self.bin / 'python3').symlink_to(sys.executable)
        OrdersTest.cli(self, 'claude', CLAUDE_HELP)
        self.env.update(PATH='{}:/usr/bin:/bin'.format(self.bin), HOME=str(home))
        shop, model = home / 'shop', self.brief(self.project('model'))
        write(self.root / 'first', 'PROJECT.md', (model / 'PROJECT.md').read_text())
        self.agree(model)
        self.rest(model)
        for name in create_files.REST:
            write(self.root / 'second', name, (model / name).read_text())

        def shell(text, code=0):
            done = subprocess.run(['bash', '-c', 'set -eo pipefail\nP="$HOME/shop"\n' + text], cwd=str(ROOT), env=self.env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
            self.assertEqual(done.returncode, code, done.stdout)
            return done.stdout

        def draft(name):
            OrdersTest.does(self, 'import shutil\nshutil.copytree({!r}, os.getcwd(), dirs_exist_ok=True)\nsay()'.format(str(self.root / name)))
        draft('first')
        self.assertIn('"why": null', shell(begin))
        digest = hashlib.sha256((shop / 'PROJECT.md').read_bytes()).hexdigest()
        shell('./.agents/bootstrap.sh create --agree' + agree.replace('<digest>', digest))
        draft('second')
        shell(order)
        self.assertIn('"step": "done"', shell(last))
        said = self.step(shop)
        self.assertEqual((said['step'], said['strange']), ('done', []))
        self.assertIn(' commit ', said['commit'])
        calls = len((self.ran / 'calls').read_text().splitlines())
        self.assertIn('is not empty', shell(order, 2))  # without an order, `print(end=None)` gives an empty line, and not the word None, which would be paid
        self.assertEqual((calls, len((self.ran / 'calls').read_text().splitlines())), (2, 2))


if __name__ == '__main__':
    main()
