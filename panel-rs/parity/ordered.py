"""Compare the order additions to /agents and /data with the installed Python Part."""
import json
import shlex
import sys
import time
import unittest

from order_views import View, when, write
import order_left
import panel_documents
import panel_files
import panel_model
import panel_swarm


class Joined(View):
    def approval(self, pending=0):
        order = self.record(1, moved=[dict(id='F-1')])
        entry = dict(id='F-1', name='small', status='spec_ready', spec_approval=dict(reviewer='Ana'))
        others = [dict(id=f'P-{i}', name=f'p{i}', status='pending') for i in range(pending)]
        write(self.root / 'feature_list.json', dict(features=others + [entry]))
        mark = order_left._mark(entry['spec_approval'])
        return write(order.parent / '.approvals', dict(open={}, left={'F-1': [mark]}, person={}))

    def test_failed_ledger_never_leaves_a_standing_approval(self):
        ledger = self.approval(1)
        (self.bin / 'python3').unlink()
        self.program('python3', '''case "$5" in
  *order_left*)
    if test -f "$HOME/fail"; then exit 1; fi
    if test -f "$HOME/empty"; then echo '[]'; exit 0; fi
    if test -f "$HOME/slow"; then exec sleep 30; fi ;;
esac
exec ''' + shlex.quote(sys.executable) + ' "$@"')
        for mode in ('fail', 'empty', 'slow'):
            with self.subTest(mode=mode):
                (self.home / mode).touch()
                [data] = self.ask('/data')['projects']
                (self.home / mode).unlink()
                self.assertTrue(data['features'][-1]['approval'].get('stale'))
                self.assertEqual([(w['feature'], w['kind']) for w in data['waiting']], [('F-1', 'moved')])
                problems = [p for p in data['problems'] if p['code'] == 'orders']
                self.assertEqual(len(problems), 1)
                if mode == 'slow':
                    self.assertIn('seconds', problems[0]['why'])
        write(ledger, dict(open={}, left={}, person={}))
        [retry] = self.ask('/data')['projects']
        self.assertNotIn('stale', retry['features'][-1]['approval'])
        self.assertFalse(retry['waiting'])

    def test_large_ledger_only_checks_candidates_once(self):
        ledger = self.approval(4900)
        write(ledger, dict(json.loads(ledger.read_text()), padding='x' * 200_000))
        side = self.home / 'side'
        self.git('worktree', 'add', '-q', '--orphan', '-b', 'side', str(side))
        write(side / 'feature_list.json', dict(features=[dict(id='F-2', name='other', status='in_progress')]))
        # Observe the actual file reads in the isolated interpreter.
        (self.bin / 'python3').unlink()
        watch = """import os, sys
def watch(event, args):
    if event == 'open' and isinstance(args[0], str) and (args[0].endswith('/.approvals') or '/progress/work/' in args[0]):
        with open(os.environ['HOME'] + '/reads', 'a') as log:
            print(os.path.basename(args[0]), file=log)
sys.addaudithook(watch)
exec(sys.argv.pop(1))"""
        self.program('python3', f'''case "$5" in
  *order_left*) shift 4; exec {shlex.quote(sys.executable)} -I -B -S -c {shlex.quote(watch)} "$@" ;;
esac
exec {shlex.quote(sys.executable)} "$@"''')
        [data] = self.ask('/data')['projects']
        self.assertEqual(len(data['features']), 4902)
        approved = next(item for item in data['features'] if item['id'] == 'F-1')
        self.assertTrue(approved['approval'].get('stale'))
        self.assertEqual([w['feature'] for w in data['waiting']], ['F-1'])
        self.assertCountEqual((self.home / 'reads').read_text().splitlines(), ['.approvals', 'small.json', 'other.json'])

    def events(self, *rows):
        lines = [dict(v=1, at=when(self.now + at), event=event, agent='claude-code',
                      **{'session': self.session, **more}) for at, event, more in rows]
        write(self.log / 'activity.jsonl', ''.join(json.dumps(one) + '\n' for one in lines))

    def agents(self, day=None):
        self.read()
        root = str(self.root)
        raw = self.part.worked(root, self.python.known[root][1])
        daily = panel_swarm.daily({root: raw}, day, self.now)[root]
        expected = dict(projects=[dict(root=root, **daily)])
        self.part.tell('/agents', {}, expected)
        [one] = self.ask('/agents', day, exact=expected)['projects']
        working = sum(bool(one['working']) for one in panel_swarm.swarm(raw, now=self.now))
        [data] = self.ask('/data')['projects']
        self.assertEqual(data['overview']['working'], working)
        return one['agents']

    def test_inferred_sessions_continuation_and_history(self):
        old = self.now - 2*86400
        first = self.record(1, 'First', **{'from': when(old), 'to': when(old+15)})
        self.record(2, 'Again', continues=first.name, result='running', pid=77, since='2025-01-01T00:00:00Z', to=None)
        self.record(3, 'Another', session='b'*12, cli='codex', result='cut', to=None)
        found = self.agents()
        self.assertTrue(any(one['working'] for one in found))
        [past] = self.agents(time.strftime('%Y-%m-%d', time.localtime(old)))
        self.assertEqual([o[1]['title'] for o in past['orders']], ['First', 'Again'])

    def test_continuation_without_the_original_turn_has_no_session_start(self):
        noon = int(time.mktime((*time.localtime(self.now-86400)[:3], 12, 0, 0, 0, 0, -1)))
        self.record(2, continues='o-0000000000001-abcdef', **{'from': when(noon), 'to': when(noon+30)})
        [one] = self.agents(time.strftime('%Y-%m-%d', time.localtime(noon)))
        self.assertFalse(one['started'])
        self.assertEqual(one['turns'], [[noon, noon+30, 'log']])

    def test_closed_order_and_later_person(self):
        # A fixed local noon keeps the turn and the later person on the same day.
        noon = int(time.mktime((*time.localtime(self.now-86400)[:3], 12, 0, 0, 0, 0, -1)))
        self.record(1, 'Finished', **{'from': when(noon-90), 'to': when(noon-59)})
        offset = noon - self.now
        self.events((offset-95, 'session started', {}), (offset-90, 'turn started', {}),
                    (offset-85, 'agent started', dict(id='worker', type='architect-qa')),
                    (offset-40, 'turn started', {}), (offset-20, 'session started', dict(session='c'*12)))
        day = time.strftime('%Y-%m-%d', time.localtime(noon))
        session, agent, person, other = self.agents(day)
        self.assertEqual((session['to'], agent['to']), (noon-59, noon-59))
        self.assertEqual(person['turns'][0][0], noon-40)
        self.assertEqual(person['orders'], session['orders'])
        self.assertEqual(other['orders'], [])

    def test_no_second_end_and_no_module(self):
        self.record(1)
        self.events((-90, 'turn started', {}), (-85, 'turn finished', {}))
        self.agents()
        self.start(self.home)
        for one in self.ask('/agents')['projects'][0]['agents']:
            self.assertNotIn('orders', one)

    def test_reports_ledger_and_person(self):
        name = '0000000001000-small.md'
        order = self.record(1, 'Question', report=name, moved=[dict(id='F-1')])
        self.record(2, continues=order.name)
        for report in (name, '0000000002000-copy.md'):
            write(self.log / 'reports' / report, '---\ntitle: Answer of Joe\norder: ' + order.name + '\n---\nHi')
        entry = dict(id='F-1', name='small', status='spec_ready', spec_approval=dict(reviewer='Ana'))
        write(self.root / 'feature_list.json', dict(features=[entry]))
        mark = order_left._mark(entry['spec_approval'])
        path = order.parent / '.approvals'
        for ledger in (dict(left={'F-1': [mark]}, person={}, open={}), '{',
                       dict(left={'F-1': [mark]}, person={'F-1': [mark]}, open={})):
            write(path, ledger)
            self.read()
            root = str(self.root)
            raw = self.python.known[root][1]
            reports = panel_documents.reports(str(self.log), panel_files.Notes())
            self.python.held = {one['id']: (one.pop('path'),) for one in reports}
            expected = dict(root=root, overview=True, features=raw['features'], waiting=panel_model.waiting(raw), reports=reports)
            self.part.tell('/data', {}, dict(projects=[expected]))
            [data] = self.ask('/data')['projects']
            for key in ('features', 'waiting', 'reports'):
                self.assertEqual(json.dumps(data[key]), json.dumps(expected[key]))
            self.assertEqual([r['own'] for r in data['reports']], [False, True])
            self.assertTrue(all(r['answered'] for r in data['reports']))
            self.assertNotIn('own', self.ask('/report', reports[0]['id']))
            self.assertEqual(bool(data['waiting']), not (isinstance(ledger, dict) and ledger['person']))


if __name__ == '__main__':
    unittest.main()
