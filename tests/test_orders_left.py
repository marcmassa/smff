"""What the orders did to the approvals of a project (.agents/lib/order_left.py), until the person approves again."""
import fcntl
import json
import shutil
import subprocess
import sys
import threading
from unittest import main

from orders_new_support import ADDS, APPROVAL, CHANGES, NewTest
from orders_support import LIB

import order_left  # noqa: E402


class MovedTests(NewTest):
    def test_r17_one_that_stops_at_spec_ready_names_its_feature_and_nothing_else(self):
        done = self.order('--new-feature')
        self.assertEqual((done['feature'], done['added'], done['moved']), ('F-2', ['F-2'], []))
        self.assertIsNone(self.left())
        self.assertIsNone(self.left('F-1'))

    def test_r17_a_feature_that_the_order_left_approved_is_said_until_the_person_approves_it(self):
        done = self.ends(ADDS + "; said['features'][-1]['spec_approval'] = {!r}".format(APPROVAL))
        [moved] = done['moved']
        self.assertEqual((moved['id'], moved['status'], bool(moved['approval'])), ('F-2', 'spec_ready', True))
        self.assertEqual((self.left(), self.left('F-1')), ('moved', None))
        said = self.features()
        said['F-2']['status'] = 'in_progress'
        self.list(*said.values())
        self.assertEqual(self.left(), 'moved', 'also when somebody began it')
        said['F-2']['spec_approval'] = dict(APPROVAL, evidence_ref='panel, 2026-12-24: read to the end')
        self.list(*said.values())
        self.assertIsNone(self.left())

    def test_r17_a_state_after_spec_ready_is_said_without_an_approval_too(self):
        for state in ('in_progress', 'done', 'blocked'):
            self.list()
            done = self.ends(ADDS + "; said['features'][-1]['status'] = {!r}".format(state))
            self.assertEqual(done['moved'], [{'id': 'F-2', 'status': state, 'approval': None, 'folder': str(self.shop)}])
            self.assertEqual(self.left(), 'moved')
        self.list({'id': 'F-2', 'name': 'csv', 'status': 'spec_ready'})
        self.assertIsNone(self.left(), 'the person moved it back')

    def test_r17_the_approval_of_another_feature_is_said_too_and_one_that_was_there_is_not(self):
        self.list({'id': 'F-1', 'name': 'store', 'status': 'spec_ready'}, {'id': 'F-0', 'name': 'old', 'status': 'in_progress', 'spec_approval': APPROVAL})
        done = self.ends(ADDS + "; by['F-1']['spec_approval'] = {'reviewer': 'Ana'}; by['F-0']['status'] = 'done'")
        self.assertEqual([one['id'] for one in done['moved']], ['F-1'])
        self.assertEqual((self.left('F-1'), self.left('F-0')), ('moved', None))

    def test_r17_with_a_team_policy_the_approval_is_in_the_record_of_the_work(self):
        self.manifest(team_policy={'required': True})
        self.ends(ADDS + "; os.makedirs('progress/work'); json.dump({'approval': {'reviewer': 'Ana'}}, open('progress/work/csv.json', 'w'))")
        self.assertEqual(self.left(), 'moved')

    def test_r17_a_continued_one_is_looked_at_again_and_the_first_is_not_forgotten(self):
        first = self.ends(ADDS + "; said['features'][-1]['spec_approval'] = {'reviewer': 'x'}")
        again = self.ends('', '--resume=' + first['id'])
        self.assertEqual((again['moved'], self.left()), ([], 'moved'))

    def test_r17_while_it_works_the_person_is_told_and_one_that_was_cut_is_compared_as_it_is(self):
        self.does(CHANGES.format(ADDS).replace('say()', 'time.sleep(60)'))
        process, order = self.start('--new-feature')
        self.assertEqual((order['moved'], self.left()), (None, 'order'))
        self.command('git', 'worktree', 'add', '-q', '-b', 'side', str(self.root / 'side'), cwd=self.shop)
        self.assertIsNone(self.left(folder=self.root / 'side'), 'it works in another folder')
        ledger, record = (self.place() / '.approvals').read_text(), dict(self.record(order['id']), pid=2 ** 22 + 1)
        process.terminate()
        process.wait(20)
        (self.place() / '.approvals').write_text(ledger)  # as when nobody could write its end
        (self.place(order['id']) / 'order.json').write_text(json.dumps(record))
        self.assertIsNone(self.left())
        said = self.features()
        said['F-2']['spec_approval'] = APPROVAL
        self.list(*said.values())
        self.assertEqual(self.left(), 'moved')
        self.does('say()')
        self.order()
        self.assertEqual(self.left(), 'moved', 'the next order keeps what that one left')

    def test_r17_one_that_was_stopped_is_looked_at_too_and_one_whose_list_is_broken_says_that_it_is_not_known(self):
        self.does(CHANGES.format(ADDS + "; said['features'][-1]['status'] = 'done'").replace('say()', 'time.sleep(60)'))
        process, order = self.start('--new-feature')
        process.terminate()
        process.wait(20)
        done = self.record(order['id'])
        self.assertEqual((done['result'], [one['id'] for one in done['moved']]), ('stopped', ['F-2']))
        self.does("open('feature_list.json', 'w').write('{'); say()")
        done = self.order('--new-feature')
        self.assertEqual((done['result'], done['added'], done['moved'], done['spec']['why']), ('pass', None, None, 'list'))

    def test_r17_when_who_follows_it_is_killed_the_other_process_looks_at_it(self):
        self.does(CHANGES.format(ADDS + "; said['features'][-1]['status'] = 'done'").replace('say()', 'time.sleep(60)'))
        process, order = self.start('--new-feature')
        process.kill()
        done = self.ended(order['id'])
        self.assertEqual((done['result'], [one['id'] for one in done['moved']]), ('cut', ['F-2']))

    def test_r17_a_list_that_the_order_broke_is_not_a_list_where_nothing_happened(self):
        for again in (False, True):
            self.list({'id': 'F-1', 'name': 'store', 'status': 'spec_ready', 'sdd': True})
            good = json.dumps({'features': [{'id': 'F-1', 'name': 'store', 'status': 'spec_ready', 'sdd': True, 'spec_approval': APPROVAL}]})
            self.does("open('feature_list.json', 'w').write({!r}); say()".format(good[:-1] + ',}'))
            done = self.order() if again else self.order('--new-feature')
            self.assertEqual((done['added'], done['moved']), (None, None))
            self.write('feature_list.json', good)
            self.assertEqual(self.left('F-1'), 'moved', 'somebody repaired it')
            order_left.trust(self.shop / '.git', str(self.shop), self.features()['F-1'])
            self.assertIsNone(self.left('F-1'))
            shutil.rmtree(self.place())

    def test_r17_what_an_order_left_is_not_forgotten_with_its_record_nor_by_the_orders_after_it(self):
        done = self.ends("by['F-1']['spec_approval'] = {!r}".format(APPROVAL))
        shutil.rmtree(self.place(done['id']))
        self.assertEqual(self.left('F-1'), 'moved', 'its record went with the old ones')
        self.does("open('kept.txt', 'a').write('x'); say()")
        self.order()
        self.assertEqual(self.left('F-1'), 'moved')
        for change in ("by['F-1']['spec_approval']['reviewer'] = 'Eva'", "by['F-1']['spec_approval'] = {!r}".format(APPROVAL)):
            self.ends(change, '--may=write')
            self.assertEqual(self.left('F-1'), 'moved', 'any order that may write is looked at')
        self.ends("by['F-1']['spec_approval']['reviewer'] = 'Ivo'", '--may=write')
        self.list(dict(self.features()['F-1'], spec_approval=APPROVAL))
        self.assertEqual(self.left('F-1'), 'moved', 'each one that was left, also when an older one comes back')
        self.approves('F-1')
        self.assertIsNone(self.left('F-1'))

    def test_r17_the_orders_that_only_read_or_build_what_the_person_approved_leave_nothing(self):
        self.list({'id': 'F-1', 'name': 'store', 'status': 'spec_ready', 'sdd': True, 'spec_approval': APPROVAL})
        done = self.ends("by['F-1']['status'] = 'in_progress'", '--feature=F-1')
        self.assertEqual((done['moved'], done['spec'], self.left('F-1')), ([], None, None))
        self.order(may='read')
        self.assertIsNone(self.left('F-1'))
        self.list({'id': 'F-1', 'name': 'store', 'status': 'pending', 'sdd': False})
        self.ends("by['F-1']['status'] = 'in_progress'", '--feature=F-1')
        self.assertIsNone(self.left('F-1'), 'it needs no approval')

    def test_r17_more_than_fifty_are_all_in_the_record_and_the_terminal_says_how_many(self):
        many = "; [said['features'].append({'id': 'G-%d' % n, 'name': 'g%d' % n, 'status': 'done', 'sdd': True}) for n in range(70)]"
        self.does(CHANGES.format('pass' + many))
        code, said, errors = self.plain('--new-feature')
        [folder] = [one for one in self.place().iterdir() if one.is_dir()]
        self.assertEqual(len(self.record(folder.name)['moved']), 70)
        self.assertEqual((code, (said + errors).count('Do not start it')), (0, 50))
        self.assertIn('and 20 more', said + errors)
        self.assertEqual(self.left('G-69'), 'moved')

    def test_r17_the_approval_that_counts_is_the_one_that_the_policy_of_the_project_names(self):
        work = "; os.makedirs('progress/work', exist_ok=True); json.dump({'approval': {'reviewer': 'x'}}, open('progress/work/store.json', 'w'))"
        for policy, change, said in ((False, "by['F-1']['spec_approval'] = {'reviewer': 'x'}", 'moved'), (False, 'pass' + work, None),
                                     (True, 'pass' + work, 'moved'), (True, "by['F-1']['spec_approval'] = {'reviewer': 'x'}", None)):
            shutil.rmtree(self.place(), ignore_errors=True)
            shutil.rmtree(self.shop / 'progress', ignore_errors=True)
            self.manifest(**({'team_policy': {'required': True}} if policy else {}))
            self.list({'id': 'F-1', 'name': 'store', 'status': 'spec_ready', 'sdd': True})
            self.ends(change, '--may=write')
            self.assertEqual(self.left('F-1'), said, (policy, change))
            if said is None:  # whichever the policy names later
                self.manifest(**({} if policy else {'team_policy': {'required': True}}))
                self.assertEqual(self.left('F-1'), 'moved')

    def test_r17_a_ledger_that_cannot_be_read_trusts_only_what_the_person_gives_after(self):
        self.list({'id': 'F-1', 'name': 'store', 'status': 'spec_ready', 'sdd': True, 'spec_approval': APPROVAL})
        self.order()
        self.assertIsNone(self.left('F-1'))
        (self.place() / '.approvals').write_text('{')
        self.assertEqual(self.left('F-1'), 'moved')
        order_left.trust(self.shop / '.git', str(self.shop), self.features()['F-1'])
        self.assertIsNone(self.left('F-1'))
        self.order()
        self.assertIsNone(self.left('F-1'))

    def test_r17_a_list_that_was_broken_before_and_the_order_repairs_has_no_approval_of_before(self):
        self.write('feature_list.json', '{')
        self.does("json.dump({{'features': [{{'id': 'F-1', 'name': 'store', 'status': 'spec_ready', 'spec_approval': {!r}}}]}}, open('feature_list.json', 'w')); say()".format(
            APPROVAL))
        done = self.order()
        self.assertEqual((done['added'], [one['id'] for one in done['moved']], self.left('F-1')), ([], ['F-1'], 'moved'))

    def test_r17_what_it_approves_in_a_copy_inside_its_folder_is_seen_too(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'list')
        side, late = self.shop / '.worktrees/side', self.shop / '.worktrees/late'
        self.git('worktree', 'add', '-q', '-b', 'side', str(side))
        forge = "p = {!r}; other = json.load(open(p)); other['features'][0]['spec_approval'] = {!r}; json.dump(other, open(p, 'w'))"
        there = lambda folder: json.loads((folder / 'feature_list.json').read_text())['features'][0]  # noqa: E731
        for words in (['--may=write'], ['--new-feature']):
            self.git('checkout', '-q', '--', '.', cwd=side)
            shutil.rmtree(self.place(), ignore_errors=True)
            done = self.ends(forge.format(str(side / 'feature_list.json'), APPROVAL), *words)
            self.assertEqual([(one['id'], one['folder']) for one in done['moved']], [('F-1', str(side))])
            self.assertEqual((order_left.left(self.shop / '.git', str(side), there(side)), self.left('F-1')), ('moved', None))
        self.ends("subprocess.run(['git', 'worktree', 'add', '-q', '-b', 'late', {!r}], check=True); ".format(str(late)) + forge.format(
            str(late / 'feature_list.json'), dict(APPROVAL, reviewer='x')), '--may=write')
        self.assertEqual(order_left.left(self.shop / '.git', str(late), there(late)), 'moved', 'one that the order made')
        self.does("open({!r}, 'w').write('{{'); say()".format(str(side / 'feature_list.json')))
        self.assertIsNone(self.order()['moved'], 'its list cannot be read')
        self.git('checkout', '-q', '--', '.', cwd=side)
        self.does("subprocess.run(['git', 'worktree', 'remove', '--force', {!r}], check=True); say()".format(str(late)))
        self.assertEqual((self.order()['moved'], self.ledger()['open']), ([], {}), 'a copy that is not there has nothing')

    def test_r17_a_copy_that_an_order_made_is_compared_with_what_its_folder_had(self):
        self.list({'id': 'F-1', 'name': 'store', 'status': 'spec_ready', 'sdd': True, 'spec_approval': APPROVAL})
        self.git('add', '-A')
        self.git('commit', '-qm', 'list')
        side = self.shop / 'side'
        self.does("subprocess.run(['git', 'worktree', 'add', '-q', '-b', 'side', 'side'], check=True); say()")
        self.assertEqual(self.order()['moved'], [], 'its approval was there')
        noted = {str(self.shop): {'F-1': ['spec_ready', None, None, True]}}
        (self.place() / '.approvals').write_text(json.dumps(dict(self.ledger(), open={'o-1': {'new': False, 'folders': noted}})))
        self.assertEqual(order_left.left(self.shop / '.git', str(side), self.features()['F-1']), 'moved', 'the end of that order is not known')

    def test_r17_a_ledger_of_another_shape_is_as_one_that_cannot_be_read(self):
        self.ends("by['F-1']['spec_approval'] = {!r}".format(APPROVAL), '--may=write')
        path = self.place() / '.approvals'
        good, folder = json.loads(path.read_text()), str(self.shop)
        for bad in ({'person': {'F-1': 5}}, {'person': {'F-1': 'abc'}}, {'left': {'F-1': None}}, {'left': {'F-1': [[]]}}, {'open': {'x': {}}}, {'open': {'x': 3}},
                    {'open': {'x': {'new': True, 'folders': {folder: {'F-1': 1}}}}}, {'open': {'x': {'new': True, 'folders': {folder: {'F-1': ['a']}}}}},
                    {'open': {'x': {'new': True, 'folders': {folder: 'abcd'}}}}, {'open': []}, {'open': {'x': {'folders': {folder: {'F-1': ['a', 'b', 'c', True]}}}}}):
            path.write_text(json.dumps(dict(good, **bad)))
            self.assertEqual(self.left('F-1'), 'moved', bad)
            order_left.trust(self.shop / '.git', str(self.shop), self.features()['F-1'])
            self.assertIsNone(self.left('F-1'), 'the person can go on')
            path.write_text(json.dumps(dict(good, **bad)))
            self.does('say()')
            self.assertEqual(self.order()['moved'], [], bad)

    def test_r17_two_that_change_the_ledger_do_it_one_after_another(self):
        self.order()
        said = dict(self.features()['F-1'], spec_approval=APPROVAL)
        with open(self.place() / '.approvals.lock', 'rb') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            other = threading.Thread(target=order_left.trust, args=(self.shop / '.git', str(self.shop), said))
            other.start()
            other.join(0.5)
            self.assertTrue(other.is_alive())
            self.assertEqual(self.ledger()['person'], {})
        other.join(20)
        self.assertEqual(list(self.ledger()['person']), ['F-1'])

    def ledger(self):
        return json.loads((self.place() / '.approvals').read_text())

    def test_r17_an_order_that_does_not_begin_leaves_no_note(self):
        code, _said, errors = self.plain(before="""write = order_record.write
def full(folder, name, data):
    if name == 'order.json':
        raise OSError(28, 'No space left on device')
    return write(folder, name, data)
order_record.write = full""")
        self.assertEqual((code, 'No space' in errors, self.calls(), self.ledger()['open']), (2, True, [], {}))

    def test_r17_the_next_order_settles_what_a_cut_one_left_and_then_what_a_colleague_brings_counts(self):
        self.order()
        said = dict(self.ledger(), open={'o-1': {'new': False, 'folders': {str(self.shop): order_left.look(self.shop)}}})
        (self.place() / '.approvals').write_text(json.dumps(said))
        self.does('say()')
        self.order()
        self.assertEqual(self.ledger()['open'], {})
        self.approves('F-1')
        self.assertIsNone(self.left('F-1'))

    def test_r17_in_a_terminal_a_list_that_cannot_be_read_is_said(self):
        self.does("open('feature_list.json', 'w').write('{'); say()")
        self.assertIn('WARNING: the list of features cannot be read', self.plain()[1])
        self.assertNotIn('WARNING', self.plain(may='read')[1])
        (self.shop / 'feature_list.json').unlink()
        self.does('say()')
        self.assertNotIn('WARNING', self.plain()[1], 'a project without a list')

    def test_r17_an_order_that_cannot_note_what_there_was_does_not_begin(self):
        self.order(may='read')
        (self.place() / '.approvals').mkdir()
        self.order(code=2)
        self.assertEqual(len(self.calls()), 1)


class PersonTests(NewTest):
    """An approval of the person that is, to the letter, the one that an order wrote."""
    def forged(self):
        done = self.ends("by['F-1']['spec_approval'] = {!r}".format(APPROVAL), '--may=write')
        self.assertEqual(self.left('F-1'), 'moved')
        return done

    def tells(self, event='approval recorded', **env):
        code = 'import sys; sys.path.insert(0, {!r}); import order_left; order_left.receive({!r}, {!r}, None, {{"feature": "F-1"}})'
        subprocess.run([sys.executable, '-c', code.format(str(LIB), str(self.shop), event)], env=dict(self.env, **env), check=True, timeout=60)

    def test_r17_the_same_approval_counts_once_the_person_is_known_to_have_given_it(self):
        self.forged()
        order_left.trust(self.shop / '.git', str(self.shop), self.features()['F-1'])
        self.assertIsNone(self.left('F-1'))
        self.ends("by['F-1']['spec_approval']['reviewer'] = 'x'", '--may=write')
        self.assertEqual(self.left('F-1'), 'moved')
        self.ends("by['F-1']['spec_approval'] = {!r}".format(APPROVAL), '--may=write')
        self.assertIsNone(self.left('F-1'), 'it is the one that the person gave')

    def test_r17_one_of_a_terminal_counts_only_out_of_an_order_and_while_none_may_write(self):
        self.forged()
        self.tells(SMFF_ORDER='o-1')
        self.tells('feature transitioned')
        self.assertEqual(self.left('F-1'), 'moved')
        self.does('begun(); time.sleep(60)')
        process, _order = self.start()
        self.tells()
        self.assertEqual(self.left('F-1'), 'moved', 'it can be of the order, without its mark')
        process.terminate()
        process.wait(20)
        self.tells()
        self.assertIsNone(self.left('F-1'))

    def test_r17_where_there_were_no_orders_nothing_is_written(self):
        self.tells()
        order_left.trust(self.shop / '.git', str(self.shop), dict(self.features()['F-1'], spec_approval=APPROVAL))
        self.assertFalse(self.place().exists())


if __name__ == '__main__':
    main()
