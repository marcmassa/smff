"""An update that changes the modules of a project, and its undoing: `--modules` (.agents/lib/update_modules.py)."""
import json
import os
import shutil
import unittest
from unittest import mock

from test_update import ROOT
from test_update_safe import MINE, SafeTest

import inventory  # noqa: E402
import optional  # noqa: E402
import update  # noqa: E402
import update_journal  # noqa: E402
import update_modules  # noqa: E402

MANIFEST, VERIFY, FIX = optional.MANIFEST, '.agents/lib/verify.py', '.agents/commands/fix.md'
NAMES = ['team', 'factory', 'pace', 'insight']
MODULES = {'team': (['.agents/lib/team_policy.py', 'docs/team-policy/'], ['team_policy']),
           'factory': ([VERIFY, FIX], ['verification.require_full_before_done']),
           'pace': (['.agents/lib/affected.py'], ['check_plan.enabled']),
           'insight': (['.agents/lib/telemetry.py', '.agents/commands/tell.md'], ['telemetry', 'context_digest.enabled'])}
CATALOGUE = {'format_version': 1, 'on_by_default': ['context_digest.enabled'], 'modules': {
    name: {'purpose': name, 'paths': paths, 'settings': settings, 'commands': ['verify'] if name == 'factory' else []} for name, (paths, settings) in MODULES.items()}}


def command(name, **more):
    return dict({'name': name, 'description': 'What /{} does — día'.format(name), 'body_file': '.agents/commands/{}.md'.format(name)}, **more)


ALL = {'version': 1, '_comment': 'ours, with "modules": [] in it', 'commands': [command('spec'), command('fix'), command('tell'), command('done')],
       'x-ours': {'commands': [], 'modules': ['no'], 'n': 1.50}}
FILES = dict({path + ('example.json' if path.endswith('/') else ''): path + ' v1\n' for paths, _settings in MODULES.values() for path in paths},
             **{'check.sh': 'v1\n', optional.CATALOGUE: json.dumps(CATALOGUE), '.agents/commands/spec.md': 'spec\n'})
OF = {name: {path for path in FILES if optional.owner(path, CATALOGUE['modules']) == name} for name in NAMES}
# As a person may write it: two spaces, tabs with the line ends of Windows, one line, and by hand.
STYLES = {'two': json.dumps(ALL, indent=2, ensure_ascii=False) + '\n',
          'tabs': json.dumps(ALL, indent='\t').replace('\n', '\r\n'), 'line': json.dumps(ALL, separators=(',', ':')),
          'hand': '\n{ "version":1,\n\n   "commands" : [\n      %s,\n      %s ,\n\n      %s,\n      %s\n   ],\n   "n": 1.50, "e": 1E3, "s": "\\u00e9\\/" }\n\n'
                  % tuple(json.dumps(entry) for entry in ALL['commands'])}


class ModulesTest(SafeTest):
    def setUp(self):
        super().setUp()
        self.release = self.tree('next', dict(FILES, **{'check.sh': 'v2\n', MANIFEST: json.dumps(ALL, indent=2)}))
        self.start()

    def start(self, text=None, **changes):
        """A project with every module, and this manifest."""
        shutil.rmtree(str(self.project))
        self.project = self.tree(self.project.name, dict(FILES, **{MANIFEST: '{}'}))
        self.manifest(text or json.dumps(dict(ALL, **changes), indent=2))

    def manifest(self, text):
        (self.project / MANIFEST).write_bytes(text.encode('utf-8'))

    def now(self):
        return (self.project / MANIFEST).read_bytes().decode('utf-8')

    def planned(self, *names):
        return update.plan_update(self.project, self.release, modules=list(names))

    def does(self, plan):
        return {item['path']: item['action'] for item in plan['actions'] if item['action'] not in ('current', 'keep')}

    def to(self, *names):
        """Change to these modules."""
        return update.apply_update(self.project, self.release, self.planned(*names)['plan_digest'], modules=list(names))

    def files(self):
        return {path for path in FILES if (self.project / path).is_file()}

    def commands(self):
        return [entry['name'] for entry in json.loads(self.now())['commands']]

    def refused(self, problem, *names):
        before = self.everything()
        self.assertRaisesRegex(ValueError, problem, self.planned, *names)
        self.assertEqual(self.everything(), before)
        self.assertFalse((self.project / update_journal.BACKUPS).exists())


class ListTests(ModulesTest):
    def test_r9_a_module_leaves_with_its_files_its_name_and_its_command(self):
        self.start(modules=NAMES)
        before, plan = self.everything(), self.planned('team', 'pace', 'insight')
        self.assertEqual(self.everything(), before, 'the plan changes nothing')
        self.assertEqual(self.does(plan), dict({path: 'remove' for path in OF['factory']}, **{'check.sh': 'replace', MANIFEST: 'replace'}))
        self.assertEqual(plan['modules'], {'list': ['team', 'pace', 'insight'], 'come': [], 'leave': ['factory'],
                                           'commands': {'add': [], 'take': ['fix'], 'kept': []}})
        self.assertEqual({item['reason'] for item in plan['actions'] if item['action'] == 'remove'}, {'module factory not selected'})
        self.assertEqual(self.to('team', 'pace', 'insight')['modules'], plan['modules'])
        self.assertEqual(self.files(), set(FILES) - OF['factory'])
        self.assertEqual(json.loads(self.now()), dict(ALL, modules=['team', 'pace', 'insight'], commands=[
            entry for entry in ALL['commands'] if entry['name'] != 'fix']))
        self.assertEqual(self.does(self.plan()), {}, 'nothing is left to do')

    def test_r9_a_module_comes_with_its_files_its_name_and_its_command(self):
        self.start(modules=['insight'], commands=[command('spec'), command('tell'), command('ours'), command('done')])
        self.apply()  # the list was written by hand: the files of the others leave
        self.assertEqual(self.files(), set(FILES) - OF['team'] - OF['factory'] - OF['pace'])
        before, plan = self.everything(), self.planned('insight', 'factory')
        self.assertEqual(self.does(plan), dict({path: 'add' for path in OF['factory']}, **{MANIFEST: 'replace'}))
        self.assertEqual(plan['modules'], {'list': ['factory', 'insight'], 'come': ['factory'], 'leave': [],
                                           'commands': {'add': ['fix'], 'take': [], 'kept': []}})
        self.assertEqual({item['reason'] for item in plan['actions'] if item['action'] == 'add'}, {'module factory selected'})
        name = self.to('insight', 'factory')['id']
        self.assertEqual((json.loads(self.now())['modules'], self.commands()), (['insight', 'factory'], ['spec', 'fix', 'tell', 'ours', 'done']))
        self.assertTrue(OF['factory'] <= self.files())
        self.assertEqual(update.restore_update(self.project, identifier=name)['restored'], name)
        self.assertEqual(self.everything(), before)

    def test_r9_a_project_without_a_list_has_every_module(self):
        text = self.now()
        plan = self.planned(*NAMES)
        self.assertEqual((plan['modules']['come'], plan['modules']['leave'], self.does(plan)), ([], [], {'check.sh': 'replace'}))
        self.to(*NAMES)
        self.assertEqual(self.now(), text, 'it has them all already, and those of a later version')
        before = self.everything()
        self.to('pace', 'team')
        self.assertEqual((json.loads(self.now())['modules'], list(json.loads(self.now()))[-1]), (['team', 'pace'], 'modules'))
        self.assertEqual((self.files(), self.commands()), (set(FILES) - OF['factory'] - OF['insight'], ['spec', 'done']))
        update.restore_update(self.project)
        self.assertEqual(self.everything(), before)
        self.assertNotIn('modules', json.loads(self.now()))

    def test_r9_the_same_list_leaves_the_manifest_as_it_is(self):
        self.start(json.dumps(dict(ALL, modules=['insight', 'team'], commands=[command('fix')])))
        self.apply()
        before = self.everything()
        plan = self.planned('team', 'insight')
        self.assertEqual((self.does(plan), plan['modules']['commands']), ({}, {'add': [], 'take': [], 'kept': []}))
        self.assertEqual(plan, self.planned('insight', 'team'), 'the order says nothing')
        self.to('insight', 'team')
        self.assertEqual({path for path, entry in self.everything().items() if before.get(path) != entry}, set())

    def test_r9_none_leaves_the_core_alone(self):
        for changes in ({}, {'modules': NAMES}):
            self.start(**changes)
            before = self.everything()
            self.run_main('apply', self.project, '--modules', 'none', '--plan', self.planned()['plan_digest'])
            self.assertEqual((json.loads(self.now())['modules'], self.files()), ([], set(FILES) - set().union(*OF.values())))
            update.restore_update(self.project)
            self.assertEqual(self.everything(), before)

    def test_r9_taking_returning_and_taking_again_each_undone(self):
        for style, text in STYLES.items():
            self.start(text)
            self.apply()
            self.to(*NAMES[:2], NAMES[3])  # with a list
            seen = [self.everything()]
            for names in (['team', 'insight'], ['team', 'factory', 'insight'], ['team', 'insight']):
                self.to(*names)
                seen.append(self.everything())
            with_it, without, again, last = [entry[MANIFEST][1] for entry in seen]
            self.assertEqual((last, with_it == without), (without, False), style)
            self.assertEqual(json.loads(again), dict(json.loads(with_it), modules=['team', 'insight', 'factory']), style)
            self.assertEqual(len(self.backups()), 5, 'the same change twice has two folders')
            for before in seen[-2::-1]:
                update.restore_update(self.project)
                self.assertEqual(self.everything(), before, style)

    def test_r9_an_unknown_or_repeated_name_is_refused(self):
        valid = '; valid modules: team, factory, pace, insight'
        for text, problem in (('nope', "names no module with 'nope'"), ('team,team', 'repeats a module'), ('', "names no module with ''"),
                              ('none,team', "names no module with 'none'"), ('Team', "names no module with 'Team'")):
            before = self.everything()
            for args in (('plan',), ('apply', '--plan', 'x')):
                self.assertEqual(self.run_main(*args, self.project, '--modules=' + text, code=1),
                                 '[FAIL] update: --modules {}{}\n'.format(problem, valid))
            self.assertEqual(self.everything(), before)
        for operation in ('restore', 'keep', 'accept', 'adopt', 'remove'):
            self.assertIn('--modules is for update-plan and update-apply', self.run_main(operation, self.project, '--modules=team', code=1))

    def test_r20_a_module_without_the_one_that_it_needs_is_refused_and_nothing_changes(self):
        needing = json.loads(json.dumps(CATALOGUE))
        needing['modules']['pace']['needs'] = ['factory']
        (self.release / optional.CATALOGUE).write_text(json.dumps(needing))
        before = self.everything()
        self.refused("--modules has 'pace' without 'factory', which it needs; valid modules: team, factory, pace, insight", 'team', 'pace')
        self.assertEqual(self.everything(), before)
        self.to('pace', 'factory')
        self.assertEqual(json.loads(self.now())['modules'], ['factory', 'pace'])

    def test_r9_a_release_that_lacks_a_module_that_comes_is_refused(self):
        (self.release / VERIFY).unlink()
        self.start(modules=['team'])
        self.refused("the release does not have the module 'factory'", 'team', 'factory')


class DigestTests(ModulesTest):
    def test_r9_the_digest_is_of_one_list_only(self):
        digests = {names: self.planned(*names)['plan_digest'] for names in (('team',), ('team', 'pace'), tuple(NAMES))}
        digests[None] = self.plan()['plan_digest']
        self.assertEqual(len(set(digests.values())), 4)
        before = self.everything()
        for names, digest in digests.items():
            for other in digests:
                if other != names:
                    said = self.run_main('apply', self.project, '--plan', digest, *([] if other is None else ['--modules', ','.join(other)]), code=3)
                    self.assertIn('--modules', said)
        self.assertEqual(self.everything(), before)
        self.run_main('apply', self.project, '--plan', digests['team', 'pace'], '--modules', 'pace,team')
        self.assertEqual(json.loads(self.now())['modules'], ['team', 'pace'])

    def test_r9_a_manifest_edited_after_the_plan_is_not_changed(self):
        digest = self.planned('team')['plan_digest']
        for edit in (self.now() + ' ', self.now().replace('"spec"', '"ours"')):
            self.manifest(edit)
            before = self.everything()
            self.run_main('apply', self.project, '--plan', digest, '--modules=team', code=3)
            self.assertEqual(self.everything(), before)

    def test_r9_a_release_with_another_command_needs_another_plan(self):
        self.start(modules=['team'], commands=[])
        digest = self.planned('team', 'factory')['plan_digest']
        self.write(MANIFEST, json.dumps(dict(ALL, commands=[command('fix', description='other')])), self.release)
        self.run_main('apply', self.project, '--plan', digest, '--modules=team,factory', code=3)

    def test_r9_the_plan_is_said_in_a_terminal(self):
        said = self.run_main('plan', self.project, '--modules', 'team,pace,insight')
        self.assertIn('  modules  team, pace, insight  (come: none; leave: factory)\n  command  /fix leaves the manifest\n', said)
        self.assertIn('  replace  {}  (its modules and their commands)\n'.format(MANIFEST), said)
        self.assertIn('  remove   {}  (module factory not selected)\n'.format(VERIFY), said)
        plan = json.loads(self.run_main('plan', self.project, '--modules', 'team,pace,insight', '--json'))
        self.assertEqual(plan, self.planned('team', 'pace', 'insight'))
        done = json.loads(self.run_main('apply', self.project, '--modules', 'team,pace,insight', '--plan', plan['plan_digest']))
        self.assertEqual(done['modules'], plan['modules'])
        self.assertNotIn('modules', self.plan())


class NeededTests(ModulesTest):
    def test_r9_a_module_that_a_setting_or_a_check_needs_is_refused_with_its_name(self):
        for module, changes, named in (
                ('factory', {'verification': {'require_full_before_done': True}}, 'verification.require_full_before_done'),
                ('insight', {'telemetry': {'posthog': {}}, 'context_digest': {}}, 'telemetry, context_digest.enabled'),
                ('pace', {'quality_checks': [{'id': 'rust', 'command': ['cargo', '{affected:cargo}']}]}, 'rust: {affected:cargo}')):
            for listed in ({}, {'modules': NAMES}):
                self.start(**changes, **listed)
                self.refused('^{} in {} needs the module {!r}, which would leave: nothing was changed. Set it to false, or change that '
                             'check, or keep the module'.format(named.replace('{', r'\{'), MANIFEST, module), *set(NAMES) - {module})
                self.planned(module)
        self.start(verification={'require_full_before_done': True}, telemetry={'posthog': {}})
        self.refused("before_done in .* needs the module 'factory'.*; telemetry in .* needs the module 'insight'", 'team')

    def test_r9_turning_the_setting_off_is_the_way_out(self):
        self.start(verification={'require_full_before_done': False}, context_digest={'enabled': False}, telemetry=False)
        self.to('team')
        self.assertEqual(json.loads(self.now())['context_digest'], {'enabled': False}, 'the settings stay')

    def test_r9_a_module_that_was_already_out_does_not_stop_another(self):
        self.start(modules=['team'], context_digest={})
        self.apply()
        self.to('team', 'pace')
        self.start(modules=['team'], context_digest={})  # taken by hand, and its files are still here
        self.refused("context_digest.enabled in .* needs the module 'insight'", 'team', 'pace')


class UndoTests(ModulesTest):
    def test_r9_a_change_that_fails_or_is_killed_leaves_the_project_as_it_was(self):
        before, plan = self.everything(), self.planned('team')
        work = len([item for item in plan['actions'] if item['action'] in update.MUTATING])
        for call in range(1, work + 1):
            with self.fails_at('_mutate', call), self.assertRaisesRegex(ValueError, 'the project is as it was'):
                self.to('team')
            self.assertEqual(self.everything(), before, call)
        for function, call in (('_mutate', 2), ('_mutate', work), ('_write_json', 3)):
            self.killed(function, call, 'apply', self.project, '--modules=team', '--plan', plan['plan_digest'])
            self.assertNotEqual(self.everything(), before)
            self.assertRaisesRegex(ValueError, 'interrupted update', self.planned, 'team')
            update.restore_update(self.project)
            self.assertEqual(self.everything(), before, (function, call))

    def test_r9_a_text_that_is_not_the_one_of_the_plan_is_not_written(self):
        before, real, calls = self.everything(), update_modules.rewritten, []

        def other(*args):
            calls.append(args)
            return real(*args) + (b' ' if len(calls) == 3 else b'')  # the plan, the plan again to apply it, and its text
        with mock.patch.object(update_modules, 'rewritten', other), self.assertRaisesRegex(ValueError, 'nothing was applied'):
            self.to('team')
        self.assertEqual((self.everything(), len(calls)), (before, 3))

    def test_r9_a_manifest_edited_while_it_applies_is_theirs(self):
        with self.fails_at('_mutate', 1, ValueError('stop'), after=lambda: self.manifest('{"ours": 1}')), \
                self.assertRaisesRegex(ValueError, 'what somebody edited, or may have edited, meanwhile: ' + MANIFEST):
            self.to('team')
        self.assertEqual(self.now(), '{"ours": 1}')

    def test_r9_a_manifest_edited_after_the_change_stops_undoing_and_is_named(self):
        text = self.now()
        self.to('team')
        self.manifest(self.now().replace('spec', 'ours'))
        before = self.everything()
        self.assertRaisesRegex(ValueError, 'would overwrite: ' + MANIFEST, update.restore_update, self.project)
        self.assertEqual(self.everything(), before)
        update.restore_update(self.project, True)
        self.assertEqual(self.now(), text)
        (folder,) = self.backups()
        self.assertEqual((self.project / update_journal.BACKUPS / folder / 'edited' / MANIFEST).read_bytes(), before[MANIFEST][1])

    def test_r9_undoing_after_accepting_and_keeping_returns_the_list_and_the_manifest_stays_the_projects(self):
        self.write('check.sh', MINE)
        self.write('.agents/commands/spec.md', MINE)
        before = self.everything()
        name = self.to('team')['id']
        self.assertEqual(inventory.load(self.project)['files'][MANIFEST], json.loads(before[inventory.INVENTORY][1])['files'][MANIFEST])
        update.accept(self.project, self.release, ['check.sh'])
        update.keep(self.project, ['.agents/commands/spec.md'])
        update.restore_update(self.project, identifier=name)
        after = self.everything()
        self.assertEqual({path for path in set(before) | set(after) if before.get(path) != after.get(path)}, {inventory.INVENTORY})


if __name__ == '__main__':
    unittest.main()
