"""Asking for the full verification of a commit on the page (.agents/panel/act-decide.js), run with node: against a panel that is running and the
real command, and with invented answers for what seldom happens."""
import json
from unittest import main

from panel_decisions import READER
from panel_page import PageTest, said, under
from panel_sheet import NOON, SHOP, SheetTest, ended, ready
from test_panel_button import SERVED
from test_panel_tip import TipTest

A = 'a' * 40


class VerifyingTests(TipTest, PageTest):
    OWN = SERVED + READER

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        PageTest.setUpClass.__func__(cls)

    def press(self, script, **more):
        return self.run_page(script, dict(more, now=0, shop=str(self.shop), address='http://' + self.server.address, hash='#{}/projects'.format(self.server.secret)))

    def test_r12_a_commit_is_asked_for_and_is_never_called_verified_before_it_is(self):
        self.hold()
        first, sure, over, sent = self.press('''await push('open', { root: input.shop }, 'view'); await push('act-tip', { root: input.shop }, 'view'); const first = await push('act-verify'); const sure = await push('act-send');
          end([first, sure, await until('It is being verified now', 'act'), sent]);''')
        self.assertIn('This commit has no result yet', said(first))
        self.assertIn('verify --queue --start ' + self.tip()['commit'], said(sure))
        self.assertIn('asked for; the result comes later', said(over))
        for word in ('passed', 'done', 'well'):
            self.assertNotIn(word, said(over))
        self.assertEqual([one.get('action', 'run') for one in sent], ['verify', 'verify', 'run'])
        self.free()
        self.result()
        found, sure = self.press('''await push('open', { root: input.shop }, 'view'); await push('act-tip', { root: input.shop }, 'view'); const found = await push('act-verify-again', { root: input.shop });
          const sure = await until('--fresh', 'act'); end([found, sure]);''')
        self.assertIn('This commit passed the full verification', said(found))
        self.assertNotIn('act-verify', [one[1]['data-do'] for one in under(found, 'button')], 'only a repetition is offered')
        self.assertIn('Until it ends, the result that there is stands', said(sure))

    def test_r12_while_its_sheet_is_open_the_page_goes_on_reading_how_it_is(self):
        self.hold()
        going, over = self.press('''const { unlinkSync } = await import('node:fs'); await push('open', { root: input.shop }, 'view'); await push('act-tip', { root: input.shop }, 'view'); await push('act-verify'); await push('act-send');
          const going = await until('It is being verified now', 'act'); unlinkSync(input.hold); end([going, await until('This commit passed the full verification', 'act')]);''', hold=str(self.ran / 'hold'))
        self.assertNotIn('passed', said(going))
        self.assertNotIn('It is being verified now', said(over))

    def test_r12_several_are_chosen_and_each_one_is_queued(self):
        other = self.small('other', rendered=False)
        self.check_of(other)
        picked, over = self.press('''await push('act-tips', {}, 'view'); await push('act-tip-choose', { root: input.shop }); await push('act-tip-choose', { root: input.shop }); await push('act-tip-without');
          const picked = await push('act-verify', {}, 'act', 'full verification (2)'); await push('act-send'); end([picked, await until('Asked for: 2 of 2', 'act')]);''')
        self.assertEqual(len(under(picked, name='part')), 2)
        self.assertEqual(under(over, 'h2')[0][2], 'Asked for: 2 of 2')
        self.assertEqual([self.result(one)['result'] for one in (self.shop, other)], ['pass', 'pass'])

    def test_r12_a_project_without_factory_has_no_button_and_an_older_one_says_to_update(self):
        self.older('verify.py', "'--fresh'")
        found = self.press("await push('open', { root: input.shop }, 'view'); await push('act-tip', { root: input.shop }, 'view'); end(await until('older than this', 'act'));")
        self.assertIn('Update the framework first', said(found))
        self.assertNotIn('act-verify', str(found))
        (self.shop / '.agents/lib/verify.py').unlink()
        view = self.press("await push('open', { root: input.shop }, 'view'); end(await until('spec', 'view'));")
        self.assertNotIn('act-tip', str(view))


def tip(**more):
    return {'said': dict({'project': SHOP, 'why': None, 'said': None, 'commit': A, 'text': 'one', 'at': NOON, 'result': None, 'state': None}, **more)}


def spec(**more):
    return {'said': {'texts': {}, 'problems': [], 'decision': dict({'can': 'approve', 'why': None, 'status': 'spec_ready', 'approval': None}, **more)}}


GIVEN = {'feature': 'F-1', 'digest': 'd', 'tasks': 't', 'read': 'requirements,design', 'reviewer': 'Ana', 'answers': '{}'}


class TruthTests(SheetTest):
    """What the page says after a command whose end is not known, or that did not do what was asked."""

    def after(self, action, replies, **more):
        given = GIVEN if action == 'approve' else {'feature': 'F-1'} if action == 'start' else {'commit': A}
        found = dict({action + ' ' + SHOP: [ready('c', action)], '/action?id=c': [ended('c', SHOP, action, **dict({'feature': given.get('feature')}, **more))]}, **replies)
        return said(self.sheet("act.decide('{}', [{{ root: '{}', seen: {{ questions: [], commit: '{}', text: 'one', at: 1 }}, given: {} }}]); await settled(); feel({{}}); await settled(); await settled(); "
                               "await push('act-send'); await settled(); say(drawn());".format(action, SHOP, A, json.dumps(given)), found))

    def test_r10_r12_only_what_was_looked_at_is_said_of_one_that_was_lost_or_stopped(self):
        see = '/spec?project={}&feature=F-1'.format(SHOP)
        for state in ('lost', 'limit', 'fail'):
            for action, reply, words in (
                    ('approve', spec(), 'the project is as it was before'), ('approve', spec(can='start', approval={'by': 'Eva', 'stands': True}), 'it is approved by Eva'),
                    ('approve', {'why': 'silent'}, 'could not be checked'), ('approve', spec(approval={'by': 'Eva', 'stands': False}), 'the project is as it was before'),
                    ('start', spec(can='start'), 'the project is as it was before'), ('start', spec(status='in_progress', can=None), 'it is in in_progress'), ('start', spec(status='done', can=None), 'could not be checked')):
                text = self.after(action, {see: [reply]}, state=state)
                self.assertIn(words, text, (state, action))
                self.assertNotIn(': approved', text)
                self.assertNotIn(': started', text)

    def test_r12_a_command_that_ends_well_without_doing_it_is_not_taken_for_done(self):
        text = self.after('verify', {'/tip?project=' + SHOP: [tip()]}, output='[SKIP] a verification tree does not queue\n')
        self.assertNotIn('the result comes later', text)
        for words in ('did not say what it did', '[SKIP] a verification tree', 'This commit has no result yet'):
            self.assertIn(words, text)
        text = self.after('start', {'/spec?project={}&feature=F-1'.format(SHOP): [spec()]}, output='{"status": "blocked"}', result={'status': 'blocked'})
        self.assertNotIn('Its list of features says in_progress', text)
        self.assertNotIn(': started', text)

    def test_r12_just_asked_for_it_is_not_said_that_nobody_attends_to_it(self):
        there = '/tip?project=' + SHOP
        script = ("act.decide('verify', [{{ root: '{0}', seen: {{ commit: '{1}', text: 'one', at: 1 }}, given: {{ commit: '{1}' }} }}]); await settled(); feel({{}}); await settled(); await settled(); const all = []; page.draw = () => {{ all.push(drawn()); }}; await push('act-send'); "
                  "{2} await settled(); say([all, calls.filter(([name]) => name === '{3}').length, drawn()]);")
        found = {'verify ' + SHOP: [ready('c', 'verify')], '/action?id=c': [ended('c', SHOP, 'verify', output='[QUEUED] a\n')]}
        all_, _, last = self.sheet(script.format(SHOP, A, '', there), dict(found, **{there: [tip(state='left'), tip(state='left'), tip(state='running'), tip(result={'result': 'fail', 'at': NOON, 'log': None})]}))
        self.assertNotIn('nobody attends', ' '.join(map(said, all_)))
        self.assertIn('failed the full verification', said(last))
        _, read, last = self.sheet(script.format(SHOP, A, 'for (const work of tray.heard.close) work(); const asked = calls.length; await settled(); if (calls.length > asked + 1) throw new Error("it goes on");', there),
                                   dict(found, **{there: [tip(state='running')]}))
        self.assertGreater(read, 1)
        self.assertEqual(last, ['div', {}], 'a sheet that was left is read no more')

    def test_r12_one_that_is_being_repeated_is_not_offered_again(self):
        old = {'result': 'pass', 'at': NOON, 'log': None}
        for state, offered in ((None, True), ('running', False), ('queued', False), ('left', False)):
            drawn = self.sheet("act.acts['act-tip']({{ root: '{}' }}); await settled(); say(drawn());".format(SHOP), {'/tip?project=' + SHOP: [tip(state=state, result=old)]})
            self.assertIn('This commit passed', said(drawn))
            self.assertEqual('act-verify-again' in str(drawn), offered, state)

    def test_r12_with_its_new_result_it_is_no_longer_said_to_be_verified_now(self):
        there = '/tip?project=' + SHOP
        for action in ('verify', 'verify-again'):
            replies = [tip(state='running', result={'result': 'pass', 'at': NOON + 60, 'log': None}), tip(result={'result': 'fail', 'at': NOON + 90, 'log': None})]
            text = self.after(action, {there: replies}, output='[QUEUED] a\n')
            self.assertIn('This commit passed', text, 'it is not read again')
            self.assertNotIn('It is being verified now', text, action)
        old = [tip(state='running', words={'verify-again': '/place/repeat.log'}, result={'result': 'fail', 'at': NOON - 900, 'log': None}),
               tip(result={'result': 'pass', 'at': NOON + 60, 'log': None})]
        self.assertIn('This commit passed', self.after('verify-again', {there: old}), 'the result of before is not the one that is awaited')

    def test_r12_one_that_ended_without_a_new_result_says_so(self):
        there, old = '/tip?project=' + SHOP, {'result': 'pass', 'at': NOON - 900, 'log': None}
        for action, result in (('verify', None), ('verify-again', old)):
            text = self.after(action, {there: [tip(state='running'), tip(result=result, words={action: '/place/' + action + '.log'})]}, output='[QUEUED] a\n')
            for words in ('It ended without a new result', '/place/' + action + '.log'):
                self.assertIn(words, text, action)
        for state, fresh in (('pass', dict(old, at=NOON + 60)), ('fail', old), ('refused', old)):
            text = self.after('verify-again', {there: [tip(result=fresh)]}, state=state)
            self.assertNotIn('It ended without a new result', text, state)

    def test_r12_words_that_the_command_adds_are_shown_also_when_it_ends_well(self):
        text = self.after('start', {}, output='[NOTE] R3 has no test\n{"status": "in_progress"}', result={'status': 'in_progress'}, recorded=True)
        self.assertIn('[NOTE] R3 has no test', text)
        self.assertIn(': started', text)

    def test_r8_why_the_server_refuses_is_said_with_nothing_to_confirm(self):
        for why, words in (('team', 'has a team policy'), ('text', 'changed after you read them'), ('approved', 'already approved as it is')):
            text = self.sheet("act.decide('approve', [{{ root: '{}', seen: {{ questions: [] }}, given: {} }}]); await settled(); say([drawn(), calls.length]);".format(SHOP, json.dumps(GIVEN)),
                              {'approve ' + SHOP: [{'why': why}]})
            self.assertIn(words, said(text[0]))
            self.assertNotIn('act-send', str(text[0]))
            self.assertEqual(text[1], 1)

    def test_r1_a_confirmation_that_comes_after_the_person_left_is_not_shown(self):
        found = self.sheet("act.decide('approve', [{{ root: '{}', seen: {{ questions: [] }}, given: {} }}]); const first = drawn(); for (const work of tray.heard.close) work(); await settled(); say([first, drawn()]);".format(
            SHOP, json.dumps(GIVEN)), {'approve ' + SHOP: [ready('c')]})
        self.assertIn('Reading', said(found[0]))
        self.assertNotIn('act-send', str(found[0]))
        self.assertEqual(found[1], ['div', {}])


if __name__ == '__main__':
    main()
