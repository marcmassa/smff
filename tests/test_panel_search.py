"""Looking for projects inside a folder (.agents/lib/panel_look.py): its limits, what it does not enter, and the copies apart."""
import json
import os
from pathlib import Path
import threading
import time
from types import SimpleNamespace
from unittest import main, mock

from panel_support import picture
from test_panel_look import RECORD, ROLES, LookTest

import panel  # noqa: E402
import panel_list  # noqa: E402
import panel_look  # noqa: E402


class SearchTest(LookTest):
    def picture(self):
        return picture(self.root)

    def search(self, folder=None, **limits):
        """What a search says, the same as whoever reads its lines understands; it changes nothing and adds nothing."""
        lines, before = [], self.picture()
        with mock.patch.dict(panel_look.MOST, limits):
            said = panel_look.search(str(folder or self.root), lines.append)
        self.assertEqual(self.picture(), before)
        self.assertEqual(panel_look.gathered(json.loads(json.dumps(lines))), said)
        self.assertEqual(sorted(said), ['closed', 'copies', 'end', 'found', 'last', 'seen', 'why'])
        self.lines = lines
        return said

    def found(self, *args, **limits):
        return [one['folder'] for one in self.search(*args, **limits)['found']]

    def project_at(self, path, url=None):
        folder = self.root / path
        self.manifest(folder, subagents=ROLES)
        self.write(RECORD, '{}', folder)
        if url:
            self.repository(folder, '[remote "origin"]\n\turl = {}\n'.format(url))
        return str(folder)

    def copies(self, said):
        return {one['folder']: one['of'] for one in said['copies']}


class LimitTests(SearchTest):
    def test_r6_the_projects_under_a_folder_with_what_each_one_is(self):
        said = self.search()
        self.assertEqual([one['folder'] for one in said['found']], [str(self.shop), str(self.project), str(self.api)])
        self.assertEqual([said[name] for name in ('copies', 'closed', 'end', 'why')], [[], [], None, None])
        self.assertEqual(said['found'][0], panel_look.look(str(self.shop)))
        self.assertEqual([one['is'] for one in said['found']], ['project', 'old', 'old'])
        self.assertFalse((self.home / 'settings').exists(), 'none enters the list')
        self.assertEqual(self.found(self.shop), [str(self.shop)])
        self.assertEqual(self.found('~'), [str(self.shop)], 'the home can be searched')

    def test_r2_r6_a_folder_that_cannot_be_searched_says_why(self):
        for text, why in (('', 'empty'), ('/', 'root'), (str(self.root / 'no'), 'gone'), ('code', 'relative')):
            said = panel_look.search(text)
            self.assertEqual((said['why'], said['found'], said['end']), (why, [], None), text)

    def test_r7_each_limit_ends_it_and_is_said_with_what_was_found(self):
        self.assertEqual([(said['end'], len(said['found'])) for said in (self.search(projects=2), self.search(projects=3), self.search(projects=4))],
                         [('projects', 2), (None, 3), (None, 3)])
        whole = self.search()['seen']
        self.assertGreater(whole, 5)
        said = self.search(folders=whole - 1)
        self.assertEqual((said['end'], said['seen'], len(said['found'])), ('folders', whole - 1, 2))
        self.assertIsNone(self.search(folders=whole)['end'])
        self.assertEqual((self.search(seconds=0)['end'], self.search(seconds=0)['found']), ('seconds', []))
        self.assertEqual(panel_look.MOST, {'seconds': 20, 'folders': 100000, 'projects': 100})

    def test_r7_only_worktrees_do_not_count_among_the_projects(self):
        for name in ('a', 'b', 'c'):
            self.project_at('trees/' + name)
            self.write('.git', 'gitdir: {}/.git/worktrees/{}\n'.format(self.project, name), self.root / 'trees' / name)
        self.project_at('trees/d')
        said = self.search(self.root / 'trees', projects=1)
        self.assertEqual((len(said['copies']), len(said['found']), said['end']), (3, 1, None))

    def test_r10_where_it_is_and_what_it_found_are_said_while_it_goes_on(self):
        lines, go = [], threading.Event()
        inner = panel_look._inner
        slow = lambda here: go.wait(20) and inner(here) if here.endswith('/srv') else inner(here)  # noqa: E731
        with mock.patch.object(panel_look, '_inner', slow), mock.patch.object(panel_look, 'BEAT', 0.05):
            work = threading.Thread(target=panel_look.search, args=(str(self.root), lines.append))
            work.start()
            late = time.monotonic() + 10
            while not any(line.get('last') == str(self.root / 'srv') for line in list(lines)) and time.monotonic() < late:
                time.sleep(0.01)
            said = panel_look.gathered(list(lines))
            go.set()
            work.join()
        self.assertEqual((said['last'], said['end'], [one['folder'] for one in said['found']]), (str(self.root / 'srv'), 'silent', [str(self.shop), str(self.project)]))
        self.assertEqual(panel_look.gathered([])['end'], 'silent')
        self.assertIsNone(panel_look.gathered(lines)['end'])


class PlaceTests(SearchTest):
    def test_r8_it_follows_no_link_and_enters_no_hidden_folder_no_packages_and_no_project(self):
        for path in ('home/.hidden/x', 'home/node_modules/x', 'home/venv/x', 'home/target/x', 'home/__pycache__/x', 'home/Library/x', 'home/code/shop/examples/x'):
            self.project_at(path)
        (self.home / 'link').symlink_to(self.api)
        (self.home / 'loop').symlink_to(self.home)
        said = self.search(self.home)
        self.assertEqual(([one['folder'] for one in said['found']], said['closed'], said['seen']), ([str(self.shop)], [], 3))  # with `code`
        self.assertEqual(self.found(self.home / '.hidden'), [str(self.home / '.hidden/x')], 'the one that was asked for can be hidden')
        other = self.project_at('srv/Library/x')
        self.assertIn(other, self.found())

    def test_r8_it_stays_on_the_disk_where_it_began(self):
        inner = panel_look._inner
        away = lambda here: [(name, SimpleNamespace(st_dev=-1) if name == 'srv' else said) for name, said in inner(here)]  # noqa: E731
        with mock.patch.object(panel_look, '_inner', away):
            self.assertEqual(self.found(), [str(self.shop), str(self.project)])

    def test_r9_what_cannot_be_searched_is_named_and_the_rest_goes_on(self):
        for name, mode in (('aa', 0o000), ('ab', 0o300), ('ac', 0o600)):
            (self.root / name).mkdir()
            (self.root / name / 'x').mkdir()
            (self.root / name).chmod(mode)
            self.addCleanup((self.root / name).chmod, 0o700)
        with mock.patch.object(self, 'picture'):  # it cannot look there either
            said = self.search()
        self.assertEqual(said['closed'], [{'folder': str(self.root / name), 'why': 'closed'} for name in ('aa', 'ab', 'ac/x')])
        self.assertEqual(len(said['found']), 3)

    def test_r9_a_name_that_is_not_text_and_a_trap_are_named(self):
        inner = panel_look._inner
        odd = lambda here: inner(here) + [('b\udcff', os.stat(here))] * (here == str(self.root))  # noqa: E731 - this disk refuses such a name
        os.unlink(str(self.api / '.agents/agentic.json'))
        os.mkfifo(str(self.api / '.agents/agentic.json'))
        self.project_at('srv/api/inner')
        with mock.patch.object(panel_look, '_inner', odd), mock.patch.object(self, 'picture'):
            said = self.search()
        self.assertEqual(said['closed'], [{'folder': str(self.root / 'b<U+DCFF>'), 'why': 'text'},
                                          {'folder': str(self.api), 'why': '.agents/agentic.json: it is not a file'}])
        self.assertEqual(len(said['found']), 2)

    def test_r9_the_first_hundred_are_named(self):
        many = [('{:03}\udcff'.format(number), os.stat(str(self.root))) for number in range(150)]
        with mock.patch.object(panel_look, '_inner', lambda here: many):
            self.assertEqual(len(self.search()['closed']), 100)


class CopyTests(SearchTest):
    def test_r11_review_copies_have_an_untrackable_source_and_names_prove_nothing(self):
        import subprocess
        import work_brief
        from quality import project_files

        copy = self.root / 'not-a-special-name'
        other = self.project_at('review-copy-8')
        work_brief.review_copy(self.shop, copy)
        for initialised in (False, True):
            with self.subTest(initialised=initialised):
                if initialised:
                    subprocess.run(['git', 'init', '-q'], cwd=copy, check=True)
                    subprocess.run(['git', 'add', '-A'], cwd=copy, check=True)
                    tracked = subprocess.check_output(['git', 'ls-files'], cwd=copy).decode().splitlines()
                    self.assertEqual(set(tracked), set(project_files(self.shop)))
                found = self.search()
                self.assertEqual(self.copies(found).get(str(copy)), str(self.shop))
                self.assertIn(other, [one['folder'] for one in found['found']])
                self.assertNotIn(str(copy), [one['folder'] for one in found['found']])

    def test_r11_a_mark_counts_only_when_it_names_another_project_that_is_there(self):
        copy = Path(self.project_at('copied'))
        marks = [(str(self.shop), True), (str(copy), False), (str(copy) + '/../copied', False), (str(self.root / 'gone'), False), (str(self.root), False),
                 (os.path.relpath(str(self.shop)), False), ('/a\0b', False), (['/x'], False), (None, False)]
        for source, counts in marks:
            with self.subTest(source=source):
                self.write('.harness/review-copy.json', json.dumps(source), copy)
                said = self.search()
                self.assertEqual(self.copies(said), {str(copy): source} if counts else {})
                self.assertEqual(str(copy) in [one['folder'] for one in said['found']], not counts)
        with mock.patch.object(panel_list, 'is_project', return_value=True) as asked:
            for source in ('/a\0b', '/a\udcff', 'shop'):
                self.assertIsNone(panel_look._marked(str(copy), {}) if self.write('.harness/review-copy.json', json.dumps(source), copy) else 1)
            asked.assert_not_called()
        self.write('.harness/review-copy.json', json.dumps(str(self.shop)), copy)
        panel_list.add([str(copy)])
        self.assertEqual({one['folder']: one['is'] for one in self.search()['found']}[str(copy)], 'listed', 'the person already said that it is a project')

    def test_r11_marks_of_a_disk_that_does_not_answer_hold_no_search(self):
        for name in ('one', 'two', 'three'):
            self.write('.harness/review-copy.json', '"/dead/shop"', Path(self.project_at(name)))
        real, over = panel_list.is_project, threading.Event()
        self.addCleanup(over.set)
        with mock.patch.object(panel_list, 'is_project', lambda folder: over.wait(20) if folder == '/dead/shop' else real(folder)), mock.patch.object(panel_look, 'SECONDS', 1):
            began = time.monotonic()
            said = self.search()
            self.assertLess(time.monotonic() - began, 2.5, 'it is waited for once')
        self.assertEqual((len(said['found']), said['copies']), (6, []))

    def test_r11_a_worktree_and_clones_are_apart_with_the_project_that_they_copy(self):
        self.start()
        self.git('remote', 'add', 'origin', 'https://one:secret@host.example/team/shop.git')
        tree = self.worktree('aa', 'feat/x')
        clone = self.project_at('ab/one', self.project)
        address = self.project_at('ab/two', 'https://host.example/team/shop/')
        again = self.project_at('ab/three', clone + '/.git')
        alone = [self.project_at('ab/four', 'https://host.example/team/other'), self.project_at('ab/five', '/x/gone')]
        self.write('.git/HEAD', 'x', Path(self.project_at('hand')))
        said = self.search()
        # Of those with an address, the first one by its path: both are the same repository, and no one is of the list.
        self.assertEqual(self.copies(said), {str(tree): str(self.project), clone: address, again: address, str(self.project): address})
        self.assertEqual([one['folder'] for one in said['found']], sorted([address, *alone, str(self.root / 'hand'), str(self.shop), str(self.api)]))
        self.assertNotIn('secret', json.dumps([said, self.lines]))
        self.assertNotIn('host.example', json.dumps([said, self.lines]))
        self.assertEqual([sorted(one) for one in said['copies']], [['command', 'folder', 'of', 'shown']] * 4)
        self.assertEqual({one['command'] for one in said['copies']}, {None}, 'each project that they copy can be added')

    def test_r11_the_one_of_the_list_is_the_project_also_from_another_place(self):
        self.repository(self.api, '[remote "origin"]\n\turl = https://host.example/api\n')
        panel_list.add([str(self.api)])
        one, two = self.project_at('ab/one', 'https://host.example/api.git'), self.project_at('ab/two', self.api)
        said = self.search(self.root / 'ab')
        self.assertEqual((said['found'], self.copies(said)), ([], {one: str(self.api), two: str(self.api)}))
        panel_list.add([two])
        said = self.search()
        self.assertEqual(self.copies(said), {one: str(self.api)})
        self.assertEqual([(one['folder'], one['is']) for one in said['found'] if one['is'] == 'listed'], [(two, 'listed'), (str(self.api), 'listed')])

    def test_r11_two_projects_of_one_repository_are_no_copies(self):
        self.repository(self.root / 'mono', '[remote "origin"]\n\turl = https://host.example/mono\n')
        inside = [self.project_at('mono/api'), self.project_at('mono/web')]
        said = self.search(self.root / 'mono')
        self.assertEqual(([one['folder'] for one in said['found']], said['copies']), (inside, []))

    def test_r11_the_project_from_which_others_were_cloned_by_path_is_the_project(self):
        self.repository(self.shop)
        one = self.project_at('ab/one', self.shop)
        two = self.project_at('ab/two', one)
        self.assertEqual(self.copies(self.search()), {one: str(self.shop), two: str(self.shop)})


class CommandTests(SearchTest):
    def said(self, *args, code=0):
        result = self.command('python3', panel.__file__, '--root', self.project, *args, env=dict(os.environ), ok=False, cwd=self.root)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout, result.stderr

    def test_r24_a_terminal_gives_the_same_answer(self):
        clone = self.project_at('ab/one', self.shop)
        (self.root / 'ac').mkdir(0o000)
        self.addCleanup((self.root / 'ac').chmod, 0o700)
        lines = [json.loads(line) for line in self.said('--find', str(self.root), '--json')[0].splitlines()]
        self.assertEqual(panel_look.gathered(lines), panel_look.search(str(self.root)))
        for asked in (str(self.root), '.'):
            out, err = self.said('--find', asked)
            self.assertEqual(out.splitlines(), [str(self.shop), str(self.project), str(self.api)])
            for words in (str(self.root / 'ac'), clone, str(self.shop)):
                self.assertIn(words, err)
        self.assertEqual(json.loads(self.said('--find', '.', '--json')[0])['why'], 'relative')
        self.assertIn('[FAIL] panel: ', self.said('--find', str(self.root / 'no'), code=1)[1])

    def test_r7_a_terminal_says_which_limit_ended_it(self):
        for name, most in panel_look.MOST.items():
            self.assertIn('{} {}'.format(most, name), panel_look.beside(dict(panel_look.gathered([]), end=name))[0])
        self.assertEqual(panel_look.beside(dict(panel_look.gathered([]), end=None)), [])


if __name__ == '__main__':
    main()
