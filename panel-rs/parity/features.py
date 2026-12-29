"""Socket-free comparisons of project reads and the public JSON that uses them."""
import json
import unittest
from zlib import crc32

from reads import Fixture, panel_read, probe
import approval
import panel_model
import panel_swarm
from test_panel_swarm import NOON, item, raw, started


class ActivityTests(Fixture):
    def test_architect_needs_a_pending_feature(self):
        for status in ('pending', 'spec_ready', 'in_progress'):
            project = raw(events=[started(NOON, 'a', kind='architect-qa', feature='F-1')], features=[item('F-1', status)])
            expected = panel_swarm.swarm(project, now=NOON)
            self.assertEqual(probe('swarm', raw=project, now=NOON), expected)

    def test_action_history(self):
        log = self.root / '.git/smff'
        log.mkdir()
        entries = [dict(action='begin', result='pass', seconds=1.5, feature='F-1', output='private'),
                   dict(action='test', result='fail', seconds=0), dict(action='invalid word', result='lost', seconds=-1),
                   dict(event='not known')]
        lines = [dict(dict(v=1, at=f'2025-12-21T12:00:0{i}Z', event='action finished', agent='panel'), **one)
                 for i, one in enumerate(entries)]
        (log / 'activity.jsonl').write_text(''.join(json.dumps(one) + '\n' for one in lines))
        root = str(self.root)
        raw = panel_read.read(root)
        timeline = panel_model.timeline(raw)
        self.assertEqual(len(timeline), 3)
        self.assertNotIn('private', json.dumps(timeline))
        answers = probe('answers', root=root, home=None, paths=['/data', '/line'])
        [project] = json.loads(answers['/data'])['projects']
        self.assertEqual(project['skipped']['events'], 1)
        self.assertEqual(answers['/line'], json.dumps({'projects': [dict(root=root, timeline=timeline)]}))
        self.assertEqual(project['past'], crc32(json.dumps(timeline).encode()))


class ApprovalTests(Fixture):
    def setUp(self):
        super().setUp()
        self.spec = self.root / 'specs/F-1-small'
        self.spec.mkdir(parents=True)
        self.tasks = b'- [ ] One\r\n  + [] Two\n\t11) [x] Three\n* [ ](link)\n[ ] Four\n1. [?] Five\n'
        for name, content in [('requirements', b'R1\r\n'), ('design', b'Design\xff'), ('tasks', self.tasks)]:
            (self.spec / (name + '.md')).write_bytes(content)
        self.record = dict(reviewer='owner', spec_digest=approval.digest_from_spec_dir(self.spec),
                           task_digest=approval.task_structure_digest(self.tasks))

    def compare(self, stale, status='spec_ready'):
        feature = dict(id='F-1', name='small', status=status, spec_approval=self.record)
        (self.root / 'feature_list.json').write_text(json.dumps(dict(features=[feature])))
        root = str(self.root)
        raw = panel_read.read(root)
        self.assertEqual(raw['features'][0]['approval'].get('stale'), stale)
        data = probe('answers', root=root, home=None, paths=['/data'])
        [project] = json.loads(data['/data'])['projects']
        self.assertEqual(project['features'], raw['features'])
        self.assertEqual(project['waiting'], panel_model.waiting(raw))
        self.assertEqual(probe('waiting', raw=raw), project['waiting'])

    def test_digest_and_task_structure(self):
        self.compare(None)
        for name in ('requirements', 'design', 'tasks'):
            file = self.spec / (name + '.md')
            old = file.read_bytes()
            file.write_bytes(old + b'\n')
            self.compare(True)
            file.write_bytes(old)
        tasks = self.spec / 'tasks.md'
        tasks.write_bytes(b'- [x] One\r\n  + [X] Two\n\t11) [ ] Three\n* [ ](link)\n[] Four\n1. [!] Five\n')
        self.compare(None)
        tasks.write_bytes(self.tasks.replace(b'[ ](link)', b'[x](link)'))
        self.compare(True)
        self.compare(None, status='in_progress')

    def test_missing_unsafe_or_unapproved(self):
        for field in ('reviewer', 'spec_digest', 'task_digest'):
            saved = self.record.pop(field)
            self.compare(True)
            self.record[field] = saved
        design = self.spec / 'design.md'
        outside = self.home / 'design'
        design.rename(outside)
        self.compare(True)
        design.symlink_to(outside)
        self.compare(True)
        self.spec.rename(self.root / 'away')
        self.compare(None)  # Python checks only when a spec directory was selected.


if __name__ == '__main__':
    unittest.main()
