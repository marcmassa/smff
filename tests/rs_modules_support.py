"""FEAT-023, R3. The modules of a small catalogue, and how both languages are asked for them: for test_rs_modules.py."""
import inspect
import json
import os
import re
from pathlib import Path
import sys
import tempfile
import unittest

from rs_probe import Raised, ask, ended

import optional  # noqa: E402  (rs_probe puts .agents/lib in the path)
import spec_paths  # noqa: E402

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
UNSEEN = 'Too many levels of symbolic links|Not a directory'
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
        """Both say the same; with `stricter`, the Rust may say an error of its own, with those words if it is a text."""
        two = ended(ask, name, errors=Raised, **values)
        try:
            one = ended(mine)
        except CRASH:
            return self.assertEqual(two[0], 'raised', (name, values))
        if not (stricter and two[0] == 'raised' and (stricter is True or re.search(stricter, two[1]))):
            self.assertEqual(json.dumps(one), json.dumps(two), (name, values))

    def same(self, name, *args, stricter=False, **more):
        name = f'{self.of}.{name}'
        if 'root' in inspect.signature(WORKS[name]).parameters:
            args = self.root, *args
        self.compare(lambda: WORKS[name](*args, **more), name, stricter, **question(name, *args, **more)[1])

    def refused(self, why, name, **values):
        with self.assertRaisesRegex(Raised, why):
            ask(f'{self.of}.{name}', root=self.root, **values)
