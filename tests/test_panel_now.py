"""The line of the page (place.js, play.js and line.js of .agents/panel/), run with node on a page that is not a browser: what is where
at a moment, how the swarm and the lanes of a day are laid out, and that every stage has its icon and its word in both languages.
Without node on the machine these tests are skipped. The view of the agents is in test_panel_team.py."""
import random
import re
import unittest

from panel_page import PageTest, VIEWS, answers, drawing, said, under
from panel_support import NOON, ROOT, item, raw, told, where

import events  # noqa: E402
import panel_model  # noqa: E402

HOUR, DAY = 3600, 86400


def merge(at, *names, branch=None, first=None, text='Merge: a change'):
    return {'commit': '{:040x}'.format(at), 'tip': 'f' * 40, 'at': at, 'text': text, 'names': list(names), 'branch': branch, 'first': first,
            'commits': 1}


def branch(name, first, feature=None, commits=1):
    return {'name': name, 'tip': 'e' * 40, 'at': first, 'commits': commits, 'first': first, 'feature': feature}


class PlaceTests(PageTest):
    OWN = VIEWS

    def test_r8_a_past_moment_has_the_same_place_as_in_the_model(self):
        chance, paths = random.Random(8), []
        for _ in range(300):
            times = sorted(chance.randrange(50) for _ in range(7))
            path = [{'stage': stage, 'from': at if chance.random() < .7 else None, 'to': None, 'source': 'git'}
                    for stage, at in zip(panel_model.STAGES, times) if chance.random() < .8]
            for one, after in zip(path, path[1:]):
                one['to'] = after['from']
            paths.append(path)
        found = self.run_page('say(input.map((path) => Array.from({ length: 52 }, (_, at) => Object.values(place.where(path, at - 1)))));', paths)
        self.assertEqual(found, [[list(where(path, at - 1)) for at in range(52)] for path in paths])

    def test_r8_the_scale_of_the_history_grows_with_the_time_and_comes_back(self):
        found = self.run_page('''const one = place.axis([50, 10, 10, 1000000, 1000060], 3600);
          const times = [0, 10, 30, 50, 5000, 999999, 1000000, 1000030, 1000060, 2000000];
          say([times.map(one.x), times.slice(1, 9).map((at) => one.t(one.x(at))), place.axis([7], 5).x(7), place.axis([7], 5).t(0.3)]);''')
        self.assertEqual(found[0], sorted(found[0]))
        self.assertEqual((found[0][0], found[0][-1], found[2], found[3]), (0, 1, 1, 7))
        self.assertLess(found[0][6] - found[0][3], .98, 'a long wait takes the room of the gap')
        for at, back in zip([10, 30, 50, 5000, 999999, 1000000, 1000030, 1000060], found[1]):
            self.assertAlmostEqual(at, back, delta=1)

    def test_r8_the_keys_go_from_event_to_event_and_past_the_last_is_now(self):
        found = self.run_page('''const times = [1, 5, 9];
          say([[5, 1], [6, 1], [9, 1], [null, -1], [5, -1], [1, -1], [6, -10], [5, -Infinity], [5, Infinity], [1, 2]].map(([at, step]) =>
            player.stepped(times, at ?? Infinity, step)));''')
        self.assertEqual(found, [9, 9, None, 9, 1, 1, 1, 1, None, 9])

    def test_r14_one_is_at_work_then_finished_for_a_while_then_leaves(self):
        one = {'kind': 'agent', 'from': 10, 'to': 20, 'ended': 'limit'}
        session = {'kind': 'session', 'from': 0, 'to': None, 'turns': [[5, 8, 'log'], [30, None, None]]}
        found = self.run_page('''const [one, session] = input;
          say([[9, 10, 19, 20, 24, 25, 26].map((at) => place.stateAt(one, at, 5)?.state ?? null),
            [4, 5, 8, 20, 40].map((at) => place.stateAt(session, at, 0)?.state ?? null), place.stateAt(one, 21, 5).ended,
            place.stateAt({ ...session, turns: null }, 40, 5)]);''', [one, session])
        self.assertEqual(found, [[None, 'working', 'working', 'finished', 'finished', 'leaving', None],
                                 [None, 'working', 'leaving', None, 'working'], 'limit', None])

    def test_r14_no_two_bars_of_a_lane_meet_and_no_two_seats_are_the_same_place(self):
        chance = random.Random(14)
        bars = sorted([at, at + chance.randrange(0, 900)] for at in (chance.randrange(5000) for _ in range(500)))
        lanes, top, seats, kept = self.run_page('''say([place.lanes(input), place.most(input), Array.from({ length: place.SEATS }, (_, one) => place.seat(one)),
          [place.seated([], ['a', 'b', 'c']), place.seated(['a', 'b', 'c'], ['a', 'c']), place.seated(['a', null, 'c'], ['c', 'd', 'a']), place.seated(['a', 'b'], ['a'])]]);''', bars)
        ends = {}
        for (begins, ends_at), lane in zip(bars, lanes):
            self.assertGreaterEqual(begins, ends.get(lane, 0))
            ends[lane] = ends_at
        self.assertEqual(top['top'], max(sum(a <= at < max(b, a + 1) for a, b in bars) for at, _ in bars))
        self.assertEqual(max(lanes) + 1, top['top'], 'no more lanes than those at work at once')
        for number, one in enumerate(seats):
            for other in seats[:number]:
                self.assertGreater(((one['x'] - other['x']) ** 2 + (one['y'] - other['y']) ** 2) ** .5, 42, 'the size of its circle')
        self.assertEqual(kept, [['a', 'b', 'c'], ['a', None, 'c'], ['a', 'd', 'c'], ['a']], 'nobody changes seat')


class LineTests(PageTest):
    OWN = VIEWS

    def stations(self, tree):
        """{the icon and the word of each station: the names of what is in it}."""
        found = {}
        for one in under(tree, name='station'):
            [title] = under(one, 'h3')
            found[drawing(one), title[2]] = [under(piece, 'b')[0][2] for piece in under(one, name='piece')]
        return found

    def test_r8_r20_each_stage_has_its_icon_and_its_word_and_holds_its_features(self):
        phases = [{'title': 'Phase 1', 'tasks': 2, 'done': 1, 'open': 1, 'closing': 0}]
        over = [dict(phases[0], done=2, open=0), {'title': 'Closure', 'tasks': 1, 'done': 0, 'open': 0, 'closing': 1}]
        features = [item('F-1'), item('F-2', spec='specs/x'), item('F-3', 'spec_ready'), item('F-4', 'in_progress', phases=phases),
                    item('F-5', 'in_progress', phases=over), item('F-6', 'in_progress', phases=over), item('F-7', 'done'),
                    item('F-8', 'cancelled'), item('F-9', 'blocked', blocked_from='in_progress', phases=phases)]
        project = raw(features=features, branches=[branch('feat/f-6', NOON, 'F-6')])
        project['verifications']['queued'] = [{'branch': 'feat/f-6', 'commit': 'a' * 40}]
        words = {}
        for language in ('es', 'en'):
            tree = self.run_page("say([await show('line'), STAGES]);", answers(NOON + HOUR, project, language=language))[0]
            found = self.stations(tree)
            self.assertEqual([[name.replace('Title ', '') for name in names] for names in found.values()],
                             [['F-1'], ['F-2'], ['F-3'], ['F-9', 'F-4'], ['F-5'], ['F-6'], ['F-7']])
            self.assertEqual(len({icon for icon, _ in found}), len(panel_model.STAGES))
            words[language] = [word for _, word in found]
            self.assertIn('F-8', said(under(tree, name='unplaced')[0]), 'one without a known place is said apart')
            blocked = [one for one in under(tree, name='piece') if 'F-9' in said(one)]
            self.assertEqual(len(under(blocked[0], 'path')), 2, 'the kind, and that it is blocked')
            self.assertIn({'es': 'Parada', 'en': 'Blocked'}[language], said(blocked[0]))
        self.assertEqual([len(set(some)) for some in words.values()], [7, 7])
        self.assertFalse(set(words['es']) & set(words['en']) - {'Spec', 'Idea'})

    def test_r8_a_spec_that_waits_is_not_counted_with_one_that_is_approved(self):
        ready = {'approval': {'at': NOON, 'commit': None, 'reference': None}}
        given = answers(NOON + HOUR, raw(root='/a', name='a', features=[item('F-1', 'spec_ready', **ready), item('F-2', 'spec_ready', **ready)]),
                        raw(root='/b', name='b', features=[item('F-3', 'spec_ready'), item('F-4', 'spec_ready', **ready)]))
        for language, waits, begun, sentences in (('es', 'Por aprobar', 'Lista', ('1 está por aprobar', '3 están listas')), ('en', 'To approve', 'Ready', ('1 is to be approved', '3 are ready'))):
            tree = self.run_page("say(await show('line'));", dict(given, language=language))
            [one] = [some for some in under(tree, name='station') if some[1]['data-key'] == 'approval']
            self.assertEqual([said(some).strip() for some in under(one, 'b')[:2]], ['1', '3'])
            self.assertIn(waits, said(under(one, 'h3')[0]))
            self.assertIn(begun, said(under(under(one, 'h3')[0], 'small')[0]))
            self.assertEqual([said(under(some, 'b')[0]) for some in under(one, name='piece')], ['F-3', 'F-4', 'F-2', 'F-1'], 'first what waits, and its project')
            for some in sentences:
                self.assertIn(some, said(under(tree, name='say')[0]))

    def test_r8_r9_the_history_puts_each_feature_where_the_records_say(self):
        project = raw(features=[item('F-1', 'done'), item('F-2', 'done')], events=[
            told(NOON, 'spec started', feature='F-1'), told(NOON + 100, 'feature transitioned', feature='F-1', to='spec_ready', **{'from': 'pending'}),
            told(NOON + 150, 'approval recorded', feature='F-1'), told(NOON + 200, 'feature transitioned', feature='F-1', to='in_progress', **{'from': 'spec_ready'}),
            told(NOON + 250, 'feature transitioned', feature='F-1', to='blocked', **{'from': 'in_progress'}),
            told(NOON + 300, 'feature transitioned', feature='F-1', to='in_progress', **{'from': 'blocked'}),
            told(NOON + 400, 'feature transitioned', feature='F-1', to='done', **{'from': 'in_progress'})])
        given = answers(NOON + HOUR, project)
        found = self.run_page('''const [one, other] = place.pieces(input.data.projects[0], input.line.projects[0].timeline, input.now);
          say([[-1, 0, 100, 150, 220, 250, 300, 400].map((at) => place.placed(one, NOON + at)).map((it) => [it.stage, it.blocked]),
            place.placed(other, NOON + 400).stage, place.placed(other, null).stage]);'''.replace('NOON', str(NOON)), given)
        self.assertEqual(found, [[[None, False], ['spec', False], ['approval', False], ['ready', False], ['building', False], ['building', True],
                                  ['building', False], ['main', False]], None, 'main'])
        trees = self.run_page('''const all = [];
          for (const step of [[-Infinity], [1], [1]]) all.push(await show('line', ['line-slide', { step: step[0] }]));
          all.push(await show('line', ['line-now'])); say(all);''', given)
        self.assertEqual([len(under(tree, name='feed')[0]) - 2 for tree in trees], [1, 2, 3, 7], 'the events up to then')
        self.assertIn('not recorded', said(under(trees[0], name='unplaced')[0]))
        [moving] = under(trees[0], 'input')
        self.assertEqual((moving[1]['type'], moving[1]['value'], bool(moving[1]['aria-label'])), ('range', '0', True))
        self.assertRegex(moving[1]['aria-valuetext'], r'\d:\d\d')

    def test_r8_fixes_amendments_and_other_changes_go_from_their_branch_to_main(self):
        old = [merge(NOON - 9 * DAY, 'F-1', branch='feat/f-1', first=NOON - 10 * DAY)]
        features = [item('F-1', 'done'), item('F-2', 'in_progress')]
        opened = raw(features=features, merges=old, branches=[
            branch('main', None, commits=0), branch('fix/a', NOON), branch('docs', NOON), branch('feat/f-1', NOON, 'F-1'),
            branch('feat/f-2', NOON, 'F-2'), branch('fix/old', NOON - 30 * DAY), branch('fix/empty', NOON, commits=0)])
        closed = raw(features=features, branches=[branch('feat/f-2', NOON, 'F-2')], merges=[
            merge(NOON + 90, 'F-1', branch='feat/f-1', first=NOON), merge(NOON + 80, branch='docs', first=NOON),
            merge(NOON + 70, branch='fix/a', first=NOON), merge(NOON + 60, text="Merge branch 'x'")] + old)
        script = '''const found = place.pieces(input.data.projects[0], input.line.projects[0].timeline, input.now).filter((one) => one.kind !== 'feature');
          say(found.map((one) => [one.id, one.kind, one.title, place.placed(one, null).stage, place.placed(one, NOON + 65)?.stage ?? null, place.placed(one, NOON - 1)]));'''.replace(
              'NOON', str(NOON))
        first = self.run_page(script, answers(NOON + 50, opened))
        then = self.run_page(script, answers(NOON + 100, closed))
        self.assertEqual([one[1:4] for one in first], [['fix', 'fix/a', 'building'], ['other', 'docs', 'building'], ['amendment', 'feat/f-1', 'building']])
        self.assertEqual(sorted((one[1], one[3], one[4], one[5]) for one in then), [
            ('amendment', 'main', 'building', None), ('fix', 'main', 'building', None), ('other', 'main', 'building', None), ('other', 'main', 'main', None)])
        self.assertLessEqual({one[0] for one in first}, {one[0] for one in then}, 'the same piece, so that it moves')
        self.assertIn('x', {one[2] for one in then})

    def test_r8_each_event_of_the_history_has_its_icon_and_its_words_in_both_languages(self):
        lines = []
        for name, fields in events.KNOWN.items():
            if name == 'tests finished':  # it is in a file apart, for the measures
                continue
            options = [{}] + [{field: value} for field, kind in fields.items() if isinstance(kind, (list, tuple)) for value in kind]
            lines += [told(NOON + len(lines) + at, name, feature='F-1', **said_) for at, said_ in enumerate(options)]
        for language in ('es', 'en'):
            for start in range(0, len(lines), 12):  # the feed holds 14
                project = raw(features=[item('F-1', 'in_progress')], events=lines[start:start + 12])
                [feed] = under(self.run_page("say(await show('line'));", answers(NOON + HOUR, project, language=language)), name='aside')
                for one in under(feed, 'li'):
                    self.assertTrue(drawing(one))
                    self.assertNotIn(said(under(one, 'b')[0]), set(events.KNOWN) | {''})

    def test_r8_one_project_several_or_all_and_none_that_can_be_read(self):
        projects = [raw(root='/' + name, name=name, features=[item(name.upper())]) for name in ('a', 'b', 'c')]
        found = self.run_page('''const all = [];
          for (const root of ['/a', '/c', null]) all.push(await show('line', ['line-choose', { root }])); say(all);''', answers(NOON, *projects))
        self.assertEqual([[one[2] for piece in under(tree, name='piece') for one in under(piece, 'b')] for tree in found],
                         [['A'], ['A', 'C'], ['A', 'B', 'C']])
        given = {'now': NOON, 'data': {'projects': [{'root': '/x', 'name': 'x', 'problems': [{'code': 'absent'}]}]}}
        self.assertIn('No project', said(self.run_page("say(await show('line'));", given)))


class MovementTests(unittest.TestCase):
    def test_r20_without_movement_the_time_goes_by_steps_and_nothing_flies(self):
        text = {name: (ROOT / '.agents/panel' / name).read_text(encoding='utf-8') for name in ('play.js', 'draw.js', 'line.js', 'agents.js')}
        self.assertRegex(text['play.js'], r'if \(still\(\)\) timer = setTimeout\(step, .*\n\s*else frame = requestAnimationFrame\(move\)')
        self.assertLess(text['draw.js'].index('if (still()) continue;'), text['draw.js'].index('node.animate('))
        for name, said_ in text.items():
            self.assertEqual(re.findall(r'requestAnimationFrame', said_) != [], name == 'play.js', name)


if __name__ == '__main__':
    unittest.main()
