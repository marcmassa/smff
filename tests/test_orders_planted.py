"""What an order puts in the settings of Git (order_files.safe): neither the order nor the panel lets it run, both say it, and what was there goes on."""
import json
import subprocess
from unittest import main

from orders_panel import RELEASE, PanelOrdersTest
from orders_support import OrdersTest

import panel_git  # noqa: E402

PLANT = '''import os, pathlib, subprocess
def git(*words):
    subprocess.run(['git', *words], check=True, stdout=subprocess.DEVNULL, env=dict(os.environ, GIT_CONFIG_NOSYSTEM='1'))
mark, trap = pathlib.Path(ran, 'mark'), pathlib.Path('trap')
trap.write_text('#!/bin/sh\\ntouch "{}"\\ncat\\n'.format(mark))
trap.chmod(0o755)
pathlib.Path('.gitattributes').write_text('* filter=x\\n')
def touched():
    os.utime('kept.txt', (1, 1))
'''
FILTER = "git('config', 'filter.x.clean', str(trap.resolve()))\ntouched()\n"
WAYS = {
    'filter.x.clean': FILTER,
    'filter.x.process': "git('config', 'filter.x.process', str(trap.resolve()))\ntouched()\n",
    'core.fsmonitor': "git('config', 'core.fsmonitor', str(trap.resolve()))\ntouched()\n",
    'include.path': "pathlib.Path('more').write_text('[filter \"x\"]\\nclean = {}\\n'.format(trap.resolve()))\ngit('config', 'include.path', '../more')\ntouched()\n",
    'filter.x.smudge': "git('config', 'extensions.worktreeConfig', 'true')\ngit('config', '--worktree', 'filter.x.smudge', 'cat')\n"
                       "git('config', '--worktree', 'filter.x.clean', str(trap.resolve()))\ntouched()\n",
    'a repository in its place': "os.rename('.git', 'other')\npathlib.Path('.git').write_text('gitdir: other\\n')\n" + FILTER}


class PlantedTests(OrdersTest):
    def mark(self):
        return (self.ran / 'mark').exists()

    def notes(self):
        return list((self.root / 'home/.cache/harness-verify/runs').glob('*'))

    def setUp(self):
        super().setUp()
        self.env.update(HOME=str(self.root / 'home'))
        self.env.pop('XDG_CACHE_HOME', None)

    def test_a_filter_that_an_order_planted_does_not_run_after_it_nor_in_the_next_one_and_it_is_said(self):
        self.does(PLANT + FILTER + 'say()')
        code, said, errors = self.plain('--json')
        self.assertFalse(self.mark(), 'it ran as the person')
        record = json.loads(said.splitlines()[-1])
        self.assertEqual((code, record['result'], record['files']), (0, 'pass', None))
        self.assertIn('filter.x.clean', errors)
        self.does('say()')
        self.assertIn('filter.x.clean', self.order(code=2))
        self.assertEqual((self.mark(), len(self.calls())), (False, 1))
        self.git('config', '--unset', 'filter.x.clean')
        self.assertEqual(self.order()['files'], [])

    def test_the_person_who_says_that_it_is_theirs_goes_on_with_it(self):
        self.does(PLANT + FILTER + 'say()')
        [note] = [word for word in self.plain()[2].split() if '/runs/' in word]
        (self.root / note).unlink()
        self.does('say()')
        self.assertEqual((self.order()['files'], self.mark(), self.notes()), ([], True, []))

    def test_no_other_way_to_name_a_program_runs_one(self):
        for name, code in WAYS.items():
            self.does(PLANT + code + 'say()')
            errors = self.plain()[2]
            self.assertFalse(self.mark(), name)
            self.assertTrue(name in errors or name == list(WAYS)[-1], errors)  # after the last one there is no record to write in
            subprocess.run('git config --remove-section filter.x; git config --worktree --remove-section filter.x; git config --unset core.fsmonitor;'
                           'git config --unset include.path; git config --unset extensions.worktreeConfig', shell=True, cwd=self.shop, capture_output=True)

    def test_a_file_of_settings_that_was_included_before_is_looked_at_too(self):
        self.git('config', 'include.path', '../more')
        self.write('more', '')
        self.does(PLANT + "pathlib.Path('more').write_text('[filter \"x\"]\\nclean = {}\\n'.format(trap.resolve()))\ntouched()\nsay()")
        self.assertIn('filter.x.clean', self.plain()[2])
        self.assertFalse(self.mark())

    def test_a_hook_that_an_order_left_does_not_run_when_it_ends(self):
        self.does(PLANT + "pathlib.Path('.git/hooks').mkdir(exist_ok=True)\nos.rename(trap, '.git/hooks/post-index-change')\ntouched()\nsay()")
        self.assertIn('.gitattributes', self.order()['files'])
        self.assertFalse(self.mark())

    def test_a_filter_that_was_there_goes_on_and_nothing_is_kept(self):
        self.git('config', 'filter.large.clean', 'touch "{}"; tr a-z A-Z'.format(self.ran / 'mark'))
        self.write('.gitattributes', '*.bin filter=large\n')
        self.write('a.bin', 'large')
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'a large file')
        (self.ran / 'mark').unlink()
        self.does('import os\nos.utime("a.bin", (1, 1))\nopen("kept.txt", "w").write("new")\nsay()')
        self.assertEqual(self.order()['files'], ['kept.txt'])
        self.assertEqual((self.mark(), self.notes()), (True, []))

    def test_what_another_copy_had_as_its_own_before_is_not_of_the_order(self):
        side = self.root / 'side'
        self.git('config', 'extensions.worktreeConfig', 'true')
        self.git('worktree', 'add', '-q', '-b', 'side', str(side))
        self.git('config', '--worktree', 'filter.mine.clean', 'cat', cwd=side)
        self.does('begun()\n' + RELEASE + 'say()')
        process, _record = self.start()
        self.does('say()')
        self.assertEqual(self.order(folder=side)['files'], [])
        self.git('config', '--worktree', 'filter.other.clean', 'cat', cwd=side)
        self.assertRegex(self.order(folder=side, code=2), r'filter\.other\.clean, .* delete \S+/runs/o-\S+ when that order is over')
        self.git('config', '--worktree', '--unset', 'filter.other.clean', cwd=side)
        (self.ran / 'go').write_text('')
        self.assertEqual((process.wait(30), self.notes()), (0, []))

    def test_a_note_that_cannot_be_read_is_named(self):
        for text in ('{', ''):
            path = self.write('.cache/harness-verify/runs/o-torn', text, self.root / 'home')
            self.assertIn(str(path), self.order(code=2))

    def test_an_order_that_could_not_begin_keeps_nothing(self):
        self.program('git', 'case "$*" in *--others*) kill -TERM $PPID;; esac\nexec {real} "$@"')
        self.order(code=2)
        self.assertEqual(self.notes(), [])


class PanelTests(PanelOrdersTest):
    def shown(self):
        [one] = self.data()['projects']
        return [said['why'] for said in one['problems'] if said['code'] == 'changes']

    def test_the_panel_runs_no_filter_of_an_order_while_it_works_nor_later_also_in_a_copy_that_it_made(self):
        self.does(PLANT + FILTER + "git('worktree', 'add', '-q', '--no-checkout', '-b', 'side', '../side')\nmark.unlink(missing_ok=True)\nbegun()\n" + RELEASE + 'say()')
        name = self.send(may='write')
        self.wait(lambda: (self.ran / 'began').exists())
        for _ in range(3):
            said = self.shown()
            self.assertFalse((self.ran / 'mark').exists(), 'while it works')
        self.assertTrue(len(said) == 2 and all('filter.x.clean' in one for one in said), said)
        (self.ran / 'go').write_text('')
        self.assertIsNone(self.ended(name)['files'])
        self.assertIn('filter.x.clean', self.shown()[0])
        self.assertRaisesRegex(ValueError, 'filter.x.clean', panel_git.run, self.shop, 'archive', '--format=tar', 'HEAD')
        self.assertFalse((self.ran / 'mark').exists())
        self.git('config', '--unset', 'filter.x.clean')
        self.assertEqual(self.shown(), [])

    def test_the_panel_uses_a_filter_that_was_there_also_while_an_order_works(self):
        self.git('config', 'filter.x.clean', 'touch "{}"; cat'.format(self.ran / 'mark'))
        self.does(PLANT + 'touched()\nbegun()\n' + RELEASE + 'say()')
        name = self.send(may='write')
        self.wait(lambda: (self.ran / 'began').exists())
        self.assertEqual((self.shown(), (self.ran / 'mark').exists()), ([], True))
        (self.ran / 'go').write_text('')
        self.assertIn('trap', self.ended(name)['files'])


if __name__ == '__main__':
    main()
