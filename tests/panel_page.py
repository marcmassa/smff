"""The files of the page (.agents/panel/) run with bun, or with node, on a page that is not a browser, for the tests of what they draw."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from panel_support import ROOT

import panel_measures  # noqa: E402
import panel_model  # noqa: E402
import panel_swarm  # noqa: E402

NODE = shutil.which('bun') or shutil.which('node')  # both run the page the same
if not NODE:  # tests/run-suites.sh shows this line
    print('SKIPPED: the tests of what the page draws. Neither bun nor node is on this machine.')
PAGE = r'''
import { readFileSync } from 'node:fs';
if (!globalThis.navigator?.language) Object.defineProperty(globalThis, 'navigator', { value: { languages: ['en'] }, configurable: true, writable: true }); // bun says none
globalThis.Node = class { };
class Element extends Node {
  constructor(tag) { super(); Object.assign(this, { tag, given: {}, c: [], dataset: {}, style: { setProperty: (name, value) => { this.given[name] = String(value); } } }); }
  setAttribute(name, value) { this.given[name] = String(value); if (name.startsWith('data-')) this.dataset[name.slice(5)] = String(value); }
  getAttribute(name) { return this.given[name] ?? null; }
  append(...more) { this.c.push(...more); }
  querySelector() { return { focus() {} }; }
  showModal() { this.open = true; }
  close() { if (this.open) { this.open = false; for (const work of [...this.heard?.close || []]) work(); } } // what is not open says nothing
  addEventListener(name, work, how) {
    const all = (this.heard ??= {})[name] ??= [];
    const heard = how?.once ? (event) => { all.splice(all.indexOf(heard), 1); work(event); } : work;
    all.push(heard);
  }
}
class Text extends Node { constructor(said) { super(); this.said = String(said); } }
const kept = {};
const tray = new Element('dialog');
globalThis.document = { documentElement: {}, createElement: (tag) => new Element(tag), createElementNS: (_, tag) => new Element(tag),
  createTextNode: (said) => new Text(said), getElementById: () => tray, querySelector: () => null };
globalThis.innerWidth = 1440;
globalThis.CSS = { escape: String };
globalThis.matchMedia = () => ({ matches: true, addEventListener() {} });
globalThis.localStorage = { getItem: (name) => kept[name] ?? null, setItem: (name, said) => { kept[name] = said; } };
const flat = (node) => (node instanceof Text ? node.said : [node.tag, node.given, ...node.c.map(flat)]);
const input = JSON.parse(readFileSync(0, 'utf8'));
'''


def under(tree, tag=None, name=None):
    """Every element of a tree with this tag, or with this class."""
    if isinstance(tree, str):
        return []
    found = [tree] if tree[0] == tag or name and name in tree[1].get('class', '').split() else []
    return found + [one for child in tree[2:] for one in under(child, tag, name)]


def said(tree):
    return tree if isinstance(tree, str) else ''.join(map(said, tree[2:]))


@unittest.skipUnless(NODE, 'neither bun nor node')
class PageTest(unittest.TestCase):
    OWN = ''  # what the script of each test begins with, after the page

    @classmethod
    def setUpClass(cls):
        there = tempfile.TemporaryDirectory()
        cls.addClassCleanup(there.cleanup)
        cls.folder = Path(there.name)
        for path in (ROOT / '.agents/panel').glob('*.js'):
            shutil.copy(str(path), there.name)
        for name in ('measures', 'orders', 'create'):
            shutil.copytree(str(ROOT / '.agents' / name), str(cls.folder / name))
        (cls.folder / 'package.json').write_text('{"type": "module"}')

    def run_page(self, script, given=None):
        (self.folder / 'test.js').write_text(PAGE + self.OWN + script, encoding='utf-8')
        done = subprocess.run([NODE, 'test.js'], cwd=str(self.folder), input=json.dumps(given).encode(), timeout=60,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(done.returncode, 0, done.stderr.decode())
        return json.loads(done.stdout.decode())


# What the tests of the line and of the agents begin with: `show` draws a view of the answers after some acts.
VIEWS = r'''
Object.defineProperty(globalThis, 'navigator', { value: { languages: [input?.language || 'en'] }, configurable: true });
const place = await import('./place.js');
const player = await import('./play.js');
const line = await import('./line.js');
const team = await import('./agents.js');
const sums = await import('./measures/measures.js');
const parts = await import('./modules.js');
const chart = await import('./chart.js');
const { STAGES } = await import('./projects.js');
Date.now = () => (input?.now || 0) * 1000;
globalThis.cancelAnimationFrame = () => {};
const say = (value) => { team.stop(); parts.stop(); console.log(JSON.stringify(value)); };
const page = { get: async (path) => input[path.slice(1).split('?')[0]], draw() {}, ask() {} };
Object.assign(player.page, page);
/** What each view shows of the answers, after the acts. */
async function show(view, ...acts) {
  const { draw, ask, acts: all } = { line: { ...line, draw: line.line, ask: line.history }, agents: { ...team, draw: team.agents, ask: team.swarm },
    measures: { ...sums, draw: sums.measures, ask: sums.numbers }, modules: { ...parts, draw: parts.modules, ask: parts.catalogue } }[view];
  const drawn = () => draw(input.data, input.now).map(flat);
  await ask(input.data, input.now);
  drawn();
  for (const [name, given] of acts) {
    all[name](given || {});
    if (view === 'agents') await ask(input.data, input.now);
    drawn();
  }
  return ['div', {}, ...drawn()];
}
'''


def answers(now, *raws, day=None, language='en', modules=None):
    """What the server gives the page of these projects, by the same functions."""
    data, by_root = [], {one['root']: one for one in raws}
    for one in raws:
        data.append(dict({name: one[name] for name in ('root', 'name', 'main', 'features', 'branches', 'verifications', 'clis')}, past=1, marks={'measures': 1},
                         moments=panel_model.moments(one), overview=panel_model.overview(one, now)))
    return {'now': now, 'language': language, 'data': {'projects': data}, 'modules': modules,
            'measures': {'projects': [panel_measures.of(one['root'], one) for one in raws]},
            'line': {'projects': [{'root': one['root'], 'timeline': panel_model.timeline(one)} for one in raws]},
            'agents': {'projects': [dict(root=root, **one) for root, one in panel_swarm.daily(by_root, day, now).items()]}}


def drawing(tree):
    """The path of the first icon of a tree."""
    return under(tree, 'path')[0][1]['d']
