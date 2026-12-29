"""A small project with a spec that waits for a person, and the real commands of its own SMFF, for the tests of approving, starting and
verifying from the panel (.agents/lib/panel_decide.py)."""
import json
import re
import subprocess

from panel_updates import UpdateTest

import approval  # noqa: E402

REQUIREMENTS = '# Requirements — Store\n\n### R1 — Store\n- **Pattern:** Ubiquitous\n- It SHALL store.\n'
DESIGN = '''# Design — Store

## Summary

It stores.

## Open questions

| # | Question | Proposed default |
|---|---|---|
| Q1 | How long is it **kept**? | One year |
| Q2 | Who can `delete` it? | |
'''
TASKS = '# Tasks\n\n## Phase 1 — Build\n\n- [ ] **T1** — Store it _(R1)_\n'
ANSWERS = {'Q1': True, 'Q2': 'Only its  owner,\nafter a day'}
SPEC = 'specs/F-1-store'


# After the page of test_panel_button.py: what the browser says of the end of a text, of what is written, and of a sheet that closes.
READER = r'''
const watched = [];
globalThis.IntersectionObserver = class { constructor(work) { this.work = work; this.nodes = []; watched.push(this); } observe(node) { this.nodes.push(node); } disconnect() { this.nodes = []; } };
Object.defineProperty(Real.prototype, 'isConnected', { get() { let top = this; while (top.parent) top = top.parent; return Object.values(places).includes(top); } });
const until = async (words, part = 'tray') => { for (let turn = 0; turn < 1500; turn += 1) { if (JSON.stringify(shown(part)).includes(words)) return shown(part); await new Promise((done) => { really.wait(done, 20); }); } throw new Error(`${words} never came: ${JSON.stringify(shown(part)).slice(0, 6000)}`); };
/** The end of the text that is shown comes to the screen, with the last column of its tables; or its middle. */
const reach = (whole = true) => watched.at(-1).work(watched.at(-1).nodes.map((target) => ({ target, isIntersecting: whole })));
const write = (dataset, value) => { for (const work of places.tray.heard.input) work({ target: { dataset, value } }); };
const has = (name, part = 'tray') => buttons(shown(part)).some(([, one]) => one['data-do'] === name && one['aria-disabled'] !== 'true');
const spec = async () => { await push('open', { root: input.shop }, 'view'); await push('spec', { feature: 'F-1' }, 'view'); };
/** Reads both to their end, and answers. */
const fill = async () => { await push('part', { part: 'requirements' }, 'tray', 'It SHALL store'); reach(); await push('part', { part: 'design' }, 'tray'); reach(); await push('decide-take', { id: 'Q1' }, 'tray'); write({ answer: 'Q2' }, 'Only its owner'); };
'''


class DecideTest(UpdateTest):
    def setUp(self):
        super().setUp()
        self.shop = self.small('shop', rendered=False)
        self.features(self.entry(), folder=self.shop)
        self.texts(self.shop)
        self.commit('the spec', folder=self.shop)
        self.write('home/.gitconfig', '[user]\nname = Ana Pérez\n', self.root)
        self.data()

    @staticmethod
    def entry(number=1, name='store', status='spec_ready', **more):
        return dict({'id': 'F-{}'.format(number), 'name': name, 'title': name.title(), 'status': status, 'sdd': True}, **more)

    def texts_of(self, folder, spec=SPEC, **texts):
        for name, text in texts.items():
            self.write('{}/{}.md'.format(spec, name), text, folder)

    def texts(self, folder, spec=SPEC):
        self.texts_of(folder, spec, requirements=REQUIREMENTS, design=DESIGN, tasks=TASKS)

    def look(self, key='F-1', project=None):
        """What the page is given of a spec."""
        self.data()
        return self.get('/spec', project=project or self.shop, feature=key)

    def given(self, said=None, **more):
        """What a page sends that showed both texts to their end."""
        said = (said or self.look())['decision']
        return dict({'project': str(self.shop), 'feature': 'F-1', 'digest': said['digest'], 'tasks': said['tasks'], 'read': 'requirements,design',
                     'reviewer': 'Ana Pérez', 'answers': json.dumps(ANSWERS)}, **more)

    def of(self, number='F-1', folder=None):
        """The feature as its project has it."""
        [one] = [one for one in json.loads(((folder or self.shop) / 'feature_list.json').read_text())['features'] if one['id'] == number]
        return one

    def nothing(self, why, action='approve', **given):
        """It is refused before there is a code, and the project is as it was."""
        before = self.everything(self.shop)
        self.no(why, action, given.pop('project'), **given)
        self.same(self.shop, before)

    def approved(self, **more):
        said = self.act('approve', **self.given(**more))
        self.assertEqual(said['state'], 'pass', said)

    def human(self, folder=None, number=1, **more):
        """A feature whose spec, as it is, a person approved."""
        base = (folder or self.shop) / SPEC
        return self.entry(number, spec_approval=dict({
            'spec_digest': approval.digest_from_spec_dir(base), 'task_digest': approval.task_structure_digest((base / 'tasks.md').read_bytes()),
            'reviewer': 'Ana', 'evidence_ref': 'here', 'assurance': 'declared'}, **more))

    def hooks(self, script, on_failure='error'):
        self.write('hooks/ours.sh', '#!/bin/bash\n' + script, self.shop).chmod(0o755)
        self.setting(hooks=[{'event': 'on_spec_approved', 'script': 'hooks/ours.sh', 'on_failure': on_failure, 'description': 'ours'}])

    def setting(self, folder=None, **more):
        path = (folder or self.shop) / '.agents/agentic.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), **more), indent=2))

    def older(self, name, *options):
        """The project's SMFF is of before these options."""
        path = self.shop / '.agents/lib' / name
        text = path.read_text()
        for option in options:
            self.assertIn(option, text)
            text = re.sub(re.escape(option), '--other', text)
        path.write_text(text)

    def lines(self, event):
        """The lines of the log of the project of an event."""
        path = self.shop / '.git/smff/activity.jsonl'
        return [one for one in map(json.loads, path.read_text().splitlines()) if one['event'] == event] if path.exists() else []

    @staticmethod
    def terminal(folder, *words):
        """The same command, in a terminal."""
        return subprocess.run(['bash', '.agents/bootstrap.sh', *words], cwd=str(folder), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
