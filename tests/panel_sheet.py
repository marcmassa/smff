"""The sheet of what the person asks SMFF to do (.agents/panel/act.js), run with node, and what the server answers it, for its tests. Only a button
that is drawn can be pressed here."""
from panel_page import PageTest
from panel_support import NOON

SHEET = r'''
Object.defineProperty(globalThis, 'navigator', { value: { languages: [input?.language || 'en'] }, configurable: true });
globalThis.setTimeout = (work) => setImmediate(work);
globalThis.requestAnimationFrame = (work) => setImmediate(work);
const heard = {};
globalThis.addEventListener = (name, work) => { (heard[name] ??= []).push(work); };
/** What the browser says of a press, before the page is told of the button. */
const feel = (type, more = {}) => { for (const work of heard[type] || []) work({ type, timeStamp: performance.now(), ...more }); };
document.activeElement = null;
const act = await import('./act.js');
const calls = [];
const data = { projects: input.projects, actions: input.actions || [] };
const page = { last: () => data, draw() {}, ask() { calls.push(['data']); }, tell: async (path, body) => {
  const name = body ? (body.codes ? 'run' : `${body.action} ${body.project}`) : decodeURIComponent(path.replaceAll('+', ' '));
  calls.push(body ? [body.codes ? 'run' : 'confirm', body] : [name]);
  const list = input.replies[name] || [{ why: 'gone' }];
  if (list[0] === 'never') await new Promise(() => {});
  return structuredClone(list.length > 1 ? list.shift() : list[0]);
} };
act.connect(page);
const drawn = () => structuredClone(['div', {}, ...act.acting(input.now).map(flat)]);
const settled = async () => { for (let turn = 0; turn < 60; turn += 1) await new Promise((done) => { setImmediate(done); }); };
const buttons = (tree) => (Array.isArray(tree) ? [...(tree[0] === 'button' ? [tree] : []), ...tree.slice(2).flatMap(buttons)] : []);
/** Presses what is on the page: in the sheet, or in `where`. */
async function push(name, given = {}, where = drawn()) {
  const there = buttons(where).find(([, one]) => one['data-do'] === name && one['aria-disabled'] !== 'true' && Object.entries(given).every(([key, value]) => one[`data-${key}`] === value));
  if (!there) throw new Error(`${name} is not on the page`);
  act.acts[name](Object.fromEntries(Object.entries(there[1]).filter(([key]) => key.startsWith('data-')).map(([key, value]) => [key.slice(5), value])));
  await settled();
}
const open = async (root) => { await push('act-project', { root }, flat(act.offer(data.projects.find((one) => one.root === root)))); };
/** All those behind, chosen in the sheet of several, and their plans. */
const chosen = async () => { await push('act-pick', {}, flat(act.several(data.projects))); await push('act-behind'); await push('act-look'); };
const say = (value) => console.log(JSON.stringify(value));
'''
SHOP, CLINIC, BANK = '/p/shop', '/p/clinic', '/p/bank'
RELEASE, PLAN = '/cache/release', 'a' * 64


def names(*paths):
    return [{'path': path, 'shown': path} for path in paths]


def project(root, state='behind'):
    return {'root': root, 'name': root.split('/')[-1], 'framework': {'state': state}}


def look(root, **more):
    """What `/plan` says of a project."""
    files = dict({'change': names('docs/a.md'), 'new': [], 'gone': [], 'different': []}, **more.pop('files', {}))
    return {'said': dict({'project': root, 'open': [], 'why': None, 'said': None, 'commit': 'c', 'release': RELEASE, 'plan': PLAN, 'files': files,
                          'clis': [], 'edited': [], 'notes': [], 'from': '1.0', 'to': '1.1'}, **more)}


def now(root, last=None, different=(), **more):
    """What `/update` says of a project."""
    return {'said': dict({'project': root, 'open': [], 'why': None, 'said': None, 'release': RELEASE, 'last': last, 'different': list(different)}, **more)}


def done(name='1.1-aaa', at=NOON, state='complete', files=('docs/a.md',), generated=(), accepted=(), through=None):
    return {'id': name, 'through': through or name, 'shown': name, 'state': state, 'at': at, 'from': '1.0', 'to': '1.1', 'files': names(*files),
            'generated': names(*generated), 'accepted': names(*accepted)}


def differs(path, reason='changed locally', take=True, keep=True):
    return {'path': path, 'shown': path, 'reason': reason, 'take': take, 'keep': keep}


def ready(code, words='update-apply', **more):
    return {'said': dict({'code': code, 'command': 'bash /smff/bootstrap.sh ' + words, 'text': '', 'minutes': 15, 'runs': False, 'open': []}, **more)}


def ended(code, root, action='update', state='pass', result=None, **more):
    return {'said': dict({'id': code, 'action': action, 'project': root, 'feature': None, 'state': state, 'why': None, 'since': NOON, 'seconds': 2, 'pid': 1,
                          'open': [], 'command': 'bash /smff/bootstrap.sh ' + action, 'output': '', 'result': result}, **more)}


def applied(**more):
    return dict({'applied': '1.1-aaa', 'changed': 1, 'conflicts': [], 'backup': '.harness/backups/1.1-aaa',
                 'rendered': {'clis': [], 'changed': [], 'replaced': []}, 'version': {'accepted': True, 'said': 'installed: 1.1'}}, **more)


class SheetTest(PageTest):
    OWN = SHEET

    def sheet(self, script, replies, *projects, **given):
        found = {}
        for root in projects or (SHOP,):
            found.update({'/plan?project=' + root: [look(root)], '/update?project=' + root: [now(root)], 'update ' + root: [ready('code' + root)],
                          '/action?id=code' + root: [ended('code' + root, root, result=applied())]})
        found['run'] = [{'said': {}}]
        found.update(replies)
        return self.run_page(script, dict({'now': NOON + 9, 'projects': [project(root) for root in projects or (SHOP,)], 'replies': found}, **given))

    @staticmethod
    def sent(calls, kind):
        return [one[1] for one in calls if one[0] == kind]
