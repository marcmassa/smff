"""FEAT-023, R3. `kernel::python` and the first functions of `git_state` say what the Python says, and a difference is seen."""
import json
from pathlib import Path
import re
import sys
import tempfile
import time
import unittest

import rs_probe
from rs_probe import ROOT, Raised, ask, same

import git_state  # noqa: E402  (rs_probe puts .agents/lib in the path)

BROKEN = ('', ' ', '{', '{"a"', '{"a":', '{"a":1', '{"a":1,', '{"a" 1}', '{1:2}', '[', '[1', '[1 2]', '[1,,2]', '"abc', '"a\nb"', '"\\x"',
          '"\\', '"\\u12"', '"\\u12zz"', '"\\u', '1 2', '01', '-', '1.', '1e', '.5', 'nul', 'tru', '-Inf', '\ufeff{}', '\n\n  x',
          '[1,\n 2,\n x]', '{"é": "ñ", 1}', '{"a": {"b": [1, {"c" 2}]}}', '9' * 4301, '-' + '9' * 4400, '\x00', '[1]\x0b', '\u00a01')
COMMA = '[1,]', '{"a":1,}', '[1 , ]'
VALUES = (None, True, False, 0, -1, 10 ** 30, 1.0, 1e16, 1e-5, 0.1, float('inf'), float('nan'), '', "it's", '"', '\'"', 'é\u200b\n\x7f',
          '\udcff', '\U0001f600', [], {}, [1, [2, {'a': None}]], {'a': {'b': []}, "'": 1})
BYTES = (b'', b'a\r\nb\rc\n', 'é'.encode(), b'\xff', b'a\xc3', b'\xe2\x82', b'\xe2\x28', b'\xc0\xaf', b'\xed\xa0\x80', b'\xf0\x9f\x98',
         b'ab\xf5', b'\xf4\x90\x80\x80', b'\xe2\x82\xacx\x80')


class PythonTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def test_r3_why_a_json_is_broken(self):
        for text in (*BROKEN, *(COMMA if sys.version_info >= (3, 13) else ())):
            same(self, lambda: json.loads(text), 'python.loads', text=text)
        for text in ('[1, 2.5, "a"]', ' {"a": NaN, "b": [true]} ', '"\\ud83d\\ude00\\udc00"'):
            same(self, lambda: json.loads(text), 'python.loads', text=text)

    def test_r3_repr(self):
        for value in VALUES:
            same(self, lambda: repr(value), 'python.repr', value=value)

    def test_r3_a_text_that_is_read(self):
        path = self.root / "a 'file'"
        for data in BYTES:
            path.write_bytes(data)
            same(self, lambda: path.read_text(encoding='utf-8'), 'python.read_text', path=path)
        for wrong in (self.root, self.root / 'none', path / 'below'):
            same(self, lambda: wrong.read_text(encoding='utf-8'), 'python.read_text', path=wrong)
        with self.assertRaises(rs_probe.Raised) as raised:
            ask('python.read_text', path=self.root / 'none')
        self.assertEqual(raised.exception.kind, 'missing')

    def test_r3_what_git_says(self):
        def python(*args, **more):
            said = git_state._git(self.root, *args, **more)
            return dict(code=said.returncode, out=said.stdout, errors=said.stderr)
        question = [b'%040d\n' % number for number in range(5000)]  # more than a pipe holds
        for args, more in ((('init', '-q'), {}), (('rev-parse', '--show-toplevel'), {}), (('rev-parse', 'HEAD^{commit}'), {}),
                           (('cat-file', '--batch'), dict(input=b''.join(question))), (('-c', 'alias.k=!kill -9 $$', 'k'), {})):
            same(self, lambda: python(*args, **more), 'git_state.git', root=self.root, args=args, **more)
        for root in (self.root, self.root / '.git', Path('/')):
            same(self, lambda: git_state.require_repository(root), 'git_state.require_repository', root=root)
        with self.assertRaisesRegex(Raised, 'cannot know if a is an ancestor of b'):  # the Python says that it is none
            ask('git_state.is_ancestor', root=self.root, ancestor='a', descendant='b')
        for at in (0, 951827696, int(time.time())):
            same(self, lambda: time.strftime(git_state.MOMENT, time.gmtime(at)), 'git_state.moment', at=at)


class Example:
    @staticmethod
    def moment(at):
        return git_state_moment(at)


def git_state_moment(at):
    if at < 0:
        raise ValueError('before')
    return '1970-01-01T00:00:00Z'


class ShadowTests(unittest.TestCase):
    def test_r3_a_difference_of_a_shadow_is_seen(self):
        module = sys.modules[__name__]
        self.addCleanup(setattr, module, 'git_state_moment', git_state_moment)
        self.addCleanup(rs_probe.DIFFERENT.clear)
        rs_probe.shadow(module, 'git_state_moment', lambda at: ('git_state.moment', dict(at=at)))
        self.assertEqual(Example.moment(0), '1970-01-01T00:00:00Z')
        self.assertEqual(rs_probe.DIFFERENT, [])
        Example.moment(1)
        with self.assertRaises(ValueError):
            Example.moment(-1)
        self.assertEqual([one for _, one, _ in rs_probe.DIFFERENT], [('gave', '1970-01-01T00:00:00Z'), ('raised', 'before')])
        with self.assertRaises(AssertionError):
            same(self, lambda: 'another', 'git_state.moment', at=0)

    def test_r3_the_probe_answers_for_every_function(self):
        """A function of `kernel` that the probe does not know would be compared by nobody."""
        asked = ''.join(path.read_text() for path in (ROOT / 'rs/kernel/tests/probe').glob('*.rs'))
        for path in sorted((ROOT / 'rs/kernel/src').glob('*.rs')):
            module = 'git_state' if path.stem == 'git_run' else path.stem
            for name in re.findall(r'^pub fn (\w+)', path.read_text(), re.M) if path.stem != 'python' else ():
                self.assertRegex(asked, rf'\b{module}::{name}\b')


if __name__ == '__main__':
    unittest.main()
