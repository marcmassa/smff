"""A project where reports are left, for the tests of .agents/lib/reports.py."""
import os
from unittest import mock

from panel_support import PanelTest

import reports  # noqa: E402


class ReportTest(PanelTest):
    def setUp(self):
        super().setUp()
        agent = mock.patch.dict(os.environ, {'HARNESS_AGENT': 'tester'})
        agent.start()
        self.addCleanup(agent.stop)
        self.start()
        self.folder = self.project / '.git/smff/reports'

    def text(self, said='# Done\n\nIt works.\n'):
        return self.write('report.md', said, self.root)

    def keep(self, said='# Done\n\nIt works.\n', root=None, **head):
        return reports.keep(root or self.project, self.text(said), **head)

    def refused(self, why, said, **head):
        with self.assertRaisesRegex(ValueError, why):
            self.keep(said, **head)
        self.assertEqual(self.kept(), [])

    def kept(self):
        return sorted(path.name for path in self.folder.iterdir()) if self.folder.exists() else []
