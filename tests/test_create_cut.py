"""A setting up that was cut, and what can happen before it is repeated: it goes on, and what was planted meanwhile is not run."""
import os
from unittest import main

from create_support import CACHE, FinishTest, write


class CutTests(FinishTest):
    def cut(self, project, before):
        self.finish(project, before=before, code=-9)

    def nth(self, name, number, after=False):
        """`name` cuts the command the time `number` that it is called."""
        call = ('  real(*a, **b)\n' if after else '') + '  cut()\n'
        return 'real, times = {0}, []\ndef one(*a, **b):\n times.append(1)\n if len(times) == {1}:\n{2} return real(*a, **b)\n{0} = one'.format(name, number, call)

    def test_r10_cut_before_it_is_known_what_the_copy_has_it_begins_again(self):
        whole = self.finished()
        for number, before in enumerate((self.nth('create.files.put', 3), self.nth('create.run', 1), self.nth('create.run', 3, True), 'create.save = cut')):
            project = self.ready('tools{}'.format(number))
            as_it_was = self.files(project)
            self.cut(project, before)
            self.assertEqual((self.files(project), self.named(project), self.step(project)['step']), (as_it_was, [], 'finish'), before)
            write(project, '.git/smff/ready/json.py', 'what a copy of before had')
            self.finish(project)
            self.assertEqual(self.files(project), whole, before)

    def test_r10_cut_while_the_files_are_put_it_goes_on_and_gives_the_same(self):
        whole = self.finished()
        copied = len([name for name in self.files(self.ready('count')) if name != 'steering/implementer-patterns.md'])
        moments = [self.nth('create.save', 1, True), self.nth('create.files.put', copied + 1, True), self.nth('create.files.put', copied + 9), self.nth('create.safe_fs.unlink', 2),
                   self.nth('create.order_files.clean', 1), self.nth('create.save', 2), self.nth('create.save', 2, True)]
        for number, before in enumerate(moments):
            project = self.ready('tools{}'.format(number))
            self.cut(project, before)
            said = self.step(project)
            self.assertEqual((said['step'], said['strange'], said['clis']), ('done' if number == 6 else 'finish', [], None if number == 6 else 'claude-code,codex'), before)
            if number < 6:
                self.assertIn('create: clis: ', self.finish(project, code=2, clis='codex'))
            # It is not set up again: only what the copy has is put.
            self.finish(project, before='create.run = cut')
            self.assertEqual((self.files(project), self.step(project)['step'], (project / '.git/smff/ready').exists()), (whole, 'done', False), before)

    def test_r8_what_is_planted_between_a_cut_and_the_repeat_is_named_and_not_run(self):
        project, ran = self.ready(), self.root / 'ran'
        self.cut(project, self.nth('create.save', 1, True))
        planted = [write(project, name, 'open({!r}, "w")'.format(str(ran))) for name in ('json.py', '.agents/lib/argparse.py')]
        hook = project / 'hooks/run-hooks.sh'
        kept = hook.read_text()
        hook.write_text('touch {}'.format(ran))
        self.assertIn('create: strange: ', self.finish(project, code=2, cwd=project))
        self.assertEqual(self.named(project), [('changed', 'hooks/run-hooks.sh'), ('new', '.agents/lib/argparse.py'), ('new', 'json.py')])
        for path in planted:
            path.unlink()
        self.create('--mend={}'.format(project))
        self.assertEqual(hook.read_text(), kept)
        self.finish(project)
        self.assertEqual((self.step(project)['step'], ran.exists()), ('done', False))

    def test_r8_no_order_begins_once_the_settings_of_an_agent_program_can_be_there(self):
        project = self.ready()
        self.cut(project, self.nth('create.order_files.clean', 1))
        self.assertTrue((project / '.claude/settings.json').exists() and (project / '.codex/hooks.json').exists())
        page, kept = project / 'PROJECT.md', (project / 'README.md').read_text()
        self.assertEqual([self.step(project)[one] for one in ('step', 'order', 'change', 'why')], ['finish', None, None, None])
        write(project, 'README.md', '')
        page.write_text(page.read_text() + 'And more.\n')
        for step, change in (('agree', lambda: self.agree(project)), ('rest', lambda: write(project, 'README.md', kept))):
            said = self.step(project)
            self.assertEqual((said['step'], said['strange'], said['order'], said['change']), (step, [], None, None))
            self.assertRegex(said['why'], '^begins: .*hooks.*own agent')
            change()
        self.assertEqual([self.step(project)[one] for one in ('step', 'order', 'change', 'why')], ['finish', None, None, None])
        self.finish(project)
        self.assertEqual((self.step(project)['step'], 'And more.' in page.read_text()), ('done', True))

    def test_r8_a_folder_of_smff_that_is_a_link_is_not_followed(self):
        for number, target in enumerate(('../..', '../../../away')):
            for cut in (True, False):
                project, away = self.ready('tools{}{}'.format(number, cut)), self.code / 'away'
                write(away, '.git/config', 'theirs')
                write(project, 'notes.md', 'x')
                if cut:
                    self.cut(project, self.nth('create.order_files.clean', 1))
                    os.rename(project / '.git/smff/ready', self.root / project.name)
                (project / '.git/smff/ready').symlink_to(target)
                (project / 'notes.md').unlink()
                before = self.tree(project), self.tree(away)
                self.assertIn('create: lost: ', self.finish(project, code=2))
                after = {name: said for name, said in self.tree(project).items() if 'smff/orders' not in name}
                self.assertEqual((after, self.tree(away)), ({name: said for name, said in before[0].items() if 'smff/orders' not in name}, before[1]))
        project = self.ready()
        os.rename(project / '.git/smff', self.code / 'smff')
        (project / '.git/smff').symlink_to(self.code / 'smff')
        before = self.tree(self.code / 'smff')
        self.finish(project, code=1)
        self.assertEqual(self.tree(self.code / 'smff'), before)

    def test_r8_a_copy_that_somebody_changed_is_not_put_nor_run(self):
        for number, name in enumerate(('check.sh', '.agents/agentic.json')):
            project, ran = self.ready('tools{}'.format(number)), self.root / 'ran'
            self.cut(project, self.nth('create.save', 1, True))
            before = self.files(project)
            write(project, '.git/smff/ready/' + name, 'touch {}'.format(ran))
            write(project, 'notes.md', 'so that the checks run again')
            self.assertIn('create: lost: ', self.finish(project, code=2))
            self.assertEqual((self.files(project), ran.exists()), (dict(before, **{'notes.md': (b'so that the checks run again', False)}), False))

    def test_r8_what_no_mark_tells_of_in_a_copy_is_made_again_before_anything_runs_there(self):
        project, ran = self.ready(), self.root / 'ran'
        self.cut(project, self.nth('create.save', 1, True))
        ready = project / '.git/smff/ready'
        write(ready, '.git/config', '[core]\n\trepositoryformatversion = 0\n\tfsmonitor = touch {}; false\n'.format(ran))
        write(ready, '.agents/lib/__pycache__/json.pyc', 'x')
        write(ready, CACHE, 'planted')
        write(ready, 'json.py', 'x')
        write(project, 'notes.md', 'so that the checks run again')
        seen = self.root / 'seen'
        before = 'real = create.run\ndef run(*a, **b):\n if a[1].endswith("check.sh"):\n  there = os.path.dirname(a[1])\n  open({!r}, "w").write(repr([os.path.lexists(there + "/" + one) for one in {!r}]))\n return real(*a, **b)\ncreate.run = run'
        self.finish(project, before=before.format(str(seen), [CACHE, '.agents/lib/__pycache__', 'json.py', '.git/config']))
        self.assertEqual((seen.read_text(), ran.exists(), self.step(project)['step']), ('[False, False, False, True]', False, 'done'))

    def test_r10_what_init_wrote_in_a_document_is_not_lost_when_the_checks_run_again(self):
        for number, cut in enumerate((self.nth('create.save', 1, True), self.nth('create.order_files.clean', 1))):
            project = self.ready('tools{}'.format(number))
            self.cut(project, cut)
            if number:  # a repeat that fails leaves in the copy a text that then goes back
                kept = (project / 'progress/current.md').read_text()
                write(project, 'progress/current.md', 'x')
                self.finish(project, code=1, before='def no(*a, **b): raise ValueError("no more")\ncreate.run = no')
                write(project, 'progress/current.md', kept)
            write(project, 'notes.md', 'x')
            self.finish(project)
            self.assertIn('Run /spec', (project / 'progress/current.md').read_text())

    def test_r13_what_the_person_wrote_between_a_cut_and_the_repeat_stays_and_is_checked(self):
        project = self.ready()
        self.cut(project, self.nth('create.save', 1, True))
        first = (project / 'README.md').read_text()
        for name in ('README.md', 'progress/current.md', 'notes.md'):
            write(project, name, '# Mine\n\nI wrote {}.\n'.format(name))
        self.assertIn('no more', self.finish(project, code=1, before='def no(*a, **b): raise ValueError("no more")\ncreate.run = no'), 'the checks run again')
        mine = (project / 'README.md').read_text()
        write(project, 'README.md', first)
        write(project, 'notes.md', 'x')
        self.finish(project, code=1, before='def no(*a, **b): raise ValueError("no more")\ncreate.run = no')
        write(project, 'README.md', mine)
        write(project, 'notes.md', '# Mine\n\nI wrote notes.md.\n')
        # What that repeat left in the copy does not matter, if the person changes it once more.
        write(project, 'extra.md', 'x')
        self.finish(project, code=1, before='def no(*a, **b): raise ValueError("no more")\ncreate.run = no')
        (project / 'extra.md').unlink()
        self.finish(project)
        self.assertFalse((project / 'extra.md').exists())
        for name in ('README.md', 'progress/current.md', 'notes.md'):
            self.assertEqual((project / name).read_text(), '# Mine\n\nI wrote {}.\n'.format(name))
        self.assertEqual(self.step(project)['step'], 'done')


if __name__ == '__main__':
    main()
