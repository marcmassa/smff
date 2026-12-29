"""The active and previous hook generations, on the same project in both panels."""
import json
import os
import unittest

from queries import query
from reads import Fixture, probe
import panel_hooks
import panel_open


class Recording(Fixture):
    def setUp(self):
        super().setUp()
        self.manifest = dict(target_clis=['codex', 'claude-code', 'cursor'])
        self.put('.agents/agentic.json', json.dumps(self.manifest))
        self.bootstrap = self.put('.agents/bootstrap.sh', 'run_program on-agent')
        self.bootstrap.chmod(0o700)
        self.store = self.home / 'store'
        self.store.mkdir(mode=0o700)
        os.environ['SMFF_PROGRAMS'] = str(self.store)
        self.put('rs/smff/Cargo.toml', '')
        self.put('.agents/program/source', 'a' * 64 + '\n')
        self.catalogue()

    def put(self, name, data):
        file = self.root / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(data)
        return file

    def catalogue(self, old=False):
        listener = '.agents/lib/activity.py'
        self.put(listener, '')
        paths = [listener]
        modules = dict(insight=dict(paths=paths, listeners=[listener]))
        if old:
            paths.append('.agents/lib/agent_events.py')
            self.put(paths[-1], '')
        else:
            modules['program'] = dict(paths=[])
        self.put('.agents/schemas/modules.json', json.dumps(dict(format_version=1, modules=modules)))

    def check(self, reason):
        root = str(self.root)
        expected = panel_hooks.clis(root, self.manifest, [])
        self.assertEqual(expected[0]['reason'], reason)
        self.assertEqual(probe('read', root=root)['clis'], expected)
        self.assertEqual(query(root, 'open', '1'), panel_open.open_in(root))

    def test_program_and_unreadable_inputs(self):
        self.check('program')
        self.bootstrap.chmod(0o600)
        self.check('unreadable')
        self.bootstrap.chmod(0o700)
        file = self.put('.harness/installed.json', '')
        file.unlink()
        os.mkfifo(file)
        self.check('unreadable')

    def test_old_insight_without_a_program_module(self):
        self.catalogue(old=True)
        self.check('not-rendered')
        self.bootstrap.chmod(0o600)
        self.check('unreadable')
        self.bootstrap.chmod(0o700)
        (self.root / '.agents/lib/activity.py').unlink()
        self.check('insight')

    def test_tools_of_a_project_are_not_probes(self):
        marker = self.home / 'ran'
        other = self.home / 'other'
        other.mkdir()
        config = self.home / 'config/smff'
        config.mkdir(parents=True)
        (config / 'panel.json').write_text(json.dumps(dict(version=1, projects=[str(self.root), str(other)])))
        links = self.home / 'links'
        links.mkdir()
        tool = other / 'tool'
        tool.write_text('#!/bin/sh\n: > "$HOME/ran"\nexit 1\n')
        tool.chmod(0o700)
        (links / 'sha256sum').symlink_to(tool)
        os.environ['PATH'] = str(links) + os.pathsep + os.environ['PATH']
        self.assertEqual(probe('read', root=str(self.root))['clis'][0]['reason'], 'program')
        self.assertFalse(marker.exists())

        # A wrapper outside both projects must get the same filtered PATH.
        (links / 'sha256sum').unlink()
        (other / 'probe-sha').symlink_to(tool)
        wrapper = links / 'sha256sum'
        wrapper.write_text('#!/bin/sh\nexec probe-sha\n')
        wrapper.chmod(0o700)
        os.environ['PATH'] = str(other) + os.pathsep + os.environ['PATH']
        self.assertEqual(probe('read', root=str(self.root))['clis'][0]['reason'], 'program')
        self.assertFalse(marker.exists())


if __name__ == '__main__':
    unittest.main()
