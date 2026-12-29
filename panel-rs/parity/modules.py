"""Compare complete /modules documents with panel_modules, without a socket."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from reads import Fixture, ROOT, probe
import inventory
import optional
import panel_list
import panel_modules


class Modules(Fixture):
    def setUp(self):
        super().setUp()
        self.manifest = self.root / optional.MANIFEST
        self.record = self.root / inventory.INVENTORY
        self.manifest.parent.mkdir(parents=True)
        self.record.parent.mkdir(parents=True)
        self.manifest.write_text('{}')
        self.record.write_text('{"files": {}}')

    def compare(self, home=ROOT):
        with patch.object(optional, 'ROOT', home):
            expected = dict(panel_modules.drawn(), projects=[
                dict(root=root, has=panel_modules.present(root), needs=panel_modules.needed(root), can=panel_modules.can(root))
                for root in panel_list.projects(str(self.root))])
        got = probe('answers', root=str(self.root), home=str(home), paths=['/modules'])['/modules']
        self.assertEqual(json.loads(got)['projects'], expected['projects'])
        self.assertEqual(got, json.dumps(expected))
        return expected['projects'][0]

    def test_selectors_settings_and_limit(self):
        checks = [dict(id='unit\u202e', command=['{owners:cargo}', '{affected:cargo}', '{owners:cargo}']),
                  dict(id='界' * 81, command=['{affected:cargo}']), {}, 3, dict(command=['{owners:cargo}'])]
        checks += [dict(id=str(n), command=['{affected:cargo}'] * 20) for n in range(8000)]
        self.manifest.write_text(json.dumps(dict(context_digest={}, activity={'enabled': False}, telemetry={'posthog': {}},
                                                 checks={'test_reports': True}, quality_checks=checks, team_policy={'x': None})))
        needs = self.compare()['needs']
        self.assertEqual(needs['pace']['more'], 7999)
        self.assertEqual(needs['insight']['by'], ['telemetry', 'context_digest.enabled', 'checks.test_reports'])

    def test_check_names(self):
        names = [None, False, {'x': ['a', True]}, ['xy'], 12, float('inf')]
        checks = [dict(id=name, command=['{owners:cargo}']) for name in names]
        self.manifest.write_text(json.dumps(dict(quality_checks=checks)))
        self.compare()

    def test_selection_dependencies(self):
        for selected in (['create'], ['measures'], ['unknown'], ['team', 'team'], [False], None, 'team', [], ['panel', 'measures']):
            with self.subTest(selected=selected):
                self.manifest.write_text(json.dumps(dict(modules=selected, activity={}, verification=True)))
                self.compare()

    def test_put_take_part(self):
        paths = optional.catalogue()['factory']['paths']
        for path in paths:
            (self.root / path).parent.mkdir(exist_ok=True, parents=True)
            (self.root / path).touch()
        self.assertNotIn('factory', self.compare()['can']['put'])
        (self.root / paths[0]).unlink()
        self.assertIn('factory', self.compare()['can']['put'])
        self.record.write_text(json.dumps(dict(files={paths[0]: {}, '.agents/panel/index.html': {}})))
        self.assertEqual(self.compare()['can']['part'], ['factory'])
        self.manifest.write_text('{"modules":[]}')
        self.assertEqual(self.compare()['can']['take'], ['factory'])
        self.record.write_text(json.dumps(dict(files='prefix ' + paths[0])))
        self.assertEqual(self.compare()['can']['take'], ['factory'])
        self.record.write_text('{"files":[]}')
        self.assertEqual(self.compare()['can']['take'], [])

    def test_damaged_and_absent(self):
        listed = Path(panel_list.path())
        listed.parent.mkdir(parents=True)
        listed.write_text(json.dumps(dict(version=1, projects=['~/missing', '~/shop'])))
        outside = self.home / 'outside'
        outside.write_text('{"files": {}, "activity": {}}')
        for path in (self.record, self.manifest):
            before = path.read_bytes()
            for content in ('{bad', '[]', '{"files":null}', None, 'pipe', 'link'):
                with self.subTest(path=path, content=content):
                    path.unlink(missing_ok=True)
                    if content == 'pipe':
                        os.mkfifo(path)
                    elif content == 'link':
                        path.symlink_to(outside)
                    elif content:
                        path.write_text(content)
                    self.compare()
            path.unlink()
            path.write_bytes(before)

    def test_another_catalogue(self):
        source = self.home / 'source'
        catalogue = source / optional.CATALOGUE
        catalogue.parent.mkdir(parents=True)
        catalogue.write_text(json.dumps(dict(format_version=1, on_by_default=['x.y.z'], modules={
            'addon': dict(settings=['x.y.z'], purpose='test', commands=[], paths=['lib/'], needs=['base']),
            'base': dict(settings=[], purpose='test', commands=[], paths=['base'])})))
        self.manifest.write_text('{"x":{"y":{}}, "modules":["addon"]}')
        (self.root / 'lib').mkdir()
        self.assertIsNone(self.compare(source)['can'])
        (self.root / 'lib/file').touch()
        self.manifest.write_text('{"modules":["base","addon"]}')
        self.compare(source)


if __name__ == '__main__':
    unittest.main()
