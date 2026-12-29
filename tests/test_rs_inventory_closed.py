"""FEAT-023, R3. What may not be looked at is an error, never "not installed" nor "nothing left"."""
import sys
import unittest

from rs_probe import ROOT, Raised, ask, same
from test_rs_inventory import Project, document, entry

import inventory
import pending


class Closed(Project):
    def closed(self, folder, *functions, mode=0):
        place = self.root / folder
        place.chmod(mode)
        self.addCleanup(place.chmod, 0o700)
        for name in functions:
            with self.subTest(folder=folder, name=name):
                module = pending if name in ('pending', 'is_new', 'left') else inventory
                told = dict(root=self.root, framework=ROOT)
                with self.assertRaisesRegex(Raised, 'Permission denied'):
                    ask(module.__name__ + '.' + name, **told)
                if sys.version_info < (3, 14) and (folder, name) != ('.', 'pending'):  # later ones hide it, and that one is another place
                    same(self, lambda: getattr(module, name)(self.root), module.__name__ + '.' + name, **told)

    def test_r3_a_newer_inventory_that_cannot_be_read(self):
        self.write(inventory.INVENTORY, document(framework_version='99.0.0'))
        self.closed('.harness', 'load', 'status', 'is_new', 'left')

    def test_r3_a_manifest_that_cannot_be_read(self):
        self.write('.agents/agentic.json', {'version': 9})
        self.closed('.agents', 'check_manifest')

    def test_r3_the_project(self):
        self.write('PROJECT.md', 'x')
        self.closed('.', 'check_manifest', 'load', 'status', 'is_new', 'left', 'pending')

    def test_r3_an_owned_file(self):
        self.write('docs/a', 'x')
        for digest in ('a' * 64, None):
            self.write(inventory.INVENTORY, document(files={'docs/a': entry(digest)}))
            self.closed('docs', 'status')
            (self.root / 'docs').chmod(0o700)

    def test_r3_steering_that_is_listed_but_not_searched(self):
        self.write('PROJECT.md', 'x')
        self.write(inventory.INVENTORY, document(files={pending.BRIEF: entry()}))
        self.write('steering/a.md', '<!-- smff:write x -->')
        self.closed('steering', 'pending', 'left', mode=0o600)

    def test_r3_search_without_listing(self):
        file = self.write('hidden/x', 'x')
        self.addCleanup(file.parent.chmod, 0o700)
        file.parent.chmod(0o311)
        with self.assertRaisesRegex(Raised, 'Permission denied'):  # the Python leaves it out (R4 of FEAT-024)
            ask('inventory.payload', root=self.root, framework=ROOT)
        same(self, lambda: inventory.digest(file), 'inventory.digest', path=file)


if __name__ == '__main__':
    unittest.main()
