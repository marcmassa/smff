// The view that creates a project. The server knows the step by the files; here is only what the person writes.
import { called, doing, going, lasting, nameOf, others, theirs } from '../act-known.js';
import { long, p, pill, plain, pre, typed, unseen } from '../act-parts.js';
import { decide } from '../act.js';
import { copier, left, reason } from '../add.js';
import { chip, el, fold, icon, remark } from '../draw.js';
import { page, plug, waiting } from '../play.js';
import { drawing, kept, noticed } from '../read.js';
import { clock, dayOf, say } from '../text.js';
import { TEXT } from './text-create.js';

const STEPS = ['folder', 'brief', 'agree', 'rest', 'finish'];
const MINUTES = 20;

const form = { name: '', words: '' };
const drafts = {}; // folder -> what is written or chosen there
let [told, listed, work] = [{ projects: [], programs: [] }, 0, null];
let [shown, one, round] = [null, null, null]; // the folder on show, or null for the form; what is said of it; the last questions
let [place, answer, text] = [null, null, null]; // `place` is {} while it is looked at
let [mine, sent, turn, last] = [null, false, 0]; // what an order of here was given; nothing can be pressed yet; another when a field begins empty again

const draft = () => (drafts[shown] ??= {});
const ours = () => work?.projects.find(({ root }) => root === shown);
const latest = () => ours()?.orders[0];
const runs = (order) => order?.left || order?.state === 'running';

async function list() {
  listed = Date.now();
  told = await page.get('/create') || told;
  page.draw();
}

/** Asks for what is shown, the orders first: a step is never older than the order that made it. */
async function refresh() {
  const [own, root] = [round = {}, shown];
  const orders = await page.get('/orders');
  const said = root && await page.get(`/create?project=${encodeURIComponent(root)}`);
  if (own !== round) return;
  work = orders || work || { clis: {}, projects: [] };
  if (mine?.folder && last !== latest()?.id) mine.folder = ''; // another page sent one
  if (said) [one, told] = [said.projects[0], { ...said, projects: told.projects }];
  const order = root && latest();
  if (order && !runs(order) && answer?.id !== order.id) {
    const its = await page.get(`/order?project=${encodeURIComponent(root)}&id=${encodeURIComponent(order.id)}`);
    if (own !== round) return;
    if (its) answer = { id: its.id, text: its.text, body: its.reply && drawing(its.reply, ' ') };
    if (its?.reply) noticed(order.id);
  }
  [round, sent] = [null, false];
  page.draw();
}

function show(root) {
  if (root !== shown) [shown, one, answer, text] = [root, null, null, null];
  listed = 0;
  location.hash = `${location.hash.split('/')[0]}/create`;
  scrollTo(0, 0);
  refresh();
  requestAnimationFrame(() => document.querySelector('.create .title')?.focus({ preventScroll: true }));
}

const usable = () => Object.keys(work?.clis || {}).filter((cli) => work.clis[cli].may.includes('write'));
const cliOf = () => [draft().cli, latest()?.cli, ...usable()].find((cli) => usable().includes(cli));
const named = (cli) => say(`cli.${cli}`);
const program = (name) => name.replace('cli', 'CLI').replace('code', 'Code').replace('-', ' ').replace(/\b[a-z]/g, (first) => first.toUpperCase());
const missing = () => Object.entries(work?.clis || {}).map(([cli, { why, lacks }]) => remark('unknown', say(`cli.${why || 'old'}`, { cli: named(cli), lacks: lacks.join(', ') })));
const because = (why) => reason(why === 'silent' ? 'slow' : why);
const lacking = (all) => el('p.by', { role: 'status' }, all.length > 0 && say('lacks', { what: all.map((each) => say(each === 'words' ? 'lacks.text' : `create.lacks.${each}`)).join(', ') }));
const button = (act, main, off, ...said) => pill(act, { class: main ? 'pill main' : 'pill', 'aria-disabled': Boolean(off || sent) || null }, said);
const again = () => button('create-look', true, false, say('act.again'));
const part = (key, ...inside) => el('section.do', { 'data-key': key }, el('h3', say(`create.${key}`)), inside);
const field = (key, value, rows, why) => el('div.field', el('label', { for: `create-${key}` }, say(`create.${key}`)),
  el(rows ? 'textarea' : 'input', { id: `create-${key}`, 'data-key': `${key}-${shown}-${turn}`, 'data-create': key, 'aria-describedby': why && `create-${key}-why`, rows, autocomplete: 'off', value: rows ? null : value }, rows && value),
  why && el('p.by', { id: `create-${key}-why` }, say(why)));
const choice = (key, act, all, on, name, off) => el('div.field', { role: 'group', 'aria-labelledby': key }, el('p.strong', { id: key }, say(key)), el('div.chips', all.map((each) => chip(act, on.includes(each), { 'data-key': each, 'data-id': each, disabled: off }, name(each)))));

const looking = () => place && !place.why && !place.folder;
const holder = () => form.holder ?? (theirs().at(-1)?.root.replace(/\/[^/]*$/, '') || '/');
const where = () => `${holder().trim().replace(/\/+$/, '')}/${form.name.trim()}`;
// The server takes 40,000 bytes, and an order has more around them.
const lacks = () => [!form.name.trim() && 'name', !form.words.trim() && 'words', (new Blob([form.words]).size > 40000 || long(form.words + ' '.repeat(6000))) && 'long'].filter(Boolean);
const warned = ({ warn, left: cut }) => [warn && remark('warn', say(`create.warn.${warn}`)), cut.map((each) => remark('warn', say('create.cut'), ' ', el('code', plain(each))))];

const writing = () => el('article.sheet', { 'data-key': 'new' }, el('h2.title', { tabindex: -1 }, say('view.create')), el('section.form.write', p('create.say'), field('name', form.name), field('holder', holder()),
  el('div.field', { role: 'status' }, place && (place.why ? remark('stop', ['gone', 'closed'].includes(place.why) ? say('create.holder.why') : because(place.why)) : looking() && say('live.reading'))), field('words', form.words, 6, 'create.words.why'),
  el('div.asked', usable().length ? p('create.cost', { cli: usable().map(named).join(' / ') }) : work ? [missing(), p('create.without')] : p('live.reading')),
  lacking(lacks()), button('create-send', true, lacks().length || !work || looking(), say('act.name.create'), '…')));

function way(step) {
  const at = step === 'done' ? STEPS.length : STEPS.indexOf(step);
  return at > 0 && el('ol.way', STEPS.map((name, index) => el('li', { 'aria-current': index === at ? 'step' : null }, el('i', index < at ? '✓' : index + 1), say(`create.step.${name}`))));
}

/** The text of the server, byte by byte, and after it only a change. */
function ordered(words) {
  const { step, can, order, change } = one;
  const [last, cli] = [latest(), cliOf()];
  const more = step !== 'brief' && last?.session && last.cli === cli;
  const action = more ? 'order-more' : 'order';
  const parts = words === undefined ? [order] : more ? [change] : [order, change];
  const given = { may: 'write', minutes: String(MINUTES), text: parts.join('\n\n') + (words || '') };
  return parts.every(Boolean) && can.includes(action) && { action, seen: { cli, place: nameOf(shown), fresh: more && last.new }, given: more ? { order: last.id, ...given } : { cli, folder: shown, feature: '', ...given } };
}
const large = ({ action, given }) => long({ action, project: shown, ...given });
const stops = (order, words) => !order || large(order) || !ours()?.folders.length || words?.trim() === '';

const halted = () => one.why?.startsWith('begins'); // a setting up was cut: no order is sent
function ordering(words) {
  const [order, act, name] = [ordered(words), ...(words === undefined ? ['create-order', 'act.name.order'] : ['create-change', 'create.do.change'])];
  if (halted()) return p('create.begins.why');
  if (!usable().length) return missing();
  if (!order) return null;
  return [usable().length > 1 && choice('write.cli', 'create-cli', usable(), [order.seen.cli], named), !ours()?.folders.length && p('live.reading'), large(order) && remark('warn', say('reply.long')),
    button(act, words?.trim() !== '', stops(order, words), say(name), '…')];
}

/** Where the last order has `what`, which tells its step: how it ended is not said in the next one. */
const asked = (what) => (what && answer?.text && answer.id === latest()?.id ? answer.text.indexOf(what) : -1);
const spoke = (order, open) => order && [(['brief', 'finish'].includes(one.step) || asked(one.order?.slice(0, 60)) >= 0 || one.step === 'agree' && asked(one.change) >= 0) && (order.state !== 'pass' ? remark('warn', say(`state.${order.state}`), '. ', say('create.stays')) : one.left && remark('warn', say('create.half'))),
  answer?.id === order.id && answer.body && el('details', { 'data-key': 'answer', open: open && !answer.body.isConnected }, el('summary', icon('open'), say('order.answer')), kept(answer.body))];
const chosen = () => one.clis?.split(',') || draft().clis || told.programs.filter((name) => name.startsWith(latest()?.cli)); // claude is claude-code there
const signed = () => draft().by ?? told.name ?? '';
const lost = () => (latest()?.state !== 'pass' && asked(one.change) >= 0 ? answer.text.slice(asked(one.change) + one.change.length) : ''); // of a change that failed
const changed = () => draft().change ?? (one.signed ? say('create.line') : lost());
const faults = () => one.faults.length > 0 && p('create.faults', { what: plain(one.faults.map((each) => each.join(' ').trim()).join(', ')) });
const commit = () => one.commit && [p('create.commit'), typed(one.commit), copier(one.commit, true)];

const views = {
  brief: (order) => part('brief', spoke(order), ordering()),
  agree(order) {
    if (text?.digest !== one.digest) text = { digest: one.digest, body: drawing(one.page, ' '), order: order?.id, changed: text?.order === order?.id && Boolean(text) };
    return [part('read', !one.signed && !/^\s*<!--\s*smff:write\s+Who agreed/m.test(one.page) && remark('warn', say('create.again')), text.changed && remark('warn', say('decide.changed')), unseen(one.hidden)), kept(text.body), fold('raw', say('create.raw'), pre(one.page)), spoke(order, true),
      (!one.signed || one.change) && el('section.asked.form', { 'data-key': 'sign' }, one.signed ? remark('warn', say('create.signed')) : [field('by', signed()), lacking(signed().trim() ? [] : ['name']), button('create-agree', !changed().trim(), !signed().trim(), say('act.name.create-agree'), '…')]),
      el('section.form.write.further', { 'data-key': 'change' }, one.change && field('change', changed(), 4), ordering(changed()))];
  },
  rest: (order) => part('rest', spoke(order), !one.left && faults(), ordering()),
  finish(order) {
    const old = one.old && one.order;
    const { state } = lasting().filter(({ project, action }) => project === shown && action === 'create-finish').at(-1) || {};
    return part('finish', ['fail', 'limit', 'lost'].includes(state) && !one.clis && remark('warn', say('create.failed')), spoke(order), one.old && remark('warn', say('create.old')), old && ordering(), choice('create.clis', 'create-program', told.programs, chosen(), program, Boolean(one.clis)), one.clis && p('create.same'), lacking(chosen().length ? [] : ['clis']),
      button('create-finish', !old, !chosen().length, say('act.name.create-finish'), '…'));
  },
  done: () => part('done', commit(), p('create.next')),
  own: () => part('own', p('create.own.why'), pre(one.own), copier(one.own, true), one.left && left(one.left), one.why && remark('unknown', plain(one.why))),
  ended: () => part('ended', p('create.ended.why'), typed('./check.sh'), commit()),
};

const strange = () => part('strange', [['new'], ['git'], ['changed', 'gone']].map((kinds) => {
  const some = one.strange.filter(({ what }) => kinds.includes(what));
  return some.length > 0 && el('div.asked', { 'data-key': kinds[0] }, el('ul.files', { tabindex: some.length > 10 ? 0 : null }, some.map((each) => el('li', el('code', each.path)))), p(`create.strange.${kinds[0]}`), kinds[1] && [typed(one.mend), copier(one.mend)]);
}), again());

const running = (order, at) => el('section.now', { 'data-key': 'running' }, el('div', order.left ? remark('warn', say('state.left')) : [el('p.strong', icon('work', 'turning'), el('span', { role: 'status' }, `${named(order.cli)}: ${say('state.running')}`), el('time', { 'data-since': order.from }, clock(at - order.from))),
  p('create.works.why', { n: order.minutes })]), pill('create-stop', {}, say('order.stop'), '…'));

function creation(at) {
  const { step, why } = one;
  const [order, acting] = [latest(), doing(shown)];
  const busy = STEPS.includes(step) && (acting ? going(acting) : !work ? p('live.reading') : runs(order) && running(order, at));
  const halt = halted() && step !== 'agree';
  return [way(step), busy || (!step ? [remark('unknown', ['silent', 'stuck'].includes(why) ? because(why) : plain(why)), again()] : one.strange.length ? strange() : halt ? part('begins', p('create.begins.why'), one.left && left(one.left).slice(1), faults(), again()) : views[step](order)),
    !busy && one.can.includes('create-own') && el('section.further', { 'data-key': 'hand' }, button('create-own', !usable().length && ['brief', 'rest'].includes(step), false, say('act.name.create-own'), '…'))];
}

function offer() {
  if (Date.now() - listed > 30000) list();
  return [pill('create-open', { 'data-key': 'new' }, icon('plus'), say('view.create')), told.projects.filter(({ step, commit: owed }) => step && (!['done', 'ended'].includes(step) || owed)).map(({ root }) => pill('create-go', { 'data-root': root, 'data-key': root }, icon('dots'), say('create.go', { name: nameOf(root) })))];
}

const create = (data, at) => [el('div.time.orders.create', el('div.chips', offer()), !shown ? writing() : el('article.sheet', { 'data-key': shown }, el('h2.title', { tabindex: -1 }, nameOf(shown)), el('p.by', el('code', plain(shown))), one ? creation(at) : el('p', round ? waiting() : say('read.failed'))))];

const act = (name, given, seen = {}) => (sent ? null : decide(name, [{ root: shown, seen, given }]));
function order(words) {
  const it = ordered(words);
  last = latest()?.id;
  if (!stops(it, words)) act(it.action, mine = it.given, it.seen);
}

export const acts = {
  'create-open': () => show(null),
  'create-go': ({ root }) => show(root),
  async 'create-send'() {
    if (lacks().length || !work || looking()) return;
    if (form.name.includes('/')) {
      place = { why: 'name' };
      page.draw();
      return;
    }
    const [own, { words }] = [place = {}, form];
    page.draw();
    const { said, why } = await page.tell(`/place?folder=${encodeURIComponent(where())}`);
    if (place === own) place = said || { why };
    if (place?.why === 'begun') listed = 0;
    if (place === said && !said.why && !shown && words === form.words && location.hash.endsWith('/create')) { // or the person went on writing
      called.set(said.folder, plain(form.name.trim()));
      decide('create', [{ root: said.folder, seen: said, given: { text: words } }]);
    }
    page.draw();
  },
  'create-cli': ({ id }) => { draft().cli = id; },
  'create-program': ({ id }) => { draft().clis = chosen().includes(id) ? chosen().filter((name) => name !== id) : [...chosen(), id].sort(); },
  'create-order': () => order(),
  'create-change': () => order(changed()),
  'create-agree': () => signed().trim() && act('create-agree', { digest: text.digest, by: signed().trim() }),
  'create-finish': () => chosen().length && act('create-finish', { clis: chosen().join(',') }),
  'create-own': () => act('create-own', {}),
  'create-stop': () => act('order-stop', mine = { order: latest().id }),
  'create-look': () => { sent = true; refresh(); },
};

function then({ action, project }, { text: words }) {
  sent = true; // before it closes, which draws
  document.getElementById('act').close();
  const { change } = drafts[project] || {};
  if (action === 'create' && form.words === words) [form.name, form.words, turn] = ['', '', turn + 1];
  else if (change && words?.endsWith(change)) [drafts[project].change, turn] = [undefined, turn + 1];
  show(project);
  page.ask();
}

const sheets = { 'create-own': () => null, 'create-agree': ({ given }) => [changed().trim() && remark('warn', say('create.unsent')), p('decide.signs', { name: plain(given.by), day: dayOf(Date.now() / 1000) })], 'create-finish': () => null,
  create: ({ seen, text: words, hidden }) => [el('p', el('code', plain(seen.folder))), warned(seen), pre(words), unseen(hidden)] };
for (const [name, confirming] of Object.entries(sheets)) others[name] = { confirming, sure: () => p(`act.sure.${name}`), how: () => say('act.done'), settled: () => null, next: () => null, then };
for (const name of ['order', 'order-more', 'order-stop']) { // those of here come back here
  const before = others[name];
  others[name] = { ...before, then: (done, given) => (given === mine ? then : before.then)(done, given) };
}

document.addEventListener('input', ({ target }) => {
  const name = target.dataset?.create;
  if (!name) return;
  (['name', 'holder', 'words'].includes(name) ? form : draft())[name] = target.value;
  if (name === 'name' || name === 'holder') place = null;
  page.draw();
});

plug('create', { draw: create, ask: () => { if (!round) refresh(); }, acts, offer, of: 'projects' }, TEXT);
