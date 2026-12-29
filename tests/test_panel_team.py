"""The agents of the page (agents.js and day.js of .agents/panel/), run with bun or node: every state of a sub-agent has its icon and its word in
both languages, days of 500, of none and without ends are drawn, and who leaves no record is said. Skipped without both."""
import random
import re
import time
import unittest

from panel_page import PageTest, VIEWS, answers, drawing, said, under
from panel_support import LIB, NOON, item, raw, told

HOUR, DAY = 3600, 86400
S = 'aaaaaaaaaaaa'


def cli(reason, name='codex'):
    return {'cli': name, 'declared': True, 'recorded': None if reason in ('unreadable', 'elsewhere') else False, 'reason': reason,
            'file': '.codex/hooks.json', 'missing': ['Stop'], 'why': 'x'}


class AgentTests(PageTest):
    OWN = VIEWS

    def test_r14_r20_each_state_of_a_sub_agent_has_its_icon_and_its_word(self):
        def handed(at, name, **more):
            return told(at, name, feature='F-1', **dict({'phase': 1, 'phases': 2}, **more) if name == 'phase checked' else more)
        def begins(at, one, session=S):
            return told(at, 'agent started', session=session, id=one, type=one)
        now = NOON + 13 * HOUR
        lines = [told(NOON, 'session started', session='old'), begins(NOON + 1, 'lost', 'old'),
                 told(now - 900, 'session started', session=S), told(now - 890, 'turn started', session=S), begins(now - 880, 'left', 'gone'),
                 told(now - 870, 'session started', session='gone'), begins(now - 860, 'left', 'gone'), begins(now - 850, 'over'),
                 handed(now - 800, 'phase checked', result='build'), begins(now - 790, 'builder'),
                 handed(now - 700, 'phase checked', result='checks_failed'), begins(now - 690, 'fixer'),
                 handed(now - 600, 'review started'), begins(now - 590, 'reviewer'), begins(now - 500, 'other'),
                 told(now - 20, 'agent finished', session=S, id='over', type='over'), told(now - 10, 'session finished', session='gone')]
        lines.sort(key=lambda one: one['at'])
        phases = [{'title': 'Phase 1 — Store', 'tasks': 4, 'done': 1, 'open': 3, 'closing': 0}]
        project = raw(features=[item('F-1', 'in_progress', phases=phases)], events=lines)
        words = {}
        for language in ('es', 'en'):
            tree = self.run_page("say(await show('agents'));", answers(now, project, language=language))
            found = {one[1]['aria-label'].split(', ')[0]: (drawing(one), one[1]['aria-label'].split(', ')[1], one[1]['class'])
                     for one in under(tree, name='agent') if one[0] == 'button'}
            self.assertEqual(set(found), {'left', 'over', 'builder', 'fixer', 'reviewer', 'other'})
            self.assertEqual({name for name, one in found.items() if one[2] == 'agent finished'}, {'left', 'over'})
            self.assertEqual(len({one[0] for one in found.values()}), 6, 'each one its icon')
            words[language] = {one[1] for one in found.values()}
            legend = under(under(tree, name='legend')[0], 'li')
            self.assertEqual((len(legend), len({drawing(one) for one in legend})), (8, 8), 'five kinds of work and three ends')
            self.assertEqual(len(words[language]), 6)
            rows = {said(under(row, 'b')[0]): said(row) for all_ in under(tree, name='feed') for row in under(all_, 'li')}
            [lost] = [said(row) for row in under(under(tree, name='aside')[0], 'li') if 'lost' in said(row)]
            for one in {'es': ('Tarea sin registrar', 'final sin registrar', 'Claude Code'), 'en': ('Task not recorded', 'end not recorded', 'Claude Code')}[language]:
                self.assertIn(one, lost)
            self.assertRegex(rows['Title' if 'Title' in rows else 'F-1'], r'1 (?:de|of) 4')
        self.assertFalse(words['es'] & words['en'])

    def test_r24_who_works_is_said_with_its_feature_its_phase_and_its_tasks_and_each_one_once(self):
        phases = [{'title': 'Phase 1 — Store', 'tasks': 4, 'done': 4, 'open': 0, 'closing': 0}, {'title': 'Phase 2 — Read', 'tasks': 4, 'done': 1, 'open': 3, 'closing': 0},
                  {'title': 'Closure', 'tasks': 0, 'done': 0, 'open': 0, 'closing': 1}]
        shop = raw(root='/shop', name='shop', log='/shop/log', features=[item('F-1')], events=[
            told(NOON, 'turn started', session=S), told(NOON + 5, 'agent started', session=S, id='far', type='worker', feature='G-7')])
        api = raw(root='/api', name='api', log='/api/log', features=[item('G-7', 'in_progress', title='Keys', phases=phases)], events=[
            told(NOON, 'agent started', session='b', id='near', type='worker', agent='codex')])
        given = answers(NOON + 60, shop, api)
        trees = self.run_page('''const all = [await show('agents')];
          for (const root of ['/api', '/shop', null]) all.push(await show('agents', ['agents-choose', { root }])); say(all);''', given)
        whole = said(under(trees[0], 'h1')[0])
        self.assertIn('3 agents work in 2 projects', whole)
        rows = [said(one) for one in under(under(trees[0], name='feed')[0], 'li')]
        [keys] = [one for one in rows if 'Keys' in one]
        for part in ('api', 'G-7', 'Phase 2 of 2: Read · deduced', '5 of 8 tasks', 'Claude Code'):
            self.assertIn(part, keys)
        self.assertEqual([[one for one in ('1 agent ', '2 agents', '3 agents') if one in said(under(tree, 'h1')[0])] for tree in trees],
                         [['3 agents'], ['2 agents'], ['3 agents'], ['3 agents']])

    def test_r14_r24_under_each_agent_is_what_it_does_and_its_feature_also_in_a_past_moment_and_its_role_says_what_it_does(self):
        long = 'FEAT-021-' + 'a-long-name-' * 9
        kinds = {'one': ('implementer', 'F-1'), 'two': ('code-reviewer', long), 'three': ('Explore', None)}
        lines = [told(NOON + at, 'agent started', session=S, id=one, type=kind, feature=feature) for at, (one, (kind, feature)) in enumerate(kinds.items())]
        ends = [told(NOON + HOUR, 'agent finished', session=S, id=one, type=kind) for one, (kind, _) in kinds.items()]
        phases = [{'title': 'Phase 1', 'tasks': 2, 'done': 0, 'open': 2, 'closing': 0}]
        project = raw(features=[item('F-1', 'in_progress', phases=phases), item(long, 'in_progress', phases=phases)], events=lines + ends)
        for language, words in (('es', ('construye', 'revisa', 'otra tarea')), ('en', ('builds', 'reviews', 'another task'))):
            for now, act in ((NOON + 60, ''), (NOON + 2 * HOUR, ", ['agents-slide', { to: 0.1 }]")):
                tree = self.run_page("say(await show('agents'%s));" % act, answers(now, project, language=language))
                found = [one for one in under(tree, name='agent') if one[0] == 'button']
                self.assertEqual([[said(small) for small in under(one, 'small')] for one in found], [[words[0], 'F-1'], [words[1], long.title()], ['Explore']])
                self.assertEqual([one[1]['title'].split(', ')[1] for one in found], list(words))
                self.assertIn(long, found[1][1]['title'], 'whole, when it is cut below')
                self.assertEqual(said(tree).count('deduced') + said(tree).count('deducido'), 1 if not act else 0, 'who reviews builds no phase')

    def test_r14_with_more_than_a_ring_nobody_has_words_below_and_the_title_still_says_the_feature(self):
        project = raw(features=[item('F-1')], events=[told(NOON + one, 'agent started', session=S, id=str(one), type='implementer', feature='F-1') for one in range(9)])
        found = [one for one in under(self.run_page("say(await show('agents'));", answers(NOON + 60, project)), name='agent') if one[0] == 'button']
        self.assertEqual((len(found), [under(one, 'small') for one in found]), (9, [[]] * 9))
        self.assertTrue(all('F-1' in one[1]['title'] for one in found))

    def test_r14_a_day_of_500_one_of_none_and_one_without_ends_are_drawn(self):
        chance, now = random.Random(500), NOON + 6 * HOUR
        def day(count, ended):
            lines = [told(NOON, 'turn started', session='s{}'.format(one)) for one in range(20)] if count else []
            for one in range(count):
                at, session = NOON + chance.randrange(5 * HOUR), 's{}'.format(chance.randrange(20) if one % 2 else 3)
                lines.append(told(at, 'agent started', session=session, id=str(one), type='worker'))
                if ended:
                    lines.append(told(at + chance.randrange(1, HOUR), 'agent finished', session=session, id=str(one), type='worker'))
            return raw(features=[item('F-1')], events=sorted(lines, key=lambda one: one['at']))
        for count, ended in ((500, True), (500, False), (0, True), (1, False)):
            given = answers(now, day(count, ended))
            began = time.time()
            found = self.run_page('''const seen = [];
              for (let at = 0; at < 1; at += 0.05) seen.push((await show('agents', ['agents-slide', { to: at }]))); 
              const began = performance.now(); for (let one = 0; one < 20; one += 1) team.agents(input.data, input.now);
              say([seen.at(-1), await show('agents', ['agents-now'], ['agents-table']), (performance.now() - began) / 20]);''', given)
            self.assertLess(time.time() - began, 30)
            self.assertLess(found[2], 150, 'milliseconds of one drawing')
            for tree in found[:2]:
                cells = under(tree, name='cell')
                self.assertLessEqual(len(cells), 12)
                self.assertTrue(all(len(under(cell, name='agent')) <= 42 for cell in cells))
                self.assertNotIn('NaN', str(tree))
                bars = [one for one in under(tree, 'rect')]
                self.assertFalse([one for one in bars if 'agent' in one[1]['class'].split()], 'the class of the circles gives a width')
                self.assertEqual(len(bars), count + (20 if count else 0) if count != 1 else 21)
            self.assertEqual(len(under(found[1], 'tr')), len(bars) + 1 if count else 0, 'the same, as a table')
            if not count:
                self.assertIn('No agent works', said(found[1]))

    def test_r14_another_day_opens_at_its_busiest_moment(self):
        project = raw(features=[item('F-1')], events=[
            told(NOON, 'agent started', session=S, id='a', type='x'), told(NOON + 600, 'agent started', session=S, id='b', type='y'),
            told(NOON + 700, 'agent finished', session=S, id='a', type='x'), told(NOON + 900, 'agent finished', session=S, id='b', type='y')])
        day = time.strftime('%Y-%m-%d', time.localtime(NOON))
        tree = self.run_page("say(await show('agents', ['agents-day', { day: '" + day + "' }]));", answers(NOON + 3 * DAY, project, day=day))
        self.assertEqual([one[1]['class'] for one in under(tree, name='agent') if one[0] == 'button'], ['agent working'] * 2)
        pressed = [one for one in under(under(tree, name='fortnight')[0], 'button') if one[1]['aria-pressed'] == 'true']
        self.assertEqual([one[1]['data-day'] for one in pressed], [day])
        over = self.run_page("say(await show('agents', ['agents-day', { day: '" + day + "' }], ['agents-slide', { to: 1 }]));",
                             answers(NOON + 3 * DAY, project, day=day))
        self.assertIn('nobody works', said(under(over, 'h1')[0]), 'the end of a past day is not now')

    def test_r14_a_session_that_has_no_entry_is_the_centre_of_its_sub_agent_all_the_same(self):
        project = raw(features=[], events=[told(NOON, 'agent started', session=S, id='a', type='x')])
        [cell] = under(self.run_page("say(await show('agents'));", answers(NOON + 60, project)), name='cell')
        [centre] = under(cell, name='centre')
        self.assertEqual((centre[0], centre[1]['class'], len(under(cell, 'line'))), ('button', 'centre quiet', 1))
        self.assertIn('disabled', centre[1])
        self.assertIn('not known whether the session works', centre[1]['title'])

    def test_r25_each_reason_to_leave_no_record_is_said_with_what_to_do(self):
        reasons = set(re.findall(r"`([a-z-]+)`", (LIB / 'panel_hooks.py').read_text(encoding='utf-8').split('"""')[1].split('else, from', 1)[1]))
        reasons -= {'activity.enabled', 'why', 'on-agent'}
        self.assertEqual(len(reasons), 12, reasons)
        for language in ('es', 'en'):
            projects = [raw(root='/' + one, name=one, clis=[cli(one), cli(one, 'claude-code')]) for one in sorted(reasons)]
            tree = self.run_page("say(await show('agents'));", answers(NOON, *projects, language=language))
            [unseen] = under(tree, name='unseen')
            rows = under(unseen, 'li')
            self.assertEqual(len({said(one) for one in rows}), 12)
            self.assertTrue(all('Codex' in said(one) and 'Claude Code' in said(one) for one in rows))
            [silent] = [one for one in rows if 'silent' in said(under(one, 'b')[0])]
            self.assertEqual(len(under(silent, 'p')), 2, 'each CLI with what to do for it')
            self.assertEqual(['/hooks' in said(one).replace('.codex/hooks', '') for one in rows].count(True), 1, 'only Codex asks for trust')
        self.assertEqual(under(self.run_page("say(await show('agents'));", answers(NOON, raw(clis=[dict(cli(None), recorded=True)]))), name='unseen'), [])


if __name__ == '__main__':
    unittest.main()
