"""Public error codes and messages from both panels without a socket."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from look import Folders, write
from reads import ROOT, panel, probe
import optional
import panel_actions


class Errors(Folders):
    def compare(self, home=None):
        handler = object.__new__(panel.Handler)
        handler.server = SimpleNamespace(projects=SimpleNamespace(started=str(self.root)), parts=[])
        handler.path = '/modules'
        handler._ours = handler._secret = lambda: True
        handler._said = lambda code, body: [code, json.dumps(body)]
        with patch.object(optional, 'ROOT', home or ROOT):
            expected = handler.do_GET()
        actual = probe('get', root=str(self.root), home=home and str(home), address=handler.path)
        self.assertEqual(actual, expected)
        return actual[0]

    def test_build_checkout_without_a_runtime_catalogue(self):
        self.assertEqual(self.compare(), 200)

    def test_bad_catalogue(self):
        home = self.home / 'source'
        home.mkdir()
        self.assertEqual(self.compare(home), 400)
        for text in ['{}', '{broken', '["a",]', '{"format_version":2}', '\ufeff{}']:
            write(home / optional.CATALOGUE, text)
            self.assertEqual(self.compare(home), 400)
        write(home / optional.CATALOGUE, '{"format_version":1,"modules":{}}')
        write(home / '.harness/installed.json', '{broken')
        self.assertEqual(self.compare(home), 400)

    def test_bad_list(self):
        self.kept.parent.mkdir(parents=True)
        for bad in [b'', b'{', b'\xef\xbb\xbf{}', b'\xff', b'\xef\xbb', b'"\\u01"', b'"abc', b'"a\\q"', b'"a\nb"',
                    b'{"a":1,}', b'[1 2]', b'\n[', b'{"x":}', '{"界😀": 1,\n "k" 3}'.encode(), b'{}\n{}',
                    b' ' * 1000001, b'{"projects": [1]}', b'9' * 4301]:
            with self.subTest(data=bad[:25]):
                self.kept.write_bytes(bad)
                self.assertEqual(self.compare(ROOT), 400)
                self.assertEqual(self.kept.read_bytes(), bad)
        self.kept.unlink()
        self.kept.mkdir()
        self.assertEqual(self.compare(ROOT), 400)

    def test_cli_words(self):
        for args in [('--json',), ('--json', '--look'), ('--look', 'a', '--find', 'b'), ('--json=1',), ('--help',)]:
            self.cli(*args)

    def test_limits(self):
        self.assertEqual(probe('limits'), [panel.SECONDS, panel.Handler.timeout, panel_actions.LARGEST])


if __name__ == '__main__':
    unittest.main()
