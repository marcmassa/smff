"""An installation led by an agent: the places that are still to be written (.agents/lib/pending.py), and the
skeletons that hold them."""
import json
import re
import shutil
import sys
from unittest import main

from install_support import TEXT, add_feature, complete, fill_markers
from m1_support import ROOT, RepositoryTest
from test_modules import LEFT_OUT, NOT_INSTALLED

sys.path.insert(0, str(ROOT / '.agents/adapters/_common'))

import install_record  # noqa: E402
import inventory  # noqa: E402
import optional  # noqa: E402
import pending  # noqa: E402
from render_init_apply import CURRENT_AFTER_INIT  # noqa: E402

SKELETONS = ROOT / '.agents/skeletons'
NAMES = ('PROJECT.md', 'README.md', 'DESIGN.md')
MARK = '<!-- smff:write {} -->'
FEATURES = {'project': 'shop', 'features': [{'id': 'FEAT-001', 'name': 'cart'}]}


class PlaceTest(RepositoryTest):
    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode('utf-8'))

    def places(self, **files):
        """What is left in a project with nothing but these files; `PROJECT` is PROJECT.md."""
        for name, text in files.items():
            self.write(name + '.md', text)
        return pending.pending(self.root)

    def lines(self, name, text):
        """The lines of the places found in one document."""
        found = self.places(**{name: text})
        self.assertEqual({place[0] for place in found} - {name + '.md'}, set())
        (self.root / (name + '.md')).unlink()
        return [place[1] for place in found]

    def files(self, project):
        return {name: (project / name).read_bytes() for name in inventory.payload(project)}


class MarkerTests(PlaceTest):
    def test_r6_a_marker_has_its_file_line_and_instruction_in_every_document(self):
        self.assertEqual(self.places(), [], 'an empty folder')
        self.write('steering/b.md', '---\nname: b\n---\n\n# b\n\n' + MARK.format('The rules of b') + '\n')
        self.write('steering/a.md', '# a\n' + MARK.format('The rules of a'))
        self.write('feature_list.json', json.dumps(FEATURES))
        readme = '# Shop\n\nSells.\n\n  {}  \n{}\n'.format(MARK.format('How to run it'), MARK.format('More'))
        design = '# Design\n\n## Parts\n' + MARK.format('Each part: what it does') + '\n'
        found = self.places(DESIGN=design, README=readme,
                            PROJECT='# Shop\r\n\r\n## Limits\r\n<!--smff:write Budget -->\r\n')
        self.assertEqual(found, [
            ('PROJECT.md', 4, 'Budget'), ('README.md', 5, 'How to run it'), ('README.md', 6, 'More'),
            ('DESIGN.md', 4, 'Each part: what it does'), ('steering/a.md', 2, 'The rules of a'),
            ('steering/b.md', 7, 'The rules of b')])

    def test_r6_a_marker_without_an_instruction_is_still_a_place(self):
        found = self.places(README='# Shop\n<!-- smff:write -->\n<!--smff:write-->\n')
        self.assertEqual([place[:2] for place in found], [('README.md', 2), ('README.md', 3)])
        self.assertTrue(all(place[2] for place in found))

    def test_r6_text_about_markers_is_not_a_marker(self):
        marker = MARK.format('something') + '\n'
        for name in ('AGENTS.md', 'CONTRIBUTING.md', '.agents/INSTALL.md', '.agents/skeletons/PROJECT.md',
                     'docs/README.md', 'docs/PROJECT.md', 'specs/FEAT-001-cart/design.md', 'progress/current.md',
                     'steering/old/a.md', 'steering/notes.txt', 'web/README.md'):
            self.write(name, '# Title\n\n## Empty\n\n' + marker)
        self.write('steering/c.md', '# c\n\nWrite `{}` where text is missing.\n'.format(marker[:-1]) +
                   '<!-- smff:writes x -->\n<!-- write x -->\n')
        self.assertEqual(self.places(README='# Shop\n\n- ' + marker + 'A line ' + marker), [])

    def test_r6_a_steering_file_is_written_or_deleted(self):
        for name in ('a', 'b'):
            self.write('steering/{}.md'.format(name), '# {}\n{}\n'.format(name, MARK.format('Rules')))
        self.write('steering/a.md', '# a\n\nNames are in English.\n')
        self.assertEqual([place[0] for place in self.places()], ['steering/b.md'])
        (self.root / 'steering/b.md').unlink()
        self.assertEqual(self.places(), [])
        shutil.rmtree(str(self.root / 'steering'))
        self.assertEqual(self.places(), [])


class HeadingTests(PlaceTest):
    def test_r6_a_heading_without_text_is_a_place_in_the_brief_and_the_design_only(self):
        text = '# Shop\n\n## Limits\n\n## Parts\nThe web.\n\n## Agreement ##\n\n'
        for name in ('PROJECT', 'DESIGN'):
            found = self.places(**{name: text})
            self.assertEqual([place[:2] for place in found], [(name + '.md', 3), (name + '.md', 8)])
            self.assertIn('"Limits"', found[0][2])
            self.assertIn('"Agreement"', found[1][2])
            (self.root / (name + '.md')).unlink()
        self.assertEqual(self.places(README=text), [])
        self.write('steering/a.md', text)
        self.assertEqual(self.places(), [])

    def test_r6_the_text_under_a_deeper_heading_is_text_of_the_ones_above(self):
        for text, lines in (
                ('# A\n## B\n### C\ntext\n', []),
                ('# A\n## B\n### C\n## D\ntext\n', [2, 3]),        # nothing in B but a heading
                ('# A\n## B\ntext\n### C\n## D\ntext\n', [4]),
                ('# A\n### B\n## C\ntext\n### D\n', [2, 5]),
                ('# A\n## B\n# C\ntext\n', [1, 2]),
                ('# A\n## B\n### C\n' + MARK.format('x') + '\n## D\n', [4, 5]),
                ('# A\n', [1]), ('text\n', []), ('', [])):
            self.assertEqual(self.lines('DESIGN', text), lines, text)

    def test_r6_a_heading_with_its_marker_is_one_place(self):
        self.assertEqual(self.lines('PROJECT', '# A\n## B\n' + MARK.format('x') + '\n\n## C\ntext\n'), [3])

    def test_r6_a_rule_or_a_comment_is_not_text_and_a_diagram_is(self):
        for body, empty in (('---', True), ('<!-- later -->', True), ('<!--\nlater\n\n# on\n-->', True),
                            ('```\n```', True), ('***\n<!-- a --> <!-- b -->', True), ('- ' + MARK.format('x'), True),
                            ('<!-- a --> text', False), ('| web | shop |', False), ('- Año', False),
                            ('```\nweb --> shop\n```', False), ('```sh\n# run\n```', False),
                            ('~~~~\n```\n# run\n~~~\n~~~~', False), ('#hashtag', False)):
            self.assertEqual(self.lines('PROJECT', '# A\n\ntext\n\n## B\n\n{}\n\n## C\ntext\n'.format(body)),
                             [5] if empty else [], body)

    def test_r6_a_line_with_a_hash_in_a_code_block_is_not_a_heading(self):
        text = '# A\n\n## B\n\n```sh\n# install\n# run\nmake\n```\n\n## C\n'
        self.assertEqual(self.lines('DESIGN', text), [11])
        self.assertEqual(self.lines('DESIGN', '# A\n\n```make``` runs it.\n\n## B\n'), [5], 'code in a line of text')
        self.assertEqual(self.lines('DESIGN', '# A\ntext\n\n## B\n\n```\n'), [4], 'a block that nobody closed')


class FeatureListTests(PlaceTest):
    def test_r6_the_name_of_the_project_and_the_first_features_are_places(self):
        def found(**fields):
            self.write('feature_list.json', json.dumps(dict(FEATURES, **fields), indent=2) + '\n')
            return self.places()
        self.assertEqual(found(), [])
        self.assertEqual(found(project='smff:write The name'), [('feature_list.json', 2, 'The name')])
        self.assertEqual([place[:2] for place in found(features=[])], [('feature_list.json', 3)])
        self.assertEqual([place[:2] for place in found(project='smff:write', features=[], rules={})],
                         [('feature_list.json', 2), ('feature_list.json', 3)])
        self.assertTrue(all(place[2] for place in self.places()))
        self.assertEqual(found(project='About smff:write'), [])
        self.write('feature_list.json', '{"project": "shop"}')
        self.assertEqual([place[:2] for place in self.places()], [('feature_list.json', 1)])

    def test_r6_a_feature_list_that_cannot_be_read_never_means_nothing_left(self):
        for text in ('{broken', '[]', 'null'):
            self.write('feature_list.json', text)
            self.assertRaisesRegex(ValueError, 'feature_list.json', pending.pending, self.root)
            result = self.command(sys.executable, ROOT / '.agents/lib/pending.py', '--root', self.root, ok=False)
            self.assertEqual((result.returncode, result.stdout), (1, ''))
            self.assertIn('[FAIL] init --pending: feature_list.json', result.stderr)


class NewProjectTests(PlaceTest):
    def test_r7_a_project_is_new_by_its_brief_or_by_its_inventory(self):
        def installed(*names):
            (self.root / inventory.INVENTORY).unlink(missing_ok=True)
            for name in names:
                self.write(name, 'x\n')
            install_record.create(self.root)
        self.assertFalse(pending.is_new(self.root), 'an empty folder')
        installed('README.md')
        self.assertFalse(pending.is_new(self.root), 'installed before the briefs')
        installed('README.md', 'PROJECT.md')
        self.assertTrue(pending.is_new(self.root))
        (self.root / 'PROJECT.md').unlink()
        self.assertTrue(pending.is_new(self.root), 'the brief was lost, the inventory lists it')
        (self.root / inventory.INVENTORY).unlink()
        self.assertFalse(pending.is_new(self.root))
        self.write('PROJECT.md', '# Shop\n')
        self.assertTrue(pending.is_new(self.root), 'no inventory')


class SkeletonTests(PlaceTest):
    def test_r5_a_skeleton_is_headings_with_their_markers_and_nothing_of_smff(self):
        self.assertEqual(sorted(path.name for path in SKELETONS.iterdir()), sorted(NAMES))
        for name in NAMES:
            text = (SKELETONS / name).read_text(encoding='utf-8')
            lines = [line for line in text.split('\n') if line]
            headings = [line for line in lines if line.startswith('#')]
            markers = [line for line in lines if pending.MARKER.match(line)]
            self.assertEqual(len(lines), len(headings) + len(markers), name)
            for heading in headings[0 if name != 'DESIGN.md' else 1:]:
                self.assertRegex(text, r'(?m)^{}\n<!-- smff:write .+ -->$'.format(re.escape(heading)), name)
            shutil.copy2(str(SKELETONS / name), str(self.root))
            instructions = [pending.MARKER.match(line).group(1).strip() for line in markers]
            self.assertEqual([place[2] for place in self.places() if place[0] == name], instructions)
            self.assertNotRegex(text.replace('smff:write', ''), r'(?i)smff|harness|framework')

    def test_r3_the_brief_asks_for_every_part_and_for_who_agreed_and_when(self):
        shutil.copy2(str(SKELETONS / 'PROJECT.md'), str(self.root))
        text = (self.root / 'PROJECT.md').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'(?m)^## (.+)$', text), [
            'What it is', 'Limits', 'Architecture', 'Technologies', 'First features', 'Agreement'])
        self.assertRegex(self.places()[-1][2], r'(?i)who agreed.+ date.+ yes')

    def test_r5_the_files_of_steering_hold_a_marker(self):
        files = sorted((ROOT / 'steering').glob('*.md'))
        self.assertTrue(files)
        found = [place[0] for place in pending.pending(ROOT)]
        for path in files:
            self.assertEqual(found.count('steering/' + path.name), 1, path.name)
            self.assertNotIn('TODO', path.read_text(encoding='utf-8'))

    def test_r11_the_list_of_places_is_core_and_the_skeletons_go_with_fleet(self):
        self.assertTrue((ROOT / '.agents/lib/pending.py').is_file())
        self.assertIsNone(optional.owner('.agents/lib/pending.py'))
        self.assertEqual({optional.owner('.agents/skeletons/' + path.name) for path in SKELETONS.iterdir()}, {'fleet'})


class ExportTests(PlaceTest):
    """What `export` writes in a new project."""

    def test_r5_a_new_project_has_the_skeletons_and_no_document_of_smff(self):
        project = self.export()
        for name in NAMES:
            self.assertEqual((project / name).read_bytes(), (SKELETONS / name).read_bytes(), name)
        for name in ('README.md', 'LICENSE', 'SECURITY.md', 'DESIGN.md', 'examples'):
            self.assertTrue((ROOT / name).exists(), name)
            self.assertEqual((project / name).exists(), name in NAMES, name)
        self.assertEqual((project / '.agents/LICENSE').read_bytes(), (ROOT / 'LICENSE').read_bytes())
        steering = [path.name for path in (ROOT / 'steering').glob('*.md')]
        self.assertEqual(sorted(path.name for path in (project / 'steering').iterdir()), sorted(steering))
        self.assertLessEqual({'steering/' + name for name in steering}, {place[0] for place in pending.pending(project)})
        files = inventory.load(project)['files']
        self.assertEqual([files[name]['ownership'] for name in ('PROJECT.md', '.agents/LICENSE')], ['seed', 'framework'])
        self.assertTrue(pending.is_new(project))

    def test_r5_the_feature_list_and_the_progress_files_hold_no_example_work(self):
        project = self.export()
        text = (project / 'feature_list.json').read_text(encoding='utf-8')
        features = json.loads(text)
        self.assertEqual(features['features'], [])
        self.assertRegex(features['project'], '^smff:write .+')
        texts = {path.name: path.read_text(encoding='utf-8') for path in (project / 'progress').iterdir()}
        self.assertEqual(set(texts), {name + '.md' for name in ('current', 'progress', 'backlog', 'decisions', 'handoff')})
        for old, _new in CURRENT_AFTER_INIT:
            self.assertIn(old, texts['current.md'], 'init --apply replaces it')
            texts['current.md'] = texts['current.md'].replace(old, '')
        for name, found in dict(texts, features=text.replace(pending.WORD, '')).items():
            self.assertNotRegex(found, r'(?i)smff|harness|example|first \w+ feature|- \[.\]', name)

    def test_r5_a_source_without_the_skeletons_refuses_to_export(self):
        core, whole, part, dest = self.root / 'core', self.export(), self.root / 'part', self.root / 'dest'
        self.command(ROOT / '.agents/bootstrap.sh', 'export', core, '--modules', 'none', cwd=ROOT)
        self.assertEqual([(core / name).read_bytes() for name in NAMES], [(SKELETONS / name).read_bytes() for name in NAMES])
        self.assertFalse((core / '.agents/skeletons').exists(), 'they go with their module')
        shutil.copytree(str(whole), str(part))
        (part / '.agents/skeletons/README.md').unlink()
        shutil.rmtree(str(whole / '.agents/skeletons'))
        dest.mkdir()
        refused = '[FAIL] modules: {}\n'
        for source, message in (
                (core, refused.format(LEFT_OUT)), (whole, refused.format(NOT_INSTALLED + '; missing files: .agents/skeletons/')),
                (part, 'ERROR: the source does not have .agents/skeletons/README.md\n')):
            before = self.files(source)
            for place in (dest, self.root / 'absent'):
                result = self.command(source / '.agents/bootstrap.sh', 'export', place, '--modules', 'none', ok=False)
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (1, '', message.format('export', 'fleet')))
            self.assertEqual((list(dest.iterdir()), (self.root / 'absent').exists()), ([], False))
            self.assertEqual(self.files(source), before)


class CommandTests(PlaceTest):
    """`init --pending` and the files of steering/ in a real export."""

    def pending(self, project, *options):
        result = self.command('./.agents/bootstrap.sh', 'init', '--pending', *options, cwd=project, ok=False,
                              env=dict(self.env, PYTHONDONTWRITEBYTECODE='1'))
        return result.returncode, result.stdout.splitlines(), result.stderr

    def test_r6_the_command_lists_what_is_left_until_there_is_nothing(self):
        project = self.export()
        before = self.files(project)
        code, lines, errors = self.pending(project)
        self.assertEqual((code, errors, self.files(project)), (1, '', before))
        self.assertEqual(lines[:-1], ['{}:{}: {}'.format(*place) for place in pending.pending(project)])
        self.assertEqual({line.split(':')[0] for line in lines[:-1]}, set(NAMES) | {
            'feature_list.json', 'steering/global-conventions.md', 'steering/implementer-patterns.md'})
        self.assertEqual(lines[-1], 'init: {} places to write'.format(len(lines) - 1))
        fill_markers(project)
        code, lines, errors = self.pending(project)
        self.assertEqual((code, len(lines), lines[-1]), (1, 2, 'init: 1 place to write'), 'the first feature')
        add_feature(project)
        self.assertEqual(self.pending(project), (0, ['init: nothing left to write'], ''))
        self.assertIn(TEXT, (project / 'PROJECT.md').read_text(encoding='utf-8'))
        self.assertEqual(self.pending(project, '--nope')[0:2], (2, []))

    def test_r6_a_render_does_not_bring_back_a_steering_file_that_was_deleted(self):
        project = self.export()
        gone, kept = [project / 'steering' / name for name in ('implementer-patterns.md', 'global-conventions.md')]
        kept.unlink()
        gone.unlink()
        self.command('./.agents/bootstrap.sh', 'cursor', cwd=project)
        self.assertEqual((gone.exists(), kept.exists()), (False, False))
        (project / 'PROJECT.md').unlink()
        self.command('./.agents/bootstrap.sh', 'cursor', cwd=project)
        self.assertTrue(kept.exists(), 'a project from before the briefs gets the file as it did')

    def test_r7_a_declared_steering_file_with_a_marker_fails_the_check(self):
        project = self.export()
        path = project / '.agents/agentic.json'
        manifest = json.loads(path.read_text(encoding='utf-8'))
        entry = manifest['_template_steering_examples'][0]
        self.save_manifest(project, dict(manifest, steering=[
            {key: entry[key] for key in ('name', 'file', 'description', 'applies_to')}]))
        found = "steering 'global-conventions': file 'steering/global-conventions.md' still contains '<!-- smff:write'"
        checked = self.command('./check.sh', '--no-color', cwd=project, ok=False)
        self.assertEqual(checked.returncode, 1)
        self.assertIn('[ERROR] ' + found, checked.stdout)
        complete(project)
        checked = self.command('./check.sh', '--no-color', cwd=project)
        self.assertNotIn('[ERROR]', checked.stdout)


if __name__ == '__main__':
    main()
