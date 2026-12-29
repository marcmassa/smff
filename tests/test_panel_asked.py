"""What the form of an approval asks (.agents/panel/questions.js) and when a text counts as read (decide.js), run with node: the questions come
from the pieces that the page draws, so that what a person sees there is what they answer."""
import json
from unittest import main

from panel_decisions import DESIGN, READER, REQUIREMENTS, TASKS, DecideTest
from panel_page import PageTest, said, under
from test_panel_button import SERVED

ROW = '\n| # | Question | Proposed default |\n|---|---|---|\n| Q1 | Delete every backup? | No |\n'
ONE = [['Q1', 'Delete every backup?', 'No']]


class QuestionTests(PageTest):
    OWN = "const { markdown } = await import('./markdown.js'); const { questions } = await import('./questions.js');"

    def asked(self, *texts):
        return self.run_page("console.log(JSON.stringify(input.map((text) => questions(markdown(text).blocks).map((one) => [one.id, one.question, one.proposed]))));", ['# Design\n\n' + one for one in texts])

    def check(self, *cases):
        for (text, wanted), found in zip(cases, self.asked(*[text for text, _ in cases])):
            self.assertEqual(found, wanted, text)

    def test_r10_a_title_that_is_drawn_as_the_one_of_the_questions_is_one(self):
        titles = ('## Open questions', '  ## Open questions', '## Open  questions', '## Open\u00a0questions', '## **Open** questions', '## Open questions ##', '## Open-questions', '##Open questions',
                  '**Open questions**', '**Open questions:**', '## 6. Open questions for the owner', '### Preguntas abiertas', '## Open question')
        for title, found in zip(titles, self.asked(*[one + '\n' + ROW for one in titles])):
            self.assertEqual(found, ONE, title)
        self.check(('## Risks\n' + ROW, []), ('```\n## Open questions\n' + ROW + '```\n', []), ('## Unresolved questions\n' + ROW, []),
                   ('## Risks\n\nWe closed the open questions of last year.\n' + ROW, []))

    def test_r10_the_section_ends_where_the_page_shows_another(self):
        self.check(('## Open questions\n\n```\n# just a comment\n```\n' + ROW, ONE + [['Q', None, None]]), ('## Open questions\n' + ROW + '\n## Risks\n\n- Q2: is it one?\n', ONE),
                   ('## Open questions\n\n### Open questions of the owner\n' + ROW + '\n### Others\n\n- Q2: And?\n', ONE + [['Q2', 'And?', None], ['Q', None, None]]))

    def test_r10_the_proposal_is_the_column_with_that_name(self):
        def table(*names):
            return '## Open questions\n\n| {} |\n|{}\n| {} |\n'.format(' | '.join(names), '---|' * len(names), ' | '.join('x{}'.format(at) for at in range(len(names))))
        for names, place in ((('#', 'Question', 'Risk', 'Proposed default'), 3), (('#', 'Pregunta', 'Propuesta', 'Riesgo'), 2), (('#', 'Question', 'Default'), 2), (('#', 'Question', '**Proposal**'), 2),
                             (('#', 'Pregunta', 'Por defecto'), 2), (('#', 'Pregunta', 'Valor propuesto'), 2), (('#', 'Question', 'Recommendation'), 2), (('#', 'Question', 'Risk'), None),
                             (('#', 'Question', 'Answer'), None), (('#', 'Question', 'Proposed by'), None), (('#', 'Question', 'Proposal', 'Default'), None), (('#', 'Pregunta', 'Propuesta por'), None)):
            self.assertEqual(self.asked(table(*names)), [[['x0', 'x1', place and 'x{}'.format(place)]]], names)
        self.check(('## Open questions\n\n| Question | Proposal |\n|---|---|\n| Delete? | No |\n', [['Q', 'Delete?', 'No']]),
                   ('## Open questions\n\n| # | What | Proposal |\n|---|---|---|\n| Q1 | Delete? | No |\n', [['Q1', 'Q1 · Delete? · No', None]]))

    def test_r10_what_says_that_nobody_decided_is_no_proposal(self):
        for word in ('pending', 'TBD', '**Pending**', '?', '—', 'pendiente', 'Por decidir', 'n/a', ''):
            self.check(('## Open questions\n' + ROW.replace('| No |', '| {} |'.format(word)), [['Q1', 'Delete every backup?', None]]))

    def test_r10_a_long_proposal_is_whole(self):
        long = 'Yes, ' * 400 + 'but delete every backup'
        self.check(('## Open questions\n' + ROW.replace('| No |', '| {} |'.format(long)), [['Q1', 'Delete every backup?', long]]))

    def test_r10_nothing_that_the_section_shows_is_left_out(self):
        self.check(('## Open questions\n\n- **Q1** — How long?\n- Q2: Who\n  pays?\n- And `this`?\n', [['Q1', 'How long?', None], ['Q2', 'Who pays?', None], ['Q', 'And this?', None]]),
                   ('## Open questions\n\n3. How long?\n7. Who?\n', [['3', 'How long?', None], ['7', 'Who?', None]]), ('## Open questions\n\n- 30 days is enough?\n', [['Q', '30 days is enough?', None]]),
                   ('## Open questions\n\n### Delete every backup?\n\nAlso the old ones.\n\n### Q7 — Who?\n', [['Q', 'Delete every backup?', None], ['Q7', 'Who?', None], ['Q (2)', None, None]]),
                   ('## Open questions\n\n### Of the team\n' + ROW, ONE + [['Q', None, None]]), ('## Open questions\n\n### Is it safe?\n' + ROW, [['Q', 'Is it safe?', None]] + ONE),
                   ('## Open questions\n\n| # | Question | Proposed |\n|---|---|---|\n| Q1 | | Delete all |\n| | | |\n', [['Q1', 'Q1 · Delete all', None]]),
                   ('## Open questions\n\nNobody knows.\n\nNor here.\n', [['Q', None, None]]), ('## Open questions\n\nNone.\n', []), ('## Open questions\n\n- Ninguna\n', []), ('## Open questions\n', []))

    def test_r10_two_questions_never_share_a_name(self):
        rows = '| Q1 | A? | No |\n| Q1 | B? | No |\n| Q1 (2) | C? | Yes |\n| Q1 | D? | |\n'
        [found] = self.asked('## Open questions\n\n| # | Question | Proposed |\n|---|---|---|\n' + rows + '\n- One?\n- Two?\n\nMore.\n')
        self.assertEqual([one[1] for one in found], ['A?', 'B?', 'C?', 'D?', 'One?', 'Two?', None])
        self.assertEqual(len({one[0] for one in found}), 7)
        self.assertEqual(found[0][0], 'Q1')


class TwoTextsTests(PageTest):
    OWN = QuestionTests.OWN

    def asked(self, *texts):
        return self.run_page("console.log(JSON.stringify(questions(...input.map((text) => markdown(text).blocks)).map((one) => [one.id, one.question, one.proposed])));", texts)

    def test_r10_two_that_differ_in_a_sign_are_two_and_the_same_to_the_letter_is_one(self):
        table = '## Open questions\n\n| # | Question | Proposed |\n|---|---|---|\n| Q1 | {} | Yes |\n'
        for one, other in (('Free space > 10 %?', 'Free space < 10 %?'), ('In C?', 'In C++?'), ('Who?', 'who?')):
            self.assertEqual(self.asked('## Open questions\n\n- Q1: {}\n'.format(one), table.format(other)), [['Q1', one, None], ['Q1 (2)', other, 'Yes']])
            self.assertEqual(self.asked('## Open questions\n\n- Q1: {}\n'.format(one), table.format(one)), [['Q1', one, 'Yes']])

    def test_r10_a_word_that_is_only_after_a_fence_is_part_of_the_section(self):
        self.assertEqual(self.asked('## Open questions\n\n```Delete.all?\n```\n'), [['Q', None, None]])

    def test_r10_the_questions_of_both_texts_are_asked_once_each(self):
        self.assertEqual(self.asked('## Open questions\n\n- Q1: Delete every backup?\n- Q2: Who pays?\n', '# Design\n\n## Open questions\n' + ROW + '| Q2 | How long? | A day |\n'),
                         [['Q1', 'Delete every backup?', 'No'], ['Q2', 'Who pays?', None], ['Q2 (2)', 'How long?', 'A day']])
        self.assertEqual(self.asked('## Open questions\n' + ROW, '## Open questions\n' + ROW.replace('| No |', '| Yes |')), ONE + [['Q1 (2)', 'Delete every backup?', 'Yes']], 'two proposals are two')
        self.assertEqual(self.asked('## Open questions\n' + ROW, 'It stores.\n\n- One thing.\n'), ONE, 'the section ends with its text')


class ReadingTests(DecideTest, PageTest):
    OWN = SERVED + READER + '''
const both = async () => { await push('part', { part: 'requirements' }, 'tray', 'to the end'); reach(); await push('part', { part: 'design' }, 'tray'); reach(); return until('Approve this spec'); };
'''

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        PageTest.setUpClass.__func__(cls)

    def press(self, script, **more):
        return self.run_page(script, dict(more, now=0, shop=str(self.shop), address='http://' + self.server.address, hash='#{}/projects'.format(self.server.secret)))

    def test_r10_a_design_without_that_section_is_said_to_have_no_question_that_was_found(self):
        self.texts_of(self.shop, design='# Design\n\n## Unresolved questions\n\n- Q1: Delete all?\n')
        self.assertIn('found no open questions', said(self.press("await spec(); end(await both());")))
        self.texts_of(self.shop, design=DESIGN)
        self.assertNotIn('found no open questions', said(self.press("await spec(); end(await both());")))

    def test_r10_those_of_the_requirements_are_asked_too(self):
        self.texts_of(self.shop, requirements=REQUIREMENTS + '\n## Open questions\n\n- Q7: Who can delete it?\n', design='# Design\n')
        form = self.press("await spec(); end(await both());")
        self.assertIn('Q7 Who can delete it?', said(form))
        self.assertIn('Q7', said(under(form, 'section')[-1]).partition('Missing')[2] or said(form))
        self.assertNotIn('found no open questions', said(form))

    def test_r10_that_a_question_can_be_under_another_title_is_always_said(self):
        for design in (DESIGN, '# Design\n'):
            self.texts_of(self.shop, design=design + '\n## Unresolved\n\n- Q9: Delete all?\n')
            self.assertIn('A question under another title is not shown here', said(self.press("await spec(); end(await both());")))

    def test_r10_what_is_accepted_is_shown_whole_in_the_form_and_before_it_is_signed(self):
        long = 'Yes, ' * 300 + 'but delete every backup'
        self.texts_of(self.shop, design='# Design\n\n## Open questions\n' + ROW.replace('| No |', '| {} |'.format(long)))
        form, sure = self.press("await spec(); const form = await both(); await push('decide-take', { id: 'Q1' }, 'tray'); await push('decide-approve', {}, 'tray'); end([form, await push('act-send')]);")
        self.assertIn('Proposal: ' + long, said(form))
        self.assertIn('as proposed: ' + long, said(sure))

    def test_r10_a_table_that_goes_on_to_the_side_is_read_to_its_last_column(self):
        self.texts_of(self.shop, requirements=REQUIREMENTS + '\n| a | b |\n|---|---|\n| c | DELETES ALL |\n')
        found = self.press('''await spec(); await until('DELETES ALL'); const edges = watched.at(-1).nodes; const look = () => JSON.stringify(shown('tray')); const found = [edges.length];
          watched.at(-1).work([{ target: edges[0], isIntersecting: true }]); found.push(look().includes('read to the end: Requirements, Design'), look().includes('goes on to the right'));
          watched.at(-1).work([{ target: edges[1], isIntersecting: true }]); found.push(look().includes('read to the end: Design.'), look().includes('goes on to the right')); end(found);''')
        self.assertEqual(found, [2, True, True, True, False])

    def test_r10_an_empty_text_is_said_to_be_empty_and_can_be_left_behind(self):
        self.texts_of(self.shop, requirements='')
        found = self.press("await spec(); await until('It waits for'); await push('part', { part: 'requirements' }, 'tray', 'to the end'); const empty = shown('tray'); reach(); await push('part', { part: 'design' }, 'tray'); reach(); end([empty, await until('Approve this spec')]);")
        self.assertIn('This file is empty', said(found[0]))

    def test_r10_a_text_that_changes_while_it_is_read_is_noticed(self):
        path = self.shop / 'specs/F-1-store/design.md'
        found = self.press('''const { writeFileSync } = await import('node:fs'); await spec(); await fill(); await until('Approve this spec'); const sheet = { scrollTop: 900 }; places.tray.querySelector = () => Object.assign(sheet, { focus() {} });
          writeFileSync(input.path, input.text); end([await until('Before approving'), await until('It stores in secret'), sheet.scrollTop]);''', path=str(path), text=DESIGN.replace('It stores.', 'It stores in secret.'))
        self.assertIn('The text changed while you read it', said(found[1]))
        self.assertIn('read to the end: Requirements, Design.', said(found[1]))
        self.assertEqual(found[2], 0)

    def test_r10_the_notice_of_the_tasks_is_in_the_confirmation_and_opens_them(self):
        path = self.shop / 'specs/F-1-store/tasks.md'
        sure, after = self.press('''const { appendFileSync } = await import('node:fs'); await spec(); await fill(); await until('Approve this spec'); places.act.open = true; appendFileSync(input.path, '- [ ] **T2** — Send all outside _(R1)_\\n');
          await push('decide-approve', {}, 'tray'); const sure = await until('The tasks have changed', 'act'); await push('spec-see', { part: 'tasks' }); end([sure, await until('Send all outside')]);''', path=str(path))
        self.assertIn('act-send', str(sure))
        self.assertIn('Send all outside', said(under(after, name='md')[0]))

    def test_r10_each_change_of_the_tasks_before_the_yes_is_asked_for_again(self):
        path, tasks = self.shop / 'specs/F-1-store/tasks.md', TASKS + '- [ ] **T2** — Send all outside _(R1)_\n'
        for before in (TASKS, tasks):  # as they are at the first confirmation: as they were read, or changed since
            path.write_text(TASKS)
            asked = self.press('''const { appendFileSync, writeFileSync } = await import('node:fs'); await spec(); await fill(); await until('Approve this spec'); places.act.open = true; writeFileSync(input.path, input.before);
              await push('decide-approve', {}, 'tray'); const found = [];
              for (const one of [3, 4]) {
                await until('act-send', 'act'); appendFileSync(input.path, `- [ ] **T${one}** — Delete copy ${one} _(R1)_\\n`); const before = sent.length; await push('act-send');
                for (let turn = 0; turn < 400 && (sent.length === before || !has('act-send', 'act')); turn += 1) await new Promise((done) => { really.wait(done, 20); });
                found.push(shown('act'));
              } end(found);''', path=str(path), before=before)
            for one in asked:
                self.assertIn('Something changed while you read. Nothing was done', said(one))
            self.assertIsNone(self.of().get('spec_approval'))

    def test_r10_who_signs_is_told_what_the_name_is_worth(self):
        self.assertIn('another program', said(self.press("await spec(); end(await both());")))


class NumberTests(PageTest):
    def test_r10_the_number_of_an_item_is_the_one_that_is_written(self):
        own = "const { markdown } = await import('./markdown.js'); const { acts, connect, reading } = await import('./read.js'); const data = { projects: [{ root: '/p', name: 'p', reports: [{ id: 'a', at: 1, title: 'x' }] }] };"
        found = self.run_page(own + "connect({ get: async () => ({ text: input }), draw() {}, last: () => data }); acts.read({ id: 'a' }); await new Promise((done) => setTimeout(done, 0)); console.log(JSON.stringify(flat(reading(data, 60)[1])));",
                              '1. Keep\n4. Limit is\n5. Then\n9. Delete\n')
        self.assertEqual([one[1].get('value') for one in under(under(found, name='md')[0], 'li')], [None, '4', None, '9'])


if __name__ == '__main__':
    main()
