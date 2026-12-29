"""What an update says to the person that its files do not show: `notes`, in the plan and in what was done (.agents/lib/update_modules.py,
update_render.py), and what `update-accept` and `update-keep` leave."""
import json
import re
import shlex
import unittest

from test_modules import ROOT
from test_update_modules import ALL, CATALOGUE, FILES, FIX, MANIFEST, NAMES, OF, VERIFY, ModulesTest, command
from test_update_safe import MINE

import install_record  # noqa: E402
import inventory  # noqa: E402
import optional  # noqa: E402
import update  # noqa: E402
import update_modules  # noqa: E402
import update_render  # noqa: E402

RECORD, SPEC, CODEX = '.harness/generated.json', '.agents/commands/spec.md', '.codex/hooks.json'
HERE = '.claude/settings.json'
NOT_FACTORY = [name for name in NAMES if name != 'factory']


class NotesTest(ModulesTest):
    def notes(self, *names, options=()):
        """What the plan says and, once it is applied, what the result says: the same."""
        given = [*(['--modules', ','.join(names)] if names else []), *options]
        plan = json.loads(self.run_main('plan', self.project, '--json', *given))
        said = plan.get('notes', [])
        shown = self.run_main('plan', self.project, *given)
        for note in said:
            self.assertIn('\n' + note + '\n', shown)
        done = json.loads(self.run_main('apply', self.project, '--plan', plan['plan_digest'], *given))
        self.assertEqual(done.get('notes', []), said)
        return said

    def rendered(self, **clis):
        """As if these agent CLIs had been rendered, each with the files of its record."""
        self.write(RECORD, json.dumps({'format_version': 1, 'clis': {
            cli.replace('_', '-'): {path: '0' * 64 for path in paths} for cli, paths in clis.items()}}))
        for path in [path for paths in clis.values() for path in paths]:
            self.write(path, '{}')

    def listed(self, *names, **changes):
        """A project that has these modules, by its list."""
        self.start(modules=NAMES, **changes)
        self.to(*names)


class ArriveTests(NotesTest):
    def without_factory(self, **changes):
        """A project from before the module existed: neither its files nor its command, and nobody took it out."""
        self.start(commands=[command('spec'), command('done')], **changes)
        document = inventory.load(self.project)
        for path in OF['factory']:
            (self.project / path).unlink()
            del document['files'][path]
        self.write(inventory.INVENTORY, json.dumps(document))

    def test_r9_a_module_that_arrives_brings_its_command_also_when_no_list_left_it_out(self):
        for changes, names in (({}, NAMES), ({}, NAMES[:3]), ({'modules': ['factory', 'team', 'pace', 'insight']}, NAMES),
                               ({'modules': ['factory']}, ['factory'])):
            self.without_factory(**changes)
            before, plan = self.everything(), self.planned(*names)
            self.assertEqual((plan['modules']['come'], plan['modules']['commands']['add']), (['factory'], ['fix']), (changes, names))
            self.to(*names)
            manifest = json.loads(self.now())
            self.assertEqual(self.commands(), ['spec', 'fix', 'done'])
            self.assertEqual(manifest.get('modules'), changes.get('modules') if names == NAMES or changes else names)
            self.assertTrue(OF['factory'] <= self.files())
            update.restore_update(self.project)
            self.assertEqual(self.everything(), before)

    def test_r9_an_update_without_modules_says_which_command_does_not_come(self):
        self.without_factory(modules=['factory', 'team'])
        self.assertEqual(self.notes()[2:], [
            "note: the module 'factory' comes without its command /fix: only --modules writes in {}. Plan and apply with "
            '--modules=team,factory'.format(MANIFEST)])
        self.assertEqual(self.notes(), [], 'it is said when the module comes')
        self.without_factory()
        self.manifest(json.dumps(ALL))
        self.assertEqual([note for note in self.notes() if 'command /' in note], [], 'its command is there')

    def test_r9_a_new_file_of_a_module_that_is_here_does_not_return_its_command(self):
        self.without_factory()
        self.write(VERIFY, VERIFY + ' v1\n')
        document = inventory.load(self.project)
        document['files'][VERIFY] = inventory.load(self.release)['files'][VERIFY]
        self.write(inventory.INVENTORY, json.dumps(document))
        self.assertEqual(self.does(self.plan())[FIX], 'add')
        self.assertEqual((self.planned(*NAMES)['modules']['come'], self.notes()), ([], []))

    def test_r9_a_command_that_the_person_deleted_stays_out_while_its_module_is_here(self):
        self.start(commands=[command('spec')])
        (self.project / VERIFY).unlink()
        self.assertEqual(self.planned(*NAMES)['modules']['come'], [])
        self.assertEqual([note for note in self.notes(*NAMES) if 'command' in note], [])


class LeaveTests(NotesTest):
    @staticmethod
    def goes(name, *kept):
        return 'note: the module {!r} leaves: "modules" in {} does not have it. What goes: {}. To keep it, plan and apply with --modules={}'.format(
            name, MANIFEST, name, ','.join(kept))

    def test_r20_a_module_that_leaves_with_an_update_is_named_with_the_list_that_keeps_it(self):
        for needs, kept in ((None, ['pace', 'insight']), (['team'], ['team', 'pace', 'insight'])):
            catalogue = json.loads(json.dumps(CATALOGUE))
            catalogue['modules']['pace']['needs'] = needs or []
            self.release = self.tree('needs' if needs else 'alone', dict(FILES, **{MANIFEST: json.dumps(ALL), optional.CATALOGUE: json.dumps(catalogue)}))
            self.listed(*kept)
            document = inventory.load(self.project)
            for path in OF['team'] & self.files():  # what it needs is not here
                (self.project / path).unlink()
                del document['files'][path]
            self.write(inventory.INVENTORY, json.dumps(document))
            self.manifest(json.dumps(dict(ALL, modules=['insight'])))  # as it was before the module was one
            before = self.everything()
            self.assertEqual(self.notes(), [self.goes('pace', *kept)])
            self.assertEqual((self.files() & OF['pace'], self.notes()), (set(), []), 'it has left')
            update.restore_update(self.project)
            update.restore_update(self.project)
            self.assertEqual(self.everything(), before)
            self.assertEqual(self.notes(*kept), [], 'what the note says keeps it')
            self.assertEqual((OF['pace'] - self.files(), self.notes()), (set(), []))
        self.assertEqual(self.notes('team', 'insight'), [], 'nor where the person asks for it')

    def test_r9_a_kept_file_of_a_module_that_leaves_is_named(self):
        self.write(FIX, MINE)
        update.keep(self.project, [FIX])
        self.assertEqual(self.notes(*NOT_FACTORY), [
            "note: {} stays, though its module 'factory' leaves: update-keep made it the project's".format(FIX)])
        self.assertEqual((self.read(FIX), self.notes(*NOT_FACTORY), self.notes()), (MINE, [], []))
        self.start()
        update.keep(self.project, [FIX])
        (self.project / FIX).unlink()
        self.assertEqual(self.notes(*NOT_FACTORY), [], 'it is not there')

    def test_r9_a_check_or_a_hook_that_uses_a_module_that_leaves_is_named_and_not_refused(self):
        uses = {'quality_checks': [
            {'id': 'reach', 'command': ['python3', './.agents/lib/affected.py']}, {'id': 'text', 'command': 'bash x && cat .agents/lib/verify.py'},
            {'id': 'state', 'command': ['bash', '-c', './.agents/bootstrap.sh  verify --status']}, {'id': 'docs', 'command': ['ls', 'docs/team-policy/a.md']},
            {'id': 'two', 'command': ['./.agents/bootstrap.sh', 'verify']}, {'id': 'other', 'command': ['./.agents/bootstrap.sh', 'verify-all']},
            {'id': 'none', 'command': ['cargo', 'test', 'verify']}, 'ours', {'command': 7}],
            'hooks': [{'event': 'on_check_pass', 'script': './.agents/lib/verify.py'}, {'event': 'on_edit', 'script': 'hooks/mine.sh'}, 7]}
        text = "note: {} uses the module {!r}, which leaves: it would fail. Change it in " + MANIFEST
        expected = [text.format(*pair) for pair in (
            ("the check 'docs'", 'team'), ("the check 'text'", 'factory'), ("the check 'state'", 'factory'), ("the check 'two'", 'factory'),
            ("the hook of 'on_check_pass'", 'factory'), ("the check 'reach'", 'pace'))]
        self.start(**uses)
        self.assertEqual(self.notes('insight'), expected)
        self.start(modules=['insight'], **uses)
        self.assertEqual(self.notes(), [self.goes(name, *NAMES) for name in NAMES[:3]] + expected, 'a list edited by hand, too')
        self.assertEqual(self.notes(), [], 'they have left')
        for value in (None, {}, 7, [None]):
            self.start(quality_checks=value, hooks=value)
            self.assertEqual(self.notes('insight'), [])

    def test_r9_the_same_file_written_in_another_way_is_of_its_module(self):
        for name in ('./' + FIX, './/.agents/commands/../commands/fix.md'):
            self.start(commands=[command('fix'), command('mend', body_file=name)])
            self.assertEqual(self.planned('team')['modules']['commands'], {'add': [], 'take': ['fix'], 'kept': [
                {'name': 'mend', 'reason': 'changed here; its module leaves'}]})
            self.start(modules=['team'], commands=[command('fix', body_file=name)])
            self.assertEqual(self.planned('team', 'factory')['modules']['commands'], {'add': [], 'take': [], 'kept': []})
        self.assertEqual([optional.owner(path) for path in ('./docs/team-policy/x.md', 'docs/team-policy/', '', 'docs/../check.sh')],
                         ['team', 'team', None, None])


class IncompleteTests(NotesTest):
    def test_r9_a_module_that_returns_without_a_file_that_was_deleted_says_how_to_complete_it(self):
        self.project = self.base / 'my project'
        self.project.mkdir()
        self.start()
        self.write(VERIFY, MINE)
        self.to(*NOT_FACTORY)
        (self.project / VERIFY).unlink()
        way = "note: the module 'factory' is not complete without {}, deleted here. In the SMFF checkout, run after this: " \
            './.agents/bootstrap.sh update-accept {} {}'.format(VERIFY, shlex.quote(str(self.project)), VERIFY)
        self.assertEqual(self.notes(*NAMES), [way])
        self.assertFalse((self.project / VERIFY).exists())
        self.assertEqual(self.notes(), [way], 'while it is not there')
        self.assertNotIn('notes', update.accept(self.project, self.release, [VERIFY]), 'now it is complete')
        self.assertEqual((self.notes(), self.read(VERIFY)), ([], VERIFY + ' v1\n'))

    def test_r9_a_kept_file_that_is_not_there_has_another_way(self):
        self.start()
        update.keep(self.project, [FIX])
        (self.project / 'check.sh').unlink()
        self.assertEqual(self.notes(*NAMES), [], 'it is there, and the other is of no module: the plan names it')
        (self.project / FIX).unlink()
        self.assertEqual(self.notes(*NAMES), [
            "note: the module 'factory' is not complete without {}, which update-keep made the project's: copy it from the SMFF "
            'checkout'.format(FIX)])

    def test_r7_accepting_one_of_two_and_keeping_a_missing_file_say_what_is_missing(self):
        self.start()
        for path in (FIX, VERIFY, 'check.sh'):
            (self.project / path).unlink()
        done = json.loads(self.run_main('accept', self.project, FIX))
        self.assertEqual(done['notes'], ["note: the module 'factory' is not complete: {} is not here".format(VERIFY)])
        done = json.loads(self.run_main('keep', self.project, VERIFY, 'check.sh', SPEC))
        self.assertEqual(done['notes'], [
            'note: {} is not here, and no update will bring it: copy it from the SMFF checkout if it is needed'.format(path)
            for path in (VERIFY, 'check.sh')])


class RenderedTests(NotesTest):
    """Without `--render`, on records written by hand; test_update_modules_render.py does it with real renders."""

    def note(self, *clis, option='Plan and apply with --render, or run'):
        return ['note: the generated files of {} are not rendered again, and check.sh would fail if a render writes them in another way. '
                '{} after this: cd {} && {}'.format(', '.join(clis), option, shlex.quote(str(self.project)), ' && '.join(
                    './.agents/bootstrap.sh ' + cli for cli in clis))]

    def test_r5_what_changes_the_generated_files_is_said_with_the_command_that_renders_them(self):
        self.project = self.base / 'my project'
        self.project.mkdir()
        self.listed(*NAMES)
        self.rendered(claude_code=[HERE], codex=[CODEX])
        for names, said in ((['team', 'factory', 'insight'], False), (NOT_FACTORY, True), (NAMES, True), (NAMES[:3], True), (NAMES, True),
                            (NAMES, False), (NAMES[1:], False)):
            self.assertEqual(self.notes(*names), self.note('claude-code', 'codex') if said else [], names)
        self.write(SPEC, 'spec 2\n', self.release)
        self.record()
        self.assertEqual(self.notes(), self.note('claude-code', 'codex'), 'a new text of a command, in any update')
        self.write(VERIFY, 'verify 2\n', self.release)
        self.record()
        self.assertEqual(self.notes(), [], 'no render reads it: only whether it is there')
        self.write('.agents/adapters/codex/new.tmpl', 'x', self.release)
        self.record()
        self.assertEqual(self.notes(), self.note('claude-code', 'codex'))
        self.assertEqual(self.notes(), [])

    def record(self):
        (self.release / inventory.INVENTORY).unlink()
        install_record.create(self.release)

    def test_r5_nothing_is_said_where_nothing_was_rendered(self):
        self.listed(*NAMES)
        self.assertEqual(self.notes(*NOT_FACTORY), [])
        gone = [{'path': '.agents/lib/telemetry.py', 'action': 'remove', 'current': 'x', 'new': None}]
        for cli, path, said in (('gemini-cli', 'GEMINI.md', []), ('codex', CODEX, self.note('codex')), ('claude-code', HERE, self.note('claude-code'))):
            self.rendered(**{cli.replace('-', '_'): [path]})
            self.assertEqual(update_render.notes(self.project, gone), said, 'only some have something of insight')

    def test_r9_only_the_command_changes(self):
        self.start(modules=['team'], commands=[command('spec')])  # the files were never taken away
        self.rendered(claude_code=[HERE])
        self.assertEqual(self.notes('team', 'factory', 'pace', 'insight'), self.note('claude-code'))

    def test_r7_accepting_says_it_too_and_keeping_changes_nothing_of_a_render(self):
        self.start()
        self.rendered(claude_code=[HERE])
        self.write(SPEC, MINE)
        self.write('check.sh', MINE)
        (self.project / VERIFY).unlink()
        for path, said in (('check.sh', None), (SPEC, self.note('claude-code', option='Run')), (VERIFY, self.note('claude-code', option='Run'))):
            self.assertEqual(json.loads(self.run_main('accept', self.project, path)).get('notes'), said, path)
        self.write(SPEC, MINE)
        self.assertEqual(json.loads(self.run_main('keep', self.project, SPEC)), {'project_owned': [SPEC]})


class HadTests(NotesTest):
    """Which agent CLIs a project already had: `rendered`, on records written by hand."""

    def had(self, clis, targets, gone=('insight',), theirs=False):
        self.start(**{} if targets is None else {'target_clis': targets})
        self.rendered(**clis)
        for path in [path for name in gone for path in OF[name]]:
            (self.project / path).unlink()
        if theirs:
            self.write(CODEX, '{"hooks": {}}')
        return update_render.rendered(self.project)

    def test_r5_a_cli_whose_only_file_left_with_its_module_is_still_had(self):
        both, claude = ['claude-code', 'codex'], {'claude_code': [HERE]}
        for given, expected in (
                ((dict(claude, codex=[]), both), both), (({'codex': []}, ['codex']), ['codex']), ((dict(claude, codex=[]), None), both),
                ((dict(claude, codex=[]), ['claude-code']), ['claude-code']),  # the person took it out of the project
                ((claude, both), ['claude-code']),  # never rendered here
                ((dict(claude, codex=[]), both, ()), ['claude-code']),  # the module is here: `clean` emptied it
                (({'claude_code': [], 'codex': []}, both), []),  # `clean --all`, with the module out
                ((dict(claude, codex=[]), both, ('insight',), True), ['claude-code'])):  # a file of the team, which no render touches
            self.assertEqual(self.had(*given), expected, given)

    def test_r5_what_cannot_be_read_counts_as_not_had(self):
        for path, text in ((MANIFEST, '{'), (MANIFEST, '[]'), (optional.CATALOGUE, '{'), (optional.CATALOGUE, None), (MANIFEST, None)):
            self.had({'codex': []}, ['codex'])
            self.write(path, text) if text else (self.project / path).unlink()
            self.assertEqual(update_render.rendered(self.project), [], (path, text))

    def test_r5_a_declared_cli_with_nothing_here_is_named_and_not_rendered(self):
        self.had({'codex': []}, ['codex', 'gemini-cli', 'x', 7, []], ())
        said = self.run_main('plan', self.project, '--render')
        self.assertIn('  render   nothing', said)
        self.assertIn('\nnote: codex has nothing generated here, as after `clean`, so this does not render it. If you want it, run after this: '
                      'cd {} && ./.agents/bootstrap.sh codex\n'.format(shlex.quote(str(self.project))), said)
        self.assertEqual(said.count('note: '), 1, 'the others were never rendered')


class ManifestTests(NotesTest):
    def test_r9_a_manifest_nested_too_deep_is_refused_without_a_trace(self):
        for depth in (30000, *range(900, 1010, 10)):
            text = json.dumps(ALL).replace('{', '{"n": ' + '[' * depth + ']' * depth + ',', 1)
            self.manifest(text)
            for options in (['--modules=team'], []):
                try:
                    self.run_main('plan', self.project, *options)
                except AssertionError:  # it was refused: it must say why
                    said = self.run_main('plan', self.project, *options, code=1)
                    self.assertRegex(said, r'^\[FAIL\] update: .*(nested too deep|recursion)')
            self.assertEqual(self.now(), text)
        self.assertRaisesRegex(ValueError, MANIFEST + ' is nested too deep', self.deep)

    def deep(self):
        self.manifest('[' * 30000 + ']' * 30000)
        optional._manifest(self.project)

    def test_r9_a_byte_order_mark_is_refused_with_the_way_out(self):
        self.manifest('\ufeff' + json.dumps(ALL))
        self.refused('is not valid JSON: it starts with a byte order mark; save it as UTF-8 without BOM', 'team')


class SuiteTests(unittest.TestCase):
    def test_every_file_of_the_updates_runs_in_one_suite(self):
        ran = []
        for suite in ('test_update.sh', 'test_update_render.sh'):
            (names,) = re.findall(r'^for name in (.*); do$', (ROOT / 'tests' / suite).read_text(encoding='utf-8'), re.M)
            ran += ['test_{}.py'.format(name) for name in names.split()]
        self.assertEqual(sorted(ran), sorted(path.name for path in (ROOT / 'tests').glob('test_update*.py')))


if __name__ == '__main__':
    unittest.main()
