"""The page itself (.agents/panel/app.js and act.js), run with node against a panel that is running: from the button of a project to
undoing its update, with the requests and the fields of both sides as they are."""
import json
from unittest import main

from panel_page import PageTest, said, under
from panel_support import picture
from panel_updates import CHANGED, SETTINGS, UpdateTest
from test_panel_first import DOCUMENT

OURS, KEPT = 'docs/quality-checks.md', 'docs/factory.md'
SERVED = 'const really = { fetch: globalThis.fetch, wait: globalThis.setTimeout };\n' + DOCUMENT + r'''
Date.now = () => Math.round(performance.timeOrigin + performance.now());
globalThis.setTimeout = (work, wait) => really.wait(work, wait / 10);
globalThis.requestAnimationFrame = (work) => setImmediate(work);
const sent = [];
globalThis.fetch = (path, { headers, ...given }) => {
  if (given.method === 'POST') sent.push(JSON.parse(given.body));
  return really.fetch(input.address + path, { ...given, headers: { ...headers, Origin: input.address } });
};
await import('./app.js');
const buttons = (tree) => (Array.isArray(tree) ? [...(tree[0] === 'button' ? [tree] : []), ...tree.slice(2).flatMap(buttons)] : []);
/** Presses, by its name and what it is of, a button that is seen in a part of the page, once it is there and the page says `words`; and gives what was seen. */
async function push(name, given = {}, part = 'act', words = '') {
  for (let turn = 0; turn < 2000; turn += 1) {
    const there = buttons(shown(part)).find(([, one]) => one['data-do'] === name && one['aria-disabled'] !== 'true' && Object.entries(given).every(([key, value]) => one[`data-${key}`] === value));
    const before = shown(part);
    if (there && JSON.stringify(before).includes(words)) {
      const dataset = Object.fromEntries(Object.entries(there[1]).filter(([key]) => key.startsWith('data-')).map(([key, value]) => [key.slice(5), value]));
      heard.click[0]({ target: { closest: () => ({ dataset }) } });
      return before;
    }
    await new Promise((done) => { really.wait(done, 20); });
  }
  throw new Error(`${name} never came: ${JSON.stringify(shown(part)).slice(0, 3000)}`);
}
const end = (value) => { console.log(JSON.stringify(value)); process.exit(0); };
'''


class ButtonTests(UpdateTest, PageTest):
    OWN = SERVED

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        PageTest.setUpClass.__func__(cls)

    def press(self, script, **more):
        return self.run_page(script, dict(more, now=0, address='http://' + self.server.address, hash='#{}/projects'.format(self.server.secret)))

    def test_r1_r4_r5_r6_r7_from_the_button_of_two_projects_to_undoing_with_every_byte(self):
        shop, clinic = self.small('shop'), self.small('clinic', rendered=False)
        (shop / SETTINGS).write_text('{"model": "ours"}\n')
        for name in (OURS, KEPT):
            self.edit(shop, name)
        before = [self.everything(one) for one in (shop, clinic)]
        still = [picture(one) for one in (shop, clinic)]
        plan, sure, sent = self.press('''await push('act-pick', {}, 'view'); await push('act-behind'); await push('act-look'); const plan = await push('act-plan'); const sure = await push('act-send');
          await push('act-update'); end([plan, sure, sent]);''')
        self.assertEqual([one.get('action', 'run') for one in sent], ['plan', 'plan', 'run', 'update', 'update'], 'the last press only asks for a confirmation')
        self.assertIn(SETTINGS, said(self.press('''await push('act-project', { root: input.shop }, 'view'); end(await push('act-update'));''', shop=str(shop))))
        self.assertEqual([picture(one) for one in (shop, clinic)], still, 'nothing changed until now')
        self.assertIn('--render --json', said(sure))
        result, sent = self.press('''await push('act-pick', {}, 'view'); await push('act-behind'); await push('act-look'); await push('act-update'); await push('act-send');
          end([await push('act-project', { root: input.shop }, 'act', '2 of 2'), sent]);''', shop=str(shop))
        self.assertEqual([one.get('action', 'run') for one in sent], ['update'] * 4 + ['run'])
        parts = {said(under(one, 'h3')[0]): said(one) for one in under(result, name='part')}
        self.assertEqual([('accepts its version' in parts[name], OURS in parts[name], SETTINGS in parts[name]) for name in ('shop', 'clinic')], [(True,) * 3, (True, False, False)])
        self.assertIn('new in SMFF', (shop / CHANGED).read_text())
        seen, sure, undo, last = self.press('''await push('open', { root: input.shop }, 'view'); await push('act-project', { root: input.shop }, 'view'); await push('act-file', { path: input.ours }); const seen = await push('act-take', { path: input.ours });
          const sure = await push('act-send'); await push('act-file', { path: input.kept }); await push('act-keep', { path: input.kept }); await push('act-send');
          await push('act-undo'); const undo = await push('act-send'); end([seen, sure, undo, await push('act-project')]);''', shop=str(shop), ours=OURS, kept=KEPT)
        self.assertIn('ours', said(under(seen, name='diff')[0]))
        for path in (CHANGED, SETTINGS, OURS):
            self.assertIn(path, [said(one) for one in under(undo, 'li')])
        self.assertNotIn(KEPT, said(undo))
        self.assertIn('done', said(under(last, name='strong')[0]))
        now = self.everything(shop)
        kept = json.loads((shop / '.harness/installed.json').read_text())['files'][KEPT]['ownership']
        self.assertEqual((kept, {name for name in {*before[0], *now} if before[0].get(name) != now.get(name)}), ('seed', {'.harness/installed.json'}), 'the choice to keep it stays')
        self.press('''await push('open', { root: input.clinic }, 'view'); await push('act-project', { root: input.clinic }, 'view'); await push('act-undo'); await push('act-send'); await push('act-project'); end(0);''', clinic=str(clinic))
        self.same(clinic, before[1])


if __name__ == '__main__':
    main()
