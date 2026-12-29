"""What the panel does with a feature that an order wrote (.agents/lib/panel_decide.py, with order_left.py): it is never started by the approval of
an order; and the answer of a report, as the page gets it."""
import json
import os
import shutil
import subprocess
import time
from types import SimpleNamespace
from unittest import main, mock

from panel_decisions import DecideTest

import git_state  # noqa: E402
import optional  # noqa: E402
import order_left  # noqa: E402
import panel_decide  # noqa: E402
import panel_run  # noqa: E402


class OrderedTests(DecideTest):
    def ordered(self, result='pass', broken=False, new=True, **more):
        """The record of an order that may write and that began before the features were there. `broken`: at its end, their list cannot be read."""
        self.count = getattr(self, 'count', 0) + 1
        folder = self.shop / '.git/smff/orders/o-000000000000{}-aaaaaa'.format(self.count)
        folder.mkdir(parents=True)
        record = {'id': folder.name, 'new': new, 'feature': None, 'folder': '.', 'result': 'running', 'pid': os.getpid(), 'may': 'write',
                  'since': git_state.process_start(os.getpid()), 'from': time.strftime(git_state.MOMENT, time.gmtime()), **more}
        path = self.shop / 'feature_list.json'
        good = path.read_text()
        path.write_text('{"features": []}')
        order_left.begin(folder.parent, folder.name, self.shop, new)
        path.write_text(good[:-3] if broken else good)
        if result != 'running':
            record.update(result=result, **order_left.end(folder.parent, folder.name, self.shop))
        path.write_text(good)
        self.write('order.json', json.dumps(record), folder)
        self.data()
        return record

    def test_r17_a_feature_that_an_order_left_approved_is_not_started_until_the_person_approves_it(self):
        self.features(self.human(), folder=self.shop)
        self.assertEqual(self.look()['decision']['can'], 'start')
        [moved] = self.ordered()['moved']
        self.assertEqual(moved['id'], 'F-1')
        said = self.look()['decision']
        self.assertEqual((said['can'], said['order'], said['approval']['stands']), ('approve', 'moved', False))
        self.nothing('unapproved', 'start', project=str(self.shop), feature='F-1')
        self.approved()
        said = self.look()['decision']
        self.assertEqual((said['can'], said['order'], said['approval']['stands']), ('start', None, True))
        self.assertEqual(self.act('start', project=str(self.shop), feature='F-1')['state'], 'pass')
        self.assertEqual(self.of()['status'], 'in_progress')

    def test_r17_one_that_the_order_began_is_said(self):
        self.features(self.entry(status='in_progress'), folder=self.shop)
        self.ordered()
        said = self.look()['decision']
        self.assertEqual((said['can'], said['order']), (None, 'moved'))

    def test_r17_one_that_stopped_where_it_was_told_waits_as_any_other(self):
        self.ordered()
        said = self.look()['decision']
        self.assertEqual((said['can'], said['order']), ('approve', None))
        self.approved()
        self.assertEqual(self.look()['decision']['can'], 'start')

    def test_r17_while_the_order_works_there_nothing_is_approved_nor_started(self):
        said = self.look()
        self.ordered('running')
        self.assertEqual(self.look()['decision']['order'], 'order')
        self.nothing('order', **self.given(said))
        self.features(self.human(), folder=self.shop)
        self.nothing('order', 'start', project=str(self.shop), feature='F-1')

    def test_r17_a_list_that_an_order_broke_and_somebody_repaired_starts_nothing(self):
        self.features(self.human(), folder=self.shop)
        self.assertIsNone(self.ordered(broken=True)['moved'])
        said = self.look()['decision']
        self.assertEqual((said['can'], said['order'], said['approval']['stands']), ('approve', 'moved', False))
        self.nothing('unapproved', 'start', project=str(self.shop), feature='F-1')
        self.approved()
        self.assertEqual(self.look()['decision']['can'], 'start')

    def test_r17_neither_fewer_records_nor_a_later_order_takes_the_warning_away(self):
        self.features(self.human(), folder=self.shop)
        shutil.rmtree(self.shop / '.git/smff/orders' / self.ordered()['id'])
        self.assertEqual(self.look()['decision']['can'], 'approve')
        self.features(self.human(evidence_ref='another'), folder=self.shop)
        self.ordered(new=False)
        self.assertEqual((self.look()['decision']['can'], self.look()['decision']['order']), ('approve', 'moved'))

    def test_r17_the_approval_of_the_person_counts_though_it_is_the_same_to_the_letter(self):
        path = self.shop / '.agents/schemas/modules.json'
        said = json.loads(path.read_text())
        del said['modules']['orders']['listeners']
        path.write_text(json.dumps(said))  # its own SMFF is of before the orders heard an approval
        self.approved()
        given = self.of()['spec_approval']
        self.ordered()
        self.assertEqual(self.look()['decision']['order'], 'moved')
        self.approved()
        self.assertEqual((self.of()['spec_approval'], self.look()['decision']['can']), (given, 'start'))
        self.ordered(new=False)
        self.assertEqual(self.look()['decision']['can'], 'start', 'the person gave it, and no order')

    def test_r17_only_the_approval_that_the_person_gave_here_is_noted(self):
        self.features(self.human(), folder=self.shop)
        self.ordered()
        known = SimpleNamespace(projects=SimpleNamespace(known={str(self.shop): (None, {'log': str(self.shop / '.git/smff')})}))
        given = {'project': str(self.shop), 'folder': str(self.shop), 'id': 'F-1'}
        panel_decide.Decisions._trust(known, dict(given, evidence='another'))
        self.assertEqual(self.look()['decision']['order'], 'moved', 'an order wrote it after the one of the person')
        panel_decide.Decisions._trust(known, dict(given, evidence='here'))
        self.assertIsNone(self.look()['decision']['order'])

    def test_r17_a_ledger_of_another_shape_neither_stops_the_page_nor_the_person(self):
        self.features(self.human(), folder=self.shop)
        self.ordered()
        path = self.shop / '.git/smff/orders/.approvals'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), open={'x': {}})))
        self.assertEqual((self.look()['decision']['can'], self.look()['decision']['order']), ('approve', 'moved'))
        self.approved()
        self.assertEqual(self.act('start', project=str(self.shop), feature='F-1')['state'], 'pass')

    def test_r17_so_does_one_of_a_terminal(self):
        self.features(self.human(), folder=self.shop)
        self.ordered()
        env = {name: value for name, value in os.environ.items() if name != 'SMFF_ORDER'}
        subprocess.run([str(self.shop / '.agents/bootstrap.sh'), 'workflow-approve', '--feature-id', 'F-1', '--reviewer', 'Ana', '--evidence-ref', 'here'],
                       cwd=str(self.shop), env=env, check=True, capture_output=True, timeout=60)
        self.assertEqual((self.look()['decision']['can'], self.look()['decision']['order']), ('start', None))

    def test_r20_without_the_module_of_the_orders_it_is_as_before(self):
        self.features(self.human(), folder=self.shop)
        self.ordered()
        report = optional.report
        with mock.patch.object(optional, 'report', lambda module, name: None if module == 'orders' else report(module, name)):
            said = self.look()['decision']
        self.assertEqual((said['can'], said['order']), ('start', None))


if __name__ == '__main__':
    main()
