"""Approving a spec and starting its feature on the page (.agents/panel/decide.js and act-decide.js), run with node against a panel that is
running and the real commands of a small project."""
from unittest import main

from panel_decisions import DESIGN, READER, REQUIREMENTS, DecideTest
from panel_page import PageTest, said, under
from test_panel_button import SERVED

START = "await spec(); await push('decide-start', {}, 'tray'); await push('act-send'); "


class ApprovingTests(DecideTest, PageTest):
    OWN = SERVED + READER

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        PageTest.setUpClass.__func__(cls)

    def press(self, script, **more):
        return self.run_page(script, dict(more, now=0, shop=str(self.shop), address='http://' + self.server.address, hash='#{}/projects'.format(self.server.secret)))

    def test_r1_r10_r12_from_reading_to_approving_and_then_apart_to_starting(self):
        first, form, sure, over, stand, sent = self.press('''await spec(); const first = await until('It waits for'); await fill(); const form = shown('tray');
          await push('decide-approve', {}, 'tray'); const sure = await push('act-send'); const over = await push('spec-see'); end([first, form, sure, over, await until('approved it as it is'), sent]);''')
        self.assertNotIn('Approve this spec', said(first), 'before both were read there is no form')
        self.assertIn('Proposal: One year', said(form))
        given = sent[0]
        self.assertEqual((given['read'], given['reviewer'], given['answers']), ('requirements,design', 'Ana Pérez', '{"Q1":true,"Q2":"Only its owner"}'))
        for word in ('Signed by Ana Pérez', 'as proposed: One year', 'Only its owner', '--spec-digest=' + given['digest'], 'Nothing starts'):
            self.assertIn(word, said(sure))
        self.assertIn('Approve the spec: approved', said(over))
        self.assertIn('Nothing is committed', said(over))
        self.assertEqual((self.of()['status'], self.of()['spec_approval']['reviewer']), ('spec_ready', 'Ana Pérez'))
        self.assertIn('Ana Pérez approved it', said(stand))
        self.assertNotIn('Approve this spec', said(stand))
        over, stand = self.press(START + "const over = await push('spec-see'); end([over, await until('its list says')]);")
        self.assertIn('Start: started', said(over))
        self.assertEqual(self.of()['status'], 'in_progress')
        self.assertIn('Started: its list says in_progress', said(stand))

    def test_r10_who_read_one_of_them_or_not_to_the_end_has_no_way_to_approve(self):
        found, sent = self.press('''const change = await import('./decide.js'); await spec(); const found = [];
          const look = () => { change.acts['decide-approve'](); found.push([has('decide-approve'), JSON.stringify(shown('tray')).includes('Approve this spec'), JSON.stringify(shown('tray')).includes('read to the end: Requirements, Design.')]); };
          await until('It SHALL store'); look(); reach(false); look(); reach(); look(); await push('part', { part: 'tasks' }, 'tray'); look();
          await push('part', { part: 'design' }, 'tray'); reach(false); look(); reach(); look(); end([found, sent]);''')
        self.assertEqual(found, [[False, False, True], [False, False, True], [False, False, False], [False, False, False], [False, False, False], [False, True, False]])
        self.assertEqual(sent, [])

    def test_r10_without_an_answer_or_a_name_it_says_what_is_missing(self):
        found, sent = self.press('''const change = await import('./decide.js'); await spec(); const found = [];
          const look = () => { change.acts['decide-approve'](); found.push([has('decide-approve'), JSON.stringify(shown('tray')).match(/Still missing: [^"]*/)?.[0] ?? null]); };
          await fill(); look(); write({ answer: 'Q2' }, '  '); look(); write({ name: 'yes' }, ''); look(); write({ answer: 'Q2' }, 'x'); write({ name: 'yes' }, 'Eva'); await push('decide-take', { id: 'Q1' }, 'tray'); look(); end([found, sent]);''')
        self.assertEqual(found, [[True, None], [False, 'Still missing: an answer to Q2.'], [False, 'Still missing: an answer to Q2, your name.'], [False, 'Still missing: an answer to Q1.']])
        self.assertEqual([one for one in sent if 'codes' in one], [])

    def test_r10_a_text_that_changed_is_read_again_from_its_beginning(self):
        self.write('ran.sh', 'true')
        path = self.shop / 'specs/F-1-store/design.md'
        refused, again, sent = self.press('''const { writeFileSync } = await import('node:fs'); await spec(); await fill(); writeFileSync(input.path, input.text); await push('decide-approve', {}, 'tray');
          const refused = await until('changed after you read them', 'act'); await push('act-close'); await until('Before approving'); await push('part', { part: 'design' }, 'tray', 'Before approving'); const again = await until('It stores in secret'); end([refused, again, sent]);''',
                                          path=str(path), text=DESIGN.replace('It stores.', 'It stores in secret.'))
        self.assertNotIn('act-send', str(refused))
        self.assertIn('read to the end: Requirements, Design.', said(again))
        self.assertEqual([one for one in sent if 'codes' in one], [])
        self.assertNotIn('spec_approval', self.of())

    def test_r10_the_place_in_the_text_stays_when_a_confirmation_is_left(self):
        same = self.press('''await spec(); await fill(); await push('decide-approve', {}, 'tray'); const seen = () => under_(places.tray); const under_ = (node) => node.given?.class?.startsWith('body') ? node : (node.c || []).map(under_).find(Boolean);
          const before = seen(); await push('act-close', {}, 'act', 'Signed by'); await until('Approve this spec'); await new Promise((done) => { really.wait(done, 600); }); end([before === seen(), has('decide-approve')]);''')
        self.assertEqual(same, [True, True])

    def test_r10_when_what_had_the_focus_is_gone_the_text_that_is_shown_has_it(self):
        moved = self.press('''await spec(); await until('It SHALL store'); const moves = []; const other = { closest: () => null }; document.body = { closest: () => null }; places.tray.querySelector = (which) => ({ focus: () => moves.push(which) });
          const go = async (active) => { document.activeElement = active; moves.length = 0; await push('part', { part: 'design' }, 'tray'); await new Promise((done) => { really.wait(done, 100); }); return [...moves]; };
          end([await go(document.body), await go(other)]);''')
        self.assertEqual(moved, [['.parts [aria-pressed=true]'], []])

    def test_r20_the_focus_stays_in_the_form_while_its_proposals_are_accepted(self):
        """What stays is known by its place among those without a key: what goes away has one, or the focus would go with it."""
        self.texts_of(self.shop, design=DESIGN.rstrip('\n') + '\n| Q3 | And then? | Nothing |\n')
        before, one, asked = self.press('''await spec(); await push('part', { part: 'requirements' }, 'tray', 'It SHALL store'); reach(); await push('part', { part: 'design' }, 'tray'); reach();
          const loose = (tree) => tree[1]?.class === 'asked form' ? tree.slice(2).filter((one) => !one[1]['data-key']).map((one) => one[0]) : tree.slice(2).filter(Array.isArray).map(loose).find(Boolean); await until('Approve this spec');
          const taken = []; document.querySelector = (which) => ({ focus: () => taken.push(which) }); const before = loose(shown('tray')); await push('decide-all', {}, 'tray'); await new Promise(setImmediate);
          end([before, loose(shown('tray')), taken]);''')
        self.assertIn('ol', before)
        self.assertEqual(one, before)
        self.assertEqual(asked, ['.form [data-do=decide-take]'], 'the button that accepted them all is gone')

    def test_r12_back_from_a_confirmation_the_way_to_start_is_what_is_seen(self):
        top = self.press('''await spec(); await fill(); const sheet = { scrollTop: 900 }; const title = { focus() { this.has = true; } }; await push('decide-approve', {}, 'tray'); await push('act-send');
          places.tray.querySelector = (which) => ({ '.sheet': sheet, '.title': title })[which] || { focus() {} }; await push('spec-see'); await until('approved it as it is'); end([sheet.scrollTop, title.has]);''')
        self.assertEqual(top, [0, True])

    def test_r10_what_cannot_be_seen_in_a_text_is_said_before_it_is_approved(self):
        self.texts_of(self.shop, requirements=REQUIREMENTS + '\nSee ![a drawing](secret-place.png) and [this](file:hidden-place).\n\n```sh rm -rf\nls\n```\n\n| a |\n|---|\n| one | and the rest |\nx\u200by\n')
        found = self.press("await spec(); end(await until('It waits for'));")
        self.assertIn('The texts have 1 character that cannot be seen', said(found))
        left = under(found, name='left')[0]
        self.assertEqual([said(one) for one in under(left, 'li')], ['secret-place.png', 'file:hidden-place', 'and the rest'])

    def test_r10_nothing_of_a_spec_becomes_markup_and_its_first_heading_is_seen(self):
        bad = '<img src=x onerror=alert(1)>'
        self.texts_of(self.shop, design='# {0}\n\n## Open questions\n\n| # | Question | Default |\n|---|---|---|\n| Q1 | {0} | {0} |\n'.format(bad))
        form = self.press("await spec(); await push('part', { part: 'requirements' }, 'tray', 'It SHALL store'); reach(); await push('part', { part: 'design' }, 'tray'); reach(); end(await until('Approve this spec'));")
        self.assertEqual(under(form, 'img'), [])
        self.assertEqual(said(form).count(bad), 5, 'its heading, its table and the form')

    def test_r11_with_a_team_policy_there_is_no_form_but_who_and_how(self):
        self.write('.agents/team-policy.json', (self.shop / 'docs/team-policy/example.json').read_text(), self.shop)
        self.setting(team_policy='.agents/team-policy.json')
        found = self.press("await spec(); await until('team policy'); reach_ = watched.length; end([shown('tray'), watched.length]);".replace('reach_ = watched.length; ', ''))
        text = said(found[0])
        for word in ('The roles maintainer, human-reviewer can approve.', 'workflow-approve --feature-id=F-1 --reviewer=NAME --role=maintainer', 'in a terminal'):
            self.assertIn(word, text)
        self.assertNotIn('Before approving', text)
        self.assertEqual(found[1], 0)

    def test_r10_one_with_an_older_smff_is_told_to_update_it_first(self):
        self.older('workflow_cli.py', '--spec-digest')
        found = self.press("await spec(); end(await until('older than this'));")
        self.assertIn('Update the framework first', said(found))
        self.assertNotIn('Before approving', said(found))

    def test_r12_why_the_project_refuses_is_shown_in_its_own_words(self):
        self.features(self.human(), self.entry(2, 'other', 'in_progress'), folder=self.shop)
        over = self.press(START + "end(await until('Checked now: the project is as it was', 'act'));")
        self.assertIn('Start: it failed', said(over))
        self.assertIn('[FAIL] workflow: maxConcurrent', said(under(over, 'pre')[0]))
        self.assertNotIn('started', said(over))

    def test_r12_when_its_hook_fails_the_page_says_that_it_started_and_what_to_do(self):
        self.features(self.human(), folder=self.shop)
        self.hooks('echo "no room left"; exit 4\n')
        over, stand = self.press(START + "await until('no room left', 'act'); const over = await push('spec-see'); end([over, await until('no room left')]);")
        self.assertIn('until somebody decides to go on', said(stand))
        text = said(over)
        for word in ('Start: started, but its hook failed', 'on_spec_approved', 'no room left', 'workflow-recover --feature-id=F-1 --event=on_spec_approved --authorized-by=NAME'):
            self.assertIn(word, text)
        self.assertNotIn('Checked now', text)

    def test_r12_a_hook_that_may_fail_is_told_too(self):
        self.features(self.human(), folder=self.shop)
        self.hooks('echo "remember the keys"; exit 4\n', 'warn')
        over = self.press(START + "end(await until('lets it go on', 'act'));")
        self.assertIn('Start: started', said(over))
        self.assertIn('Its hook on_spec_approved failed', said(over))


if __name__ == '__main__':
    main()
