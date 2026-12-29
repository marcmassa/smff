"""FEAT-023, R3. The modules and the places of the specs in `rs/kernel`, asked to both languages.

    test_rs_modules.sh [NAME ...]    those tests of today, each of their calls asked to both; without one, all of this and TODAY
"""
from contextlib import redirect_stderr, redirect_stdout
import inspect
import io
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest import mock

import rs_probe
from rs_probe import Raised, ask, ended

import optional  # noqa: E402  (rs_probe puts .agents/lib in the path)
import spec_paths  # noqa: E402

TODAY = ('test_spec_dirs', 'test_modules.CatalogueTests', 'test_modules.SelectionTests', 'test_modules.InstalledTests')
# For `catalogue` and `gate` the Python answers in another way: only ModuleTests asks them.
WORKS = {f'{module.__name__}.{name.lstrip("_")}': getattr(module, name) for module, names in (
    (optional, '_manifest _valid _lacks selection owner missing installed settings_on needs require_configured require_command'),
    (spec_paths, 'spec_dir_name dir_names spec_dir_relative spec_dir_forms find_spec_dir resolve_spec_dir accepted_spec_dirs gate_spec_dir '
                 'feature_for_dir load_features')) for name in names.split()}
WORDS = {'source': 'framework', 'where': 'place', 'dirname': 'folder', 'name': 'command'}
# The Python ends with one of these, and a traceback, at a shape that it does not expect. The Rust says an error.
CRASH = KeyError, TypeError, AttributeError, RecursionError, IndexError
# Python 3.14 takes a path that cannot be looked at as one that is not there. The Rust stops, as those before it.
LOOKS = unittest.skipUnless(sys.version_info < (3, 14) and os.geteuid(), 'no error to see')

ONE = {'purpose': 'One', 'paths': ['.agents/lib/one.py', 'docs/one/', 'docs/one.md'], 'commands': ['go', 'go-on'],
       'settings': ['one', 'on.enabled', 'deep.a.b'], 'listeners': ['.agents/lib/one.py']}
PACE = {'purpose': '', 'paths': ['.agents/lib/affected.py'], 'settings': ['plan.enabled'], 'commands': []}
ODD = {'purpose': 'ñ', 'needs': ['one'], 'paths': ['odd//a/./b.py', 'two/'], 'settings': [], 'commands': ['two']}
SMALL = {'format_version': 1, 'on_by_default': ['on.enabled'], 'modules': {'one': ONE, 'pace': PACE, "it's": ODD}}
FILES = '.agents/lib/one.py', 'docs/one/a', 'docs/one.md', '.agents/lib/affected.py', 'odd/a/b.py', 'two/.hidden'
VALUES = (None, True, False, 0, 1, -0.0, 0.5, float('nan'), 10 ** 30, '', ' ', 'yes', [], [0], {}, {'a': None}, {'a': {}}, {'a': []}, {'a': [], 'b': 1},
          {'enabled': False}, {'enabled': {'x': 0}}, {'a': {'b': 1}}, {'a': {'b': {}}}, {'a': {'b': 0}})
BYTES = (b'', b'{', b'[]', b'null', b'{"a": 1 "b"}', b'{"a"\r\n: 1,\r\n x}', b'\xef\xbb\xbf{}', b'{"a": "\xff"}', b'{"a": "\xed\xa0\x80"}',
         b'\xff\xfe{\x00}\x00', b'{"modules": ' + b'9' * 4400 + b'}', b'{} {}')
DEEPEST = b'[' * 200000


def question(name, *args, **more):
    """What to ask to the Rust for a call of the Python, or None for a call that it says in another way."""
    given = {WORDS.get(key, key): value for key, value in inspect.signature(WORKS[name]).bind(*args, **more).arguments.items()}
    if name.startswith('optional.'):
        given.update(framework=given.get('framework') or optional.ROOT, root=given.get('root', optional.ROOT))
        modules = given.pop('valid', given.pop('modules', None))
        other = modules is not None and modules != optional.catalogue()
        if other or name == 'optional.require_configured' and Path(given['root']) != optional.ROOT:
            return None
    return None if given.pop('exists', None) else (name, given)


class Case(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve() / 'a project'
        self.root.mkdir()

    def put(self, relative, said=b''):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(said if isinstance(said, bytes) else json.dumps(said).encode())

    def lose(self, *names):
        for name in names:
            (self.root / name).unlink()

    def compare(self, mine, name, stricter=False, **values):
        """Both say the same; with `stricter`, the Rust may say an error of its own."""
        two = ended(ask, name, errors=Raised, **values)
        try:
            one = ended(mine)
        except CRASH:
            return self.assertEqual(two[0], 'raised', (name, values))
        if not (stricter and two[0] == 'raised'):
            self.assertEqual(json.dumps(one), json.dumps(two), (name, values))

    def same(self, name, *args, stricter=False, **more):
        name = f'{self.of}.{name}'
        if 'root' in inspect.signature(WORKS[name]).parameters:
            args = self.root, *args
        self.compare(lambda: WORKS[name](*args, **more), name, stricter, **question(name, *args, **more)[1])

    def refused(self, why, name, **values):
        with self.assertRaisesRegex(Raised, why):
            ask(f'{self.of}.{name}', root=self.root, **values)


class ModuleTests(Case):
    of = 'optional'

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(optional, 'ROOT', self.root)
        patch.start()
        self.addCleanup(patch.stop)
        self.put(optional.CATALOGUE, SMALL)
        for name in FILES:
            self.put(name)

    def manifest(self, said):
        self.put(optional.MANIFEST, said)

    def release(self, **fields):
        self.put(optional.CATALOGUE, dict(SMALL, **fields))

    def changed(self, **fields):
        self.release(modules=dict(SMALL['modules'], one=dict(ONE, **fields)))

    def gate(self, what, module, **more):
        def python():  # as `gate`, which also brings the code
            if not optional.installed(module):
                raise ValueError(optional._absent(what, module))
        self.compare(python, 'optional.gate', root=self.root, module=module, what=what, **more)

    def settings(self, **more):
        for name in ('manifest', 'selection', 'require_configured'):
            self.same(name, **more)
        for module in SMALL['modules']:
            self.same('settings_on', module, **more)
            self.same('needs', module, **more)

    def files(self, *modules, **more):
        for module in modules or (*SMALL['modules'], 'none'):
            for name in ('missing', 'installed', 'lacks'):
                self.same(name, module, **more)
            self.gate('it', module, **more)
        for name in ('go', 'go-on', 'two', 'g', 'other'):
            self.same('require_command', name, **more)

    def catalogue(self, source=None):
        def python():
            found = optional._declared(source)
            return dict(modules=[dict(name=name, **{field: one[field] for field in ('purpose', 'paths', 'settings', 'commands')},
                                      **{field: one.get(field, []) for field in ('listeners', 'needs')})
                                 for name, one in found['modules'].items()], on_by_default=found.get('on_by_default'))
        self.compare(python, 'optional.catalogue', root=source or self.root)

    def test_r3_the_catalogue_of_today(self):
        for source in (rs_probe.ROOT, None, self.root / 'none/.'):
            self.catalogue(source)

    def test_r3_a_catalogue_that_cannot_be_read(self):
        def ask_all():
            self.catalogue()
            self.files('one')
            self.same('require_configured')
            self.same('selection')
        path = self.root / optional.CATALOGUE
        for said in (*BYTES, DEEPEST):
            path.write_bytes(said)
            ask_all()
        path.unlink()
        ask_all()
        path.mkdir()
        ask_all()

    def test_r3_a_catalogue_of_another_version(self):
        for version in (0, 1, 2, 1.0, 1.5, True, False, '1', None, [1], 10 ** 30):
            self.release(format_version=version)
            self.catalogue()
        for end, more in ((-1, ', "format_version": 2}'), (-2, f', "one": {json.dumps(PACE)}}}}}')):  # a key that is repeated
            self.put(optional.CATALOGUE, (json.dumps(SMALL)[:end] + more).encode())
            self.catalogue()
            self.files()
        self.manifest({'on': {}, 'one': 1, 'modules': []})
        self.put(optional.CATALOGUE, {key: value for key, value in SMALL.items() if key != 'on_by_default'})  # the first two with modules
        self.catalogue()
        self.files()
        self.settings()

    def test_r3_a_catalogue_with_another_shape(self):
        """The Rust reads every entry first, and Python only what it needs: so the Rust refuses more."""
        wrongs = [dict(modules=wrong) for wrong in (None, [], 'one', 1, {'one': None}, {'one': []}, {'one': {}})]
        wrongs += [dict(on_by_default=wrong) for wrong in (None, 'on.enabled', {'on.enabled': 1}, [1])]
        for name in ('paths', 'settings', 'commands', 'listeners', 'needs', 'purpose'):
            shapes = [dict(ONE, **{name: wrong}) for wrong in (None, 'go' if name != 'purpose' else [], 1, {'go': 1}, ['go', 1], [['go']])]
            if name not in ('listeners', 'needs'):
                shapes.append({key: value for key, value in ONE.items() if key != name})
            wrongs += [dict(modules={'one': shape, 'pace': PACE}) for shape in shapes]
        for wrong in wrongs:
            self.release(**wrong)
            self.refused('^.agents/schemas/modules.json', 'catalogue')
            self.files('one', 'pace', stricter=True)

    def test_r3_a_module_in_part(self):
        self.files()
        for lost in FILES:
            self.lose(lost)
            self.files()
            for names in ([], ['one', "it's"], 'one', [['one']], None):
                self.manifest({'modules': names})
                self.gate('x: y', 'one')
            self.manifest(b'{')
            self.files('one')
            self.put(lost)

    def test_r3_a_file_that_is_another_thing(self):
        one, folder = self.root / '.agents/lib/one.py', self.root / 'docs/one'
        (folder / 'a').unlink()
        self.files('one')
        (folder / 'a').symlink_to('none')
        self.files('one')
        (folder / 'a').unlink()
        folder.rmdir()
        one.unlink()
        for path in (one, folder):
            for to in ('affected.py', '../two', 'one', 'one.py', 'none', '.', '/dev/null', 'affected.py/x', 'one.md'):
                path.symlink_to(to)
                self.files('one')
                path.unlink()
        one.mkdir()
        self.put('docs/one')
        self.files('one')

    @LOOKS
    def test_r3_a_place_that_cannot_be_looked_at_is_an_error(self):
        for place, module in (('.agents/lib', 'one'), ('two', "it's")):
            (self.root / place).chmod(0)
            self.files(module)
            (self.root / place).chmod(0o700)
        self.changed(paths=['x' * 300])
        self.files('one')
        self.refused('File name too long', 'installed', module='one')
        self.changed(paths=['a\0b', '\ud800', '', '..', '../a project/docs/one.md', '/etc/hosts', '/etc/', 'docs/one.md/.', 'docs/one.md/'])
        self.files('one')

    def test_r3_who_has_a_path(self):
        for paths in (ONE['paths'], [*ONE['paths'], '', '/', '//', '/x', '.', '..', '../up/']):
            self.changed(paths=paths)
            for relative in ('|.|./|/|//|///|/x|//x|///x|/../x|..|../|../..|../up|a/../../up/x|a/..|docs/one|docs/one/|./docs//one/./a|docs/one/..|'
                             'docs/one/../|docs/one.md/|docs/x/../one/../../docs/one.md|docs/one.md/.|Docs/one/a|docs/one\u200b/a|docs/one/\0|'
                             'docs/one.md\0|\ud800|docs/one/\ud800| docs/one.md|docs\\one\\a|docs/one.md\n|two|two/|odd/a/b.py|odd//a/./b.py').split('|'):
                self.same('owner', relative)

    def test_r3_a_list_of_modules(self):
        for names in ([], ['one'], ["it's"], ["it's", 'one'], ['pace', 'one', "it's"], ['one', 'one'], ['One'], ['one '], ['one\u200b'],
                      ['\ud800'], [None], [True], [1.0, 'one', 10 ** 30], [['one']], [{'one': 1}], ['x', 'y', 'one'], [float('nan')], None, False, 'one',
                      {'one': 1}, 1, ["a'b\"c"]):
            self.same('valid', names, optional.catalogue(), '--modules')
            self.manifest({'modules': names})
            self.same('selection')
            self.same('require_configured')
        self.manifest(b'{"modules": ["none"], "modules": ["one"]}')
        self.settings()
        self.put('release/' + optional.CATALOGUE, dict(SMALL, modules={'new': dict(PACE, settings=['one'])}))
        for names in (['one'], ['new']):
            self.manifest({'modules': names, 'one': 1})
            self.same('selection', self.root / 'release')
            self.same('needs', 'one', self.root / 'release')
            self.same('needs', 'new', self.root / 'release')

    def test_r3_a_manifest_that_cannot_be_read(self):
        self.lose('.agents/lib/one.py')
        for said in (*BYTES, DEEPEST):
            self.manifest(said)
            self.settings()
        self.manifest(b'{"one": ' + b'[' * 1001 + b']' * 1001 + b'}')
        self.settings(stricter=True)  # Python 3.13 reads some 10,000 lists in others, and those before it, less than 1,000
        self.refused('^.agents/agentic.json is nested too deep$', 'manifest')
        for to in ('none', 'agentic.json', 'lib', 'lib/affected.py/x'):
            self.lose(optional.MANIFEST)
            (self.root / optional.MANIFEST).symlink_to(to)
            self.settings()

    def test_r3_what_a_manifest_turns_on(self):
        self.lose('.agents/lib/one.py', '.agents/lib/affected.py')
        for value in VALUES:
            for key in ('one', 'on', 'deep', 'plan'):
                self.manifest({key: value})
                self.same('settings_on', 'one')
                self.same('require_configured')
        chance = random.Random(23)
        for _ in range(50):
            self.manifest({key: chance.choice(VALUES) for key in ('one', 'on', 'deep', 'plan') if chance.random() < .7})
            self.settings()

    def test_r3_a_check_that_names_a_selector(self):
        self.lose('.agents/lib/affected.py')
        first, second = optional.SELECTORS
        for checks in (None, {}, 'x', [], [1, None, []], [{'id': 'a', 'command': first}],
                       [{'id': 'a', 'command': ['b', second, first, first]}, {'id': 'c', 'command': [second]}],
                       [{'id': 'a', 'command': [first + ' ', [first], None, 1]}],
                       *([{'id': value, 'command': [first]}] for value in (*VALUES, "it's", '\ud800', 1e30))):
            self.manifest({'quality_checks': checks})
            self.same('needs', 'pace')
            self.same('require_configured')


WHOLE = {'id': 'F-1', 'name': 'sample', 'status': 'done'}
FEATURES = [{}, {'id': 'F-1'}, {'name': 'sample'}, {'id': '/etc', 'name': 'x'}, {'id': '..', 'name': '..'},
            *(dict(WHOLE, id=value) for value in ('', ' ', '\u2003\x1c', 1, ' F-1')),
            *(dict(WHOLE, name=value) for value in ('', '\n', 1, 'sample ', '../sample', 'a//b/./c', '.', '/etc', 'sam\u200bple', 'a\0b', 'SAMPLE', '\u202esample'))]


class PlaceTests(Case):
    of = 'spec_paths'

    def places(self, feature):
        self.same('spec_dir_name', feature)
        self.same('dir_names', feature)
        for base in ('specs', '.kiro/specs', ''):
            self.same('spec_dir_relative', feature, base)
            self.same('spec_dir_forms', feature, base)
            self.same('accepted_spec_dirs', feature, base)
            self.same('gate_spec_dir', feature, base)
        for more in ({}, dict(marker='tasks.md'), dict(marker=''), dict(bases=['.kiro/specs', 'specs/.']), dict(bases=[])):
            self.same('find_spec_dir', feature, **more)
            self.same('resolve_spec_dir', feature, **more)

    def printed(self, asked, root):
        def python():
            with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as errors:
                if spec_paths.main(['--root', str(root), asked]):
                    raise ValueError(errors.getvalue().strip())
            return out.getvalue().strip()
        self.compare(python, 'spec_paths.printed', root=root, asked=asked)

    def test_r3_the_folders_that_are_there(self):
        new, legacy, kiro = 'specs/F-1-sample', 'specs/sample', '.kiro/specs/F-1-sample'
        for there in ([new], [legacy], [kiro], [new, legacy], [legacy, kiro], [new, legacy, kiro]):
            with tempfile.TemporaryDirectory(dir=self.root) as folder, mock.patch.object(self, 'root', Path(folder)):
                for place in there:
                    (self.root / place).mkdir(parents=True)
                self.places(WHOLE)
                self.put(there[-1] + '/tasks.md')
                self.places(WHOLE)

    def test_r3_a_folder_that_is_another_thing(self):
        self.put('specs/sample/tasks.md')
        new = self.root / 'specs/F-1-sample'
        for to in ('none', 'F-1-sample', 'sample', 'sample/tasks.md', '/dev/null', 'sample/tasks.md/x'):
            new.symlink_to(to)
            self.places(WHOLE)
            new.unlink()
        self.put('specs/F-1-sample')
        for feature in (WHOLE, *FEATURES):
            self.places(feature)

    @LOOKS
    def test_r3_a_place_that_cannot_be_looked_at_is_an_error(self):
        """If not, a gate would take the folder of before while the other is there."""
        for name in ('specs/F-1-sample', 'specs/sample'):
            self.put(name + '/tasks.md')
        for folder in (self.root / 'specs/F-1-sample', self.root / 'specs'):
            folder.chmod(0)
            self.places(WHOLE)
            folder.chmod(0o700)
        self.places({'id': 'F' * 300, 'name': 'sample'})

    def test_r3_the_feature_of_a_folder(self):
        features = [1, None, *FEATURES, WHOLE, dict(WHOLE, name='F-1-sample', id='F-2')]
        for name in ('F-1-sample', 'sample', '', '\n', 'F-1-', '..', '..-..', 'F-2-F-1-sample', '1'):
            self.same('feature_for_dir', features, name)
            self.same('feature_for_dir', features[::-1], name)

    def test_r3_the_list_of_features(self):
        name = 'feature_list.json'
        for said in (None, *BYTES, b'{"features": [], "features": [{"id": "a", "id": "F-1", "name": "sample"}]}', {'features': [*FEATURES, WHOLE, 1, None, []]},
                     {'features': {}}, {}, [WHOLE]):
            if said is not None:
                self.put(name, said)
            self.same('load_features')
            for asked in ('F-1', 'sample', '/etc', '', '1'):
                self.printed(asked, self.root)

    def test_r3_what_the_hook_reads(self):
        link = self.root.parent / 'link'
        link.symlink_to(self.root.name)
        (self.root / 'inside').mkdir()
        for name in ('/etc', str(self.root), str(self.root / 'inside'), str(link / 'inside'), '../../x', 'sample'):
            self.put('feature_list.json', {'features': [{'id': 'F-1', 'name': name}, {'id': 'F-1', 'name': 'second'}]})
            for root in (self.root, link, self.root / 'inside/..', self.root / 'none'):
                self.printed('F-1', root)


def main():
    names = sys.argv[1:]
    well = bool(names) or unittest.main(exit=False, verbosity=0).result.wasSuccessful()
    rs_probe.ASKED.clear()
    for name, work in WORKS.items():
        rs_probe.shadow(sys.modules[work.__module__], work.__name__, lambda *args, name=name, **more: question(name, *args, **more))
    well = rs_probe.run(*names or TODAY) and well
    for asked, one, two in rs_probe.DIFFERENT[:10]:
        print('DIFFERENT', *(str(said)[:500] for said in (asked, one, two)), sep='\n  ', file=sys.stderr)
    print('calls of the tests of today, asked to both:', dict(rs_probe.ASKED))
    return 0 if well and not rs_probe.DIFFERENT and rs_probe.ASKED else 1


if __name__ == '__main__':
    sys.exit(main())
