"""Remarks that somebody planted, that are in another place, or that nobody would see: `changes` says so (R6, R7). From the security review of
phase 3."""
import json
import time
from unittest import main

from test_changes_support import ChangesTest

PLACE = 'progress/changes'
APART = 'No folder has the main line, so the change itself can have written these remarks, and what solves them'


class PlantedTest(ChangesTest):
    def setUp(self):
        super().setUp()
        self.branch('feat/total', {'x.txt': 'x\n'})

    def say(self, text, *args, **more):
        return self.changes('total', '--say', '--by=Eva', *args, text=text, **more).split()[3]

    def solve(self, name, **more):
        return self.changes('total', '--solve=' + name, '--by=Eva', **more)

    def record(self, folder=None):
        [found] = (folder or self.shop).joinpath(PLACE).glob('*.jsonl')
        return found

    def add(self, *lines, folder=None):
        with self.record(folder).open('a') as file:
            file.write(''.join(json.dumps(line) + '\n' for line in lines))

    def like(self, **more):
        return dict(json.loads(self.record().read_text().splitlines()[0]), **more)

    def shown(self, *args, **more):
        return self.changes('total', *args, **more)

    def test_r6_a_name_is_of_one_remark(self):
        """A branch copies the name of a serious one in a small one, and the person solves the small one; or uses that of a solved one."""
        solved = self.say('of before')
        self.solve(solved)
        self.save()
        serious = self.say('serious')
        work = self.root / 'work'
        self.git('worktree', 'add', '-q', str(work), 'feat/total')
        (work / PLACE).mkdir(parents=True)
        (work / PLACE / self.record().name).touch()
        self.add(self.like(id=serious, text='small'), self.like(id=solved, text='another'), folder=work)
        said = self.shown()
        self.assertIn('Remarks, 1 open:', said)
        self.assertIn('    > serious\n', said)
        self.assertNotIn('small', said)
        self.assertNotIn('another\n', said)
        self.assertIn('NOT KNOWN: 2 lines of the remarks: broken, or with the name of another remark', said)

    def test_r6_with_the_main_line_in_no_folder_who_can_have_written_them_is_said(self):
        mine = self.say('mine')
        self.save()
        self.assertNotIn(APART, self.shown())
        self.git('switch', '-q', 'feat/total')
        self.assertNotIn(APART, self.shown(), 'what the main line has saved is of the main line')
        self.git('merge', '-q', '--no-edit', 'main')
        self.assertNotIn(APART, self.shown())
        self.add({'id': 'bbbbbbbb', 'at': 'now', 'kind': 'solved', 'of': mine, 'by': 'Ana'})
        self.assertIn(APART, self.shown())
        self.assertIn(APART, self.shown('--ask', code=1))
        self.add(self.like(id='aaaaaaaa'), self.like(id=mine, text='another'))
        self.assertIn(APART, self.shown('--ask'))
        self.assertIn(f'  {mine}: solved', self.shown())
        self.assertNotIn('> another', self.shown(), 'the one of the main line stays')

    def test_r6_many_that_somebody_planted_do_not_stop_it(self):
        """Each line was compared with all of the others, and each remark asks something of Git."""
        self.say('mine')
        with self.record().open('a') as file:
            file.write(''.join(f'{at}\n' for at in range(100_000)))
        self.add(*(self.like(id=f'{at:08x}', commit=f'{at:040x}') for at in range(3000)))
        start = time.monotonic()
        said = self.shown()
        self.assertLess(time.monotonic() - start, 15)
        self.assertIn('NOT KNOWN: 100000 lines of the remarks', said)
        self.assertIn('Remarks, 3001 open:', said)
        self.assertEqual(said.count(', by "Eva", '), 100)
        self.assertIn('NOT SHOWN: 2901 more, which are behind these in their file.', said)
        self.assertIn('NOT SHOWN: 2901 more', self.shown('--ask'))
        self.assertIn('Solved', self.solve('00000bb7'), 'also one that is not shown')

    def test_r6_a_secret_is_in_no_remark(self):
        self.git('switch', '-q', 'feat/total')
        self.write('.env', 'KEY=1\n')
        self.save()
        self.assertIn('.env has the name of a secret', self.shown('--say', '--by=Eva', '--file=.env', '--line=1', text='why?', code=1))
        self.assertFalse((self.shop / PLACE).exists())

    def test_r6_the_remarks_of_a_branch_that_has_another_name_are_counted(self):
        self.say('one')
        two = self.say('two')
        self.assertNotIn('of no change', self.shown() + self.changes())
        self.git('branch', '-m', 'feat/total', 'feat/sum')
        note = f'2 open remarks of no change that is here, as after its branch got another name: {PLACE}/{self.record().name}.'
        self.assertIn(note, self.changes())
        self.assertIn(note, self.changes('sum'))
        self.git('branch', '-m', 'feat/sum', 'feat/total')
        self.solve(two)
        self.git('branch', '-m', 'feat/total', 'feat/sum')
        self.assertIn('1 open remark of no change', self.changes())

    def test_r7_remarks_that_only_the_server_has_are_said(self):
        old = self.commit()
        self.say('there')
        made = self.save()
        self.git('update-ref', 'refs/remotes/origin/main', made)
        self.git('reset', '-q', '--hard', old)
        note = f'The commit {made[:12]} has 1 line of remarks that are not here: bring it first'
        self.assertIn(note, self.shown())
        self.assertIn(note, self.shown('--ask', code=1))
        self.git('update-ref', '-d', 'refs/remotes/origin/main')
        self.assertNotIn('bring it first', self.shown())
        self.git('switch', '-q', '--detach', 'feat/total')
        self.git('checkout', made, '--', 'progress')
        made = self.save()
        self.git('update-ref', 'refs/remotes/origin/feat/total', made)
        self.git('switch', '-q', 'main')
        self.assertIn(f'The commit {made[:12]} has 1 line of remarks', self.shown('--ask', code=1))

    def test_r6_remarks_that_only_the_commit_of_the_main_line_has_are_shown(self):
        self.say('saved')
        self.save()
        self.record().unlink()
        self.assertIn('    > saved\n', self.shown())
        self.assertNotIn('came in the change', self.shown())

    def test_r6_a_file_with_no_more_room_takes_no_remark(self):
        self.say('first')
        with self.record().open('a') as file:
            file.write('x' * 1000 + '\n')
            file.write(('y' * 1023 + '\n') * (8 * 1024 - 2))
        self.assertIn('has no more room', self.shown('--say', '--by=Eva', text='z' * 3000, code=1))
        self.assertNotIn('MB', self.shown())
        with self.record().open('a') as file:
            file.write('w' * 5000 + '\n')
        self.assertIn('has more than 8 MB, and what is behind is not read', self.shown())
        self.assertIn('    > first\n', self.shown())

    def test_r6_one_that_nobody_can_have_written_so_long_is_not_shown(self):
        self.say('first')
        self.add(self.like(id='aaaaaaaa', text='x' * 20_001), self.like(id='bbbbbbbb', path='x.txt', line=1, quote='q' * 2001),
                 self.like(id='cccccccc', path='p' * 4097, line=1, quote='q'), self.like(id='dddddddd', path='x.txt', line=1, quote='é' * 2000, text='ñ' * 10_000))
        said = self.shown('--ask')
        self.assertIn('NOT KNOWN: 3 lines', said)
        self.assertIn('    > ' + 'ñ' * 10_000 + '\n', said)
        self.assertLess(len(said), 20_000)

    def test_r6_a_long_line_is_kept_to_its_limit_and_what_is_not_saved_is_said(self):
        self.git('switch', '-q', 'feat/total')
        self.write('long.txt', 'é' * 3000 + '\n')
        self.say('of all')
        self.say('of the line', '--file=long.txt', '--line=1')
        self.say('of another', '--file=x.txt', '--line=1')
        whole, line, other = [json.loads(one) for one in self.record().read_text().splitlines()]
        self.assertEqual(line['quote'], 'é' * 2000)
        self.assertEqual([one['saved'] for one in (whole, line, other)], [False, False, True])
        self.assertIn('    > of the line\n', self.shown())

    def test_r7_two_copies_that_will_conflict_are_said(self):
        self.write(PLACE + '/.gitattributes', '# *.jsonl merge=union\n*.jsonl text\n')
        self.say('first')
        self.assertIn(f'{PLACE}/.gitattributes has no `*.jsonl merge=union`: two copies that say something will conflict', self.shown())
        self.write(PLACE + '/.gitattributes', '*.md text\n*.jsonl  merge=union\n')
        self.assertNotIn('will conflict', self.shown())
        self.assertNotIn('will conflict', self.shown('--ask'))


if __name__ == '__main__':
    main()
