"""A change of modules in a real project, with the agent CLIs that it has rendered and without them (`--modules`, `--render`)."""
import json
import subprocess
from unittest import main

import real_program
from test_modules import NAMES
from test_update_render import MINE, NEW, RenderTest, ROOT

import inventory  # noqa: E402
import optional  # noqa: E402
import render  # noqa: E402
import update  # noqa: E402
import update_render  # noqa: E402

FIX, HOOKS = '.claude/commands/fix.md', '.codex/hooks.json'
REST = [name for name in NAMES if name != 'factory']


class ModulesRenderTests(RenderTest):
    def setUp(self):
        super().setUp()
        real_program.stand_in(real_program.home_store(), real_program.asked(self.release))  # or each plan with `insight` says that it is not here

    def run_it(self, *args, code=0):
        """The command as a person writes it."""
        result = subprocess.run([str(ROOT / '.agents/bootstrap.sh'), *map(str, args)], text=True, capture_output=True, env=self.env)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout if not code else result.stderr

    def change_to(self, names, *options):
        given = ['--release', self.next, '--modules', ','.join(names), *options]
        plan = json.loads(self.run_it('update-plan', self.project, '--json', *given))
        return plan, json.loads(self.run_it('update-apply', self.project, '--plan', plan['plan_digest'], *given))

    def of_factory(self):
        return {path for path in inventory.payload(self.release) if optional.owner(path) == 'factory'}

    def test_r9_taking_returning_and_taking_again_with_the_generated_files(self):
        self.apply()  # up to date: from here only the modules change
        text = (self.project / FIX).read_text(encoding='utf-8')
        self.write(FIX, text + MINE)
        seen, gone = [self.everything()], self.of_factory() | {FIX}
        for turn, names in enumerate((REST, NAMES, REST)):
            plan, done = self.change_to(names, '--render')
            self.assertEqual(plan['render'], {'clis': ['claude-code', 'codex'], 'edited': plan['render']['edited']})
            self.assertEqual(list(plan['render']['edited']), [] if turn else [FIX], 'what somebody wrote there is named')
            self.assertEqual((done['rendered']['changed'], done['rendered']['replaced'], done['conflicts']), ([FIX], [] if turn else [FIX], []))
            self.assertTrue(done['version']['accepted'], done['version'])
            seen.append(self.everything())
            there = {path for path in gone if path in seen[-1]}
            self.assertEqual(there, gone if names == NAMES else set())
            self.assertEqual(self.differ(seen[-2], seen[-1]), gone | {optional.MANIFEST, inventory.INVENTORY, '.harness/generated.json'})
            self.say('claude-code', '--check')
        self.assertEqual((self.differ(seen[1], seen[3]), seen[2][FIX][1].decode('utf-8')), (set(), text))
        checked = self.command('./check.sh', '--spec-only', '--no-color', cwd=self.project)
        self.assertIn('[PASS] Every setting that needs a module has it installed', checked.stdout)
        for before in seen[-2::-1]:
            self.run_it('update-restore', self.project)
            self.assertEqual(self.differ(before, self.everything()) - {'.harness/activity.jsonl'}, set())  # check.sh wrote in the log

    def test_r9_without_the_render_the_generated_files_are_not_touched(self):
        self.write('.agents/commands/fix.md')
        before = self.everything()
        _plan, done = self.change_to(REST)
        after = self.everything()
        self.assertEqual((after[FIX], done['conflicts']), (before[FIX], ['.agents/commands/fix.md']))
        self.assertEqual(self.commands().count('fix'), 0)
        update.restore_update(self.project)
        self.assertEqual(self.differ(before, self.everything()), set())
        self.manifest(context_digest={})
        said = self.run_it('update-plan', self.project, '--release', self.next, '--modules', 'factory', code=1)
        self.assertIn("context_digest.enabled in .agents/agentic.json needs the module 'insight', which would leave: nothing was changed", said)

    def test_r5_codex_leaves_with_its_module_and_returns_with_it(self):
        self.next, seen = self.release, [self.everything()]  # it has this release already
        both, quiet = ['claude-code', 'codex'], [name for name in NAMES if name != 'insight']
        for names in (quiet, REST[:2], NAMES):
            plan, done = self.change_to(names, '--render')
            self.assertEqual((plan['render'], done['rendered']['clis'], done.get('notes')), ({'clis': both, 'edited': {}}, both, None), names)
            seen.append(self.everything())
            self.assertEqual(HOOKS in seen[-1], names == NAMES)
        self.assertEqual(self.differ(seen[0], seen[-1]), {optional.MANIFEST})  # its list
        self.change_to(quiet, '--render')
        self.manifest(target_clis=both[:1])
        self.say('clean')
        self.assertEqual(self.change_to(NAMES, '--render')[0]['render']['clis'], both[:1], 'the person took it out')
        self.manifest(target_clis=both)
        self.change_to(quiet, '--render')
        self.say('codex')
        self.say('clean', '--all')
        plan, _done = self.change_to(NAMES, '--render')
        self.assertEqual((plan['render']['clis'], len(plan['notes'])), ([], 2), 'nor what `clean --all` deleted')
        self.assertFalse((self.project / HOOKS).exists())

    def test_r5_without_the_render_the_command_that_it_says_leaves_no_drift(self):
        self.next = self.release
        for names, stale in ((['team', 'factory', 'insight'], False), (['factory', 'insight'], False), (['insight'], True), (['factory'], True),
                             (NAMES, True)):
            plan, done = self.change_to(names)
            self.assertEqual((plan.get('notes'), len(plan.get('notes', []))), (done.get('notes'), int(stale)), names)
            self.say('--check', code=int(stale))
            if stale:
                self.command('bash', '-c', plan['notes'][0].split('run after this: ')[1])
                self.say('--check')
        self.assertTrue((self.project / HOOKS).exists())

    def test_r5_the_clis_whose_files_are_all_of_a_module_are_known(self):
        self.next = self.release
        self.change_to(['none'])
        empty, silent = {}, {}
        for cli in render.RENDERERS:
            self.say(cli)
            empty[cli] = not self.record()[cli]
            silent[cli] = not any('on-agent' in (self.project / path).read_text(encoding='utf-8') for path in self.record()[cli])
        self.change_to(['insight'])
        for cli in render.RENDERERS:
            self.say(cli)
            silent[cli] &= any('on-agent' in (self.project / path).read_text(encoding='utf-8') for path in self.record()[cli])
        self.assertEqual({cli for cli in empty if empty[cli]}, set(update_render.ONLY))
        self.assertEqual({cli for cli in silent if silent[cli]}, set(update_render.HOOKS))
        self.assertEqual({cli: list(self.record()[cli]) for cli in update_render.ONLY}, {cli: [path] for cli, path in update_render.ONLY.items()})

    def commands(self):
        return [entry['name'] for entry in json.loads((self.project / optional.MANIFEST).read_text(encoding='utf-8'))['commands']]


class UndoneTests(RenderTest):
    """What undoing leaves in the generated files when a render ran after the update, as its notes ask."""
    COMMAND = '.agents/commands/implement.md'

    def undo(self, **given):
        """What `update-restore` says of it, and what `check.sh` would."""
        done = update.restore_update(self.project, **given)
        stale = subprocess.run(['bash', str(self.project / '.agents/bootstrap.sh'), '--check'], capture_output=True, env=self.env).returncode
        return done.get('notes', []), stale

    def test_r6_undoing_after_rendering_by_hand_says_so_with_the_command_that_ends_it(self):
        self.write(self.COMMAND)
        self.say('claude-code')
        before = self.everything()
        for render in (True, False):
            name = self.apply(render)['id']
            update.accept(self.project, self.next, [self.COMMAND])
            self.say('claude-code')
            self.say('codex')
            [note], stale = self.undo(identifier=name)
            self.assertEqual(stale, 1, 'it is so')
            self.command('bash', '-c', note.split('Run after this: ')[1])
            self.say('--check')
            # One that the older version does not know is left by its render, and its check says nothing of it.
            self.assertEqual(self.differ(before, self.everything()), set() if render else {NEW, '.harness/generated.json'})

    def test_r6_undoing_what_nobody_rendered_by_hand_says_nothing_and_leaves_nothing(self):
        self.write(self.COMMAND)
        self.say('claude-code')
        for render in (True, False):
            name = self.apply(render)['id']
            self.assertEqual(self.undo(identifier=name), ([], 0))
            name = self.apply(render)['id']
            update.accept(self.project, self.next, [self.COMMAND])
            self.assertEqual(self.undo(identifier=name), ([], 0), 'also what was accepted')

    def test_r6_one_step_at_a_time_is_said_while_it_is_so(self):
        self.write(self.COMMAND)
        self.say('claude-code')
        self.apply()
        update.accept(self.project, self.next, [self.COMMAND])
        self.say('claude-code')
        for _ in range(2):
            notes, stale = self.undo()
            self.assertEqual((len(notes), stale), (1, 1))

    def test_r6_an_update_of_an_earlier_version_that_did_not_keep_the_record_says_it_too(self):
        self.write(self.COMMAND)
        self.say('claude-code')
        folder = self.project / '.harness/backups' / self.apply(False)['id']
        journal = json.loads((folder / 'journal.json').read_text())
        del journal['record']
        (folder / 'journal.json').write_text(json.dumps(journal))
        self.assertEqual(len(self.undo()[0]), 1, 'nobody can know whether somebody rendered')


if __name__ == '__main__':
    main()
