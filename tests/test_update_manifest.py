"""The manifest of a person when its modules change: only the list and the commands of those modules (.agents/lib/update_modules.py)."""
import json
import unittest

from test_update_modules import FIX, MANIFEST, NAMES, STYLES, ModulesTest, command, ALL
from test_update_safe import MINE

import update  # noqa: E402


class TheirsTests(ModulesTest):
    def test_r9_a_changed_file_of_a_module_that_leaves_stays_and_is_named(self):
        self.write(FIX, MINE)
        self.write('docs/team-policy/our-decision.md', MINE)
        before, plan = self.everything(), self.planned('pace', 'insight')
        self.assertEqual({path for path, action in self.does(plan).items() if action == 'conflict'}, {FIX})
        done = self.to('pace', 'insight')
        self.assertEqual((self.read(FIX), done['conflicts']), (MINE, [{'path': FIX, 'reason': 'module factory not selected'}]))
        self.assertEqual(self.read('docs/team-policy/our-decision.md'), MINE)
        self.to(*NAMES)
        self.assertEqual((self.read(FIX), self.actions()[FIX]), (MINE, 'conflict'))
        for _ in range(2):
            update.restore_update(self.project)
        self.assertEqual(self.everything(), before)

    def test_r9_a_command_that_somebody_changed_stays_and_is_named(self):
        for entry in (command('fix', description='ours'), command('mend', body_file=FIX), command('fix', ours=1)):
            self.start(commands=[entry, command('fix'), 'ours', {'name': 'x', 'body_file': 7}])
            plan = self.planned('team')
            self.assertEqual(plan['modules']['commands'], {'add': [], 'take': ['fix'], 'kept': [
                {'name': entry['name'], 'reason': 'changed here; its module leaves'}]})
            self.assertIn('  command  /{} stays in the manifest: changed here'.format(entry['name']),
                          self.run_main('plan', self.project, '--modules=team'))
            self.to('team')
            self.assertEqual(json.loads(self.now())['commands'], [entry, 'ours', {'name': 'x', 'body_file': 7}])
            self.to('team', 'factory')
            self.assertEqual(json.loads(self.now())['commands'][0], entry, 'it is there: nothing is added')
            self.assertEqual(len(json.loads(self.now())['commands']), 3)

    def test_r9_a_command_of_the_project_with_that_name_is_not_replaced(self):
        ours = command('fix', body_file='ours/fix.md')
        self.start(modules=['team'], commands=[ours])
        plan = self.planned('team', 'factory')
        self.assertEqual(plan['modules']['commands'], {'add': [], 'take': [], 'kept': [
            {'name': 'fix', 'reason': 'of the project; the one of the module is not added'}]})
        self.to('team', 'factory')
        self.assertEqual(json.loads(self.now())['commands'], [ours])

    def test_r9_a_command_that_is_there_twice_leaves_whole(self):
        self.start(commands=[command('fix'), command('spec'), command('fix'), command('fix')])
        self.assertEqual(self.planned('team')['modules']['commands']['take'], ['fix'])
        self.to('team')
        self.assertEqual(self.commands(), ['spec'])

    def test_r9_a_command_that_the_person_deleted_does_not_return_with_another_module(self):
        self.start(modules=['factory'], commands=[command('spec')])
        self.to('factory', 'pace')
        self.assertEqual(self.commands(), ['spec'])

    def test_r9_only_the_list_and_the_commands_change_in_the_text(self):
        for style, text in STYLES.items():
            for listed in (False, True):
                if listed:
                    opening = text.index('{') + 1
                    text = text[:opening] + ' "modules" :[ "insight" ,"factory",  "ours" ], '.replace('ours', 'pace') + text[opening:]
                self.start(text)
                self.to('pace', 'insight', *[] if listed else ['team'])
                now, gone = self.now(), json.dumps(command('fix'))
                self.assertEqual(json.loads(now), dict(json.loads(text), modules=['insight', 'pace'] if listed else ['team', 'pace', 'insight'],
                                                       commands=[command('spec'), command('tell'), command('done')]), style)
                if listed:
                    self.assertIn(' "modules" :[ "insight",  "pace" ], ', now)
                for part in ('1.50', '\\u00e9\\/', '1E3', '"n": 1.50, "e"', '\r\n\t\t\t"name": "spec"', '" ,\n\n      {'):
                    self.assertEqual(part in now, part in text and part != '" ,\n\n      {', (style, part))
                self.assertEqual(now.count('\r\n'), now.count('\n') if style == 'tabs' else 0)
                self.assertEqual((now[:1], now[-1:], gone in now), (text[:1], text[-1:], False), style)

    def test_r9_the_text_of_a_returned_command_is_as_the_others(self):
        for style, text in STYLES.items():
            if style == 'hand':  # there the space that it had is not known
                continue
            self.start(text.replace('{', '{"modules": ["team", "pace", "insight", "factory"],', 1))
            before = self.now()
            self.to('team', 'pace', 'insight')
            self.assertNotIn('/fix', self.now())
            self.to(*NAMES)
            self.assertEqual(json.loads(self.now()), json.loads(before), style)
            if style == 'two':  # the others write its letters, or its colons, in another way
                self.assertEqual(self.now(), before)
            self.assertEqual(self.now().count('\n'), before.count('\n'), style)

    def test_r9_a_list_with_its_commas_at_the_start_of_the_line_is_still_json(self):
        self.start('{"modules": ["team"]\n , "n": 1\n , "commands":\n [ %s\n , "ours"\n ]\n}' % json.dumps(command('spec'), indent=1))
        self.to('team', 'factory')
        self.assertEqual(json.loads(self.now()), {'modules': ['team', 'factory'], 'n': 1, 'commands': [command('spec'), command('fix'), 'ours']})
        self.assertIn('}\n , {\n', self.now())

    def test_r9_the_mode_of_the_manifest_stays(self):
        for mode in (0o600, 0o444):
            self.start()
            (self.project / MANIFEST).chmod(mode)
            self.to('team')
            self.assertEqual((self.project / MANIFEST).stat().st_mode & 0o777, mode)


class DamagedTests(ModulesTest):
    def test_r9_a_manifest_that_cannot_be_changed_is_refused_and_stays(self):
        twice = json.dumps(ALL)[:-1]
        for text, problem in (
                ('{"commands": [', 'is not valid JSON'), ('[]', 'must be an object'), (' ', 'is not valid JSON'),
                ('{"modules": "team"}', 'is not a list'), ('{"modules": null}', 'is not a list'), ('{"modules": ["gone"]}', 'names no module'),
                (twice + ', "commands": []}', 'has "commands" twice'), (twice + ', "modules": ["pace"], "modules": ["team"]}', 'has "modules" twice'),
                ('{"modules": ["team"], "commands": {}}', '"commands" in .* is not a list')):
            self.start(text)
            with self.subTest(text[-60:]):
                self.refused(problem, 'team', 'factory')
        (self.project / MANIFEST).unlink()
        self.refused('the project has no ' + MANIFEST, 'team')

    def test_r9_a_manifest_without_commands_gets_the_ones_of_the_module(self):
        for text in ('{"modules": []}', '{\n  "modules": [\n  ]\n}\n', '{"modules": [], "commands": []}'):
            self.start(text)
            self.to('factory')
            self.assertEqual(json.loads(self.now()), {'modules': ['factory'], 'commands': [command('fix')]})
        self.start('{}')
        self.to('team')
        self.assertEqual(json.loads(self.now()), {'modules': ['team']})

    def test_r9_a_manifest_that_is_a_link_is_refused(self):
        outside = self.base / 'outside.json'
        outside.write_text(self.now())
        (self.project / MANIFEST).unlink()
        (self.project / MANIFEST).symlink_to(outside)
        text = outside.read_text()
        self.refused(MANIFEST + ' cannot be changed: symlink in path', 'team')
        self.assertEqual(outside.read_text(), text)


if __name__ == '__main__':
    unittest.main()
