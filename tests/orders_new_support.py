"""A project with a list of features, for the tests of what an order does to it."""
import json

from orders_support import OrdersTest

import order_left  # noqa: E402

APPROVAL = {'spec_digest': 'a', 'task_digest': 'b', 'reviewer': 'Ana', 'evidence_ref': 'panel', 'assurance': 'declared-unmanaged-no-roles'}
# What the invented CLI does to the list of features before it answers.
CHANGES = '''said = json.load(open('feature_list.json')); by = {{one['id']: one for one in said['features']}}
{}
json.dump(said, open('feature_list.json', 'w')); begun(); say()'''
ADDS = "said['features'].append({'id': 'F-2', 'name': 'csv', 'status': 'spec_ready', 'sdd': True})"


class NewTest(OrdersTest):
    def setUp(self):
        super().setUp()
        self.write('.agents/agentic.json', '{"version": 1}')
        self.list({'id': 'F-1', 'name': 'store', 'status': 'spec_ready', 'sdd': True})
        self.does(CHANGES.format(ADDS))

    def list(self, *features):
        self.write('feature_list.json', json.dumps({'features': list(features)}))

    def features(self):
        return {one['id']: one for one in json.loads((self.shop / 'feature_list.json').read_text())['features']}

    def left(self, number='F-2', folder=None):
        return order_left.left(self.shop / '.git', str(folder or self.shop), self.features()[number])

    def manifest(self, **said):
        self.write('.agents/agentic.json', json.dumps(dict({'version': 1}, **said)))

    def approves(self, number, **more):
        """A person approves in a terminal, from a copy of SMFF that notes nothing."""
        said = self.features()
        said[number]['spec_approval'] = dict(APPROVAL, evidence_ref='panel, 2026-12-24: read to the end', **more)
        self.list(*said.values())

    def ends(self, change, *more, **given):
        self.does(CHANGES.format(change))
        return self.order(*(more or ['--new-feature']), **given)
