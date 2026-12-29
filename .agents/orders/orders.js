// The view Orders: to write one, and to see how each one goes, what it answered and what it changed. What an agent writes is only ever text.
import { nameOf, sheets } from './order-parts.js';
import { nameOf as project, named, twin, way } from '../act-known.js';
import { by, chips, long, p, pill, pre, warn } from '../act-parts.js';
import { decide } from '../act.js';
import { chip, dotted, el, focus, fold, icon, press, remark, rich } from '../draw.js';
import { page, plug, waiting } from '../play.js';
import { drawing, noticed } from '../read.js';
import { clock, count, length, say, since, timeOf } from '../text.js';
import { TEXT } from './text-orders.js';

const MARKS = { running: ['work', 'turning'], pass: ['check', 'good'], fail: ['cross', 'bad'], stopped: ['stop'], limit: ['stop'], cut: ['warn'] };

let told = null; // the last answer of `/orders`
let shown = null; // { root, id } of an order, `new`, or null: the list, where there is no room for both
let read = null; // the texts of that order, as the server gave them, and its `body`
let wanted = false; // whether the focus goes to the title once it is drawn
let turn = 0; // another when a form begins empty again
const form = { kind: 'order', root: null, cli: null, may: 'read', folder: null, feature: '', minutes: null, text: '' };
const drafts = {}; // order -> what is written to go on with it
const more = () => (drafts[shown.id] ??= { text: '', may: null, minutes: null });

const all = () => told.projects.flatMap((one) => one.orders.map((order) => ({ ...order, root: one.root })));
const able = () => told.projects.filter((one) => one.folders.length > 0);
const at = (list, root) => list.find((one) => one.root === root);
const featured = (data, root) => at(data.projects, root)?.features || [];
const runs = ({ state }) => state === 'running';
const its = ({ root, id }) => ({ 'data-root': root, 'data-id': id });
const works = (one) => runs(one) || one.left;
const found = () => shown?.id && all().find((one) => one.id === shown.id);

export async function ask() {
  told = await page.get('/orders') || told;
  if (shown?.id) await look();
}

async function look() {
  const mine = shown;
  const said = await page.get(way('/order', mine.root, { id: mine.id }));
  if (mine !== shown) return;
  const same = said && read?.reply === said.reply;
  // No title is a space: the first line of an answer is its own, and stays.
  if (said) read = { ...said, body: same ? read.body : said.reply && drawing(said.reply, ' ') };
  else read ||= {};
  if (read.reply) noticed(mine.id);
  page.draw();
}

/** Opens an order, or the form, and takes the focus there. */
function show(what) {
  [shown, read] = [what, null];
  turn += 1;
  if (what?.id) look();
  scrollTo(0, 0);
  wanted = Boolean(what);
}

function taken() {
  const title = wanted && document.querySelector('.orders .title');
  if (!title) return;
  wanted = false;
  focus(title);
}

/** The page of an order, from the sheet or from the tray. */
function go(root, id) {
  document.getElementById('tray').close();
  if (!location.hash.endsWith('/orders')) location.hash = `${location.hash.split('/')[0]}/orders`;
  show({ root, id });
  page.ask();
}

/* To write one */

const occupied = () => new Set(all().filter(works).map((one) => one.folder));

/** What is chosen, or what goes first when nothing is. */
function chosen() {
  const projects = able();
  const of = at(projects, form.root) || projects[0];
  const busy = occupied();
  const fresh = form.kind === 'order-new';
  const [may, need] = fresh ? ['write', 'new'] : [form.may, form.may];
  const usable = Object.keys(told.clis).filter((cli) => told.clis[cli].may.includes(need));
  return { of, busy, fresh, may, need, cli: usable.includes(form.cli) ? form.cli : usable[0], folder: of?.folders.find((one) => one.path === form.folder) || of?.folders.find((one) => !busy.has(one.path)) || of?.folders[0],
    minutes: form.minutes ?? String(told.minutes), text: form.text };
}
const timed = (minutes) => /^\d+$/.test(minutes) && Number(minutes) >= 1 && Number(minutes) <= told.longest;
const lacks = ({ text, ...now }) => [!text.trim() && 'text', long(text) && 'long', !now.cli && 'cli', !timed(now.minutes) && 'minutes', now.folder && now.busy.has(now.folder.path) && 'folder'].filter(Boolean);
const lacking = (all_) => el('p.by', { role: 'status' }, all_.length > 0 && say('lacks', { what: all_.map((one) => say(`lacks.${one}`, { most: told.longest })).join(', ') }));
const sending = (act, main, without, name) => pill(act, { class: main ? 'pill main' : 'pill', 'aria-disabled': without.length > 0 || null }, say(`act.name.${name}`), '…');
const place = (root, { name, branch, path }) => dotted(project(root), name !== project(root) && name, branch, twin(root) && path);
const where = ({ root, folder }) => place(root, at(told.projects, root).folders.find(({ path }) => path === folder) || { name: folder });

const sheet = (key, title, ...inside) => el('article.sheet', { 'data-key': key }, press('orders-back', { class: 'back' }, icon('back'), say('orders.back')), title && el('h2.title', { tabindex: -1 }, title), inside);
const group = (key, those, ...after) => el('div.field', { role: 'group', 'aria-labelledby': `field-${key}` }, el('p.strong', { id: `field-${key}` }, say(`write.${key}`)), chips(those), after);
const choice = (field, value, on, said, disabled) => chip('orders-set', on, { 'data-key': value, 'data-field': field, 'data-value': value, disabled }, said);
const area = (field, words, text, hint) => [el('label', { for: field }, words), el('textarea', { id: field, 'data-key': `${field}-${turn}`, 'data-order': field, rows: 5, placeholder: hint }, text)];
const minutes = (field, value) => el('div.field', el('label', { for: field }, say('write.minutes')), el('input', { id: field, type: 'number', inputmode: 'numeric', min: 1, max: told.longest, 'data-order': field, value, 'aria-describedby': `${field}-why` }),
  el('p.by', { id: `${field}-why` }, say('write.minutes.why', { most: told.longest })));
const permission = (field, may, cli, can = ['read', 'write']) => group('may', can.filter((one) => one !== 'new').map((one) => choice(field, one, may === one, say(`may.${one}`))), cli && by(`may.${cli}.${may}`));

function agents(now) {
  const out = Object.entries(told.clis).filter(([, one]) => !one.may.includes(now.need));
  return group('cli', Object.keys(told.clis).map((cli) => choice('cli', cli, cli === now.cli, nameOf(cli), out.some(([name]) => name === cli))),
    out.map(([cli, one]) => remark(one.why === 'reading' ? 'work' : 'unknown', say(`cli.${one.why || 'old'}`, { cli: nameOf(cli), lacks: one.lacks.join(', ') }))));
}

function writing(data) {
  if (!able().length) return sheet('new', say('orders.new'), remark('branch', say('orders.git')));
  const now = chosen();
  const { fresh } = now;
  const without = lacks(now);
  const mine = (one) => place(now.of.root, one);
  const features = featured(data, now.of.root).filter((one) => one.status !== 'done');
  return sheet('new', say('orders.new'),
    el('section.form.write', group('kind', ['order', 'order-new'].map((one) => choice('kind', one, form.kind === one, say(`write.${one}`))), fresh && by('write.new.why')),
      el('div.field', area('text', say(fresh ? 'write.text.new' : 'write.text'), form.text, say(fresh ? 'write.hint.new' : 'write.hint'))),
      able().length > 1 && group('project', able().map((one) => choice('root', one.root, one === now.of, el('span', named(one.root))))),
      agents(now), !fresh && permission('may', now.may, now.cli),
      fold('more', [say('write.more'), el('small', dotted(mine(now.folder), timed(now.minutes) && length(now.minutes * 60)))], el('div.fields',
        now.of.folders.length > 1 && group('folder', now.of.folders.map((one) => choice('folder', one.path, one === now.folder, mine(one)))),
        !fresh && features.length > 0 && el('div.field', el('label', { for: 'feature' }, say('write.feature')), el('select', { id: 'feature', 'data-key': `feature-${now.of.root}-${turn}`, 'data-order': 'feature' },
          el('option', { value: '', selected: !form.feature }, say('write.feature.none')), features.map((one) => el('option', { value: one.key, selected: form.feature === one.key }, one.id, ' · ', one.title || one.name || '')))),
        minutes('minutes', now.minutes))),
      !form.folder && now.folder !== now.of.folders[0] && remark('branch', say('write.moved', { busy: mine(now.of.folders[0]), place: mine(now.folder) })), lacking(without),
      sending('orders-send', true, without, form.kind)));
}

/* One of them */

function state(one, now) {
  const [picture, kind] = MARKS[one.state];
  const passed = now - one.from;
  const why = runs(one) ? say('state.running.why', { time: timeOf(one.from + one.minutes * 60) }) : one.state === 'limit' ? count('state.limit.why', one.minutes)
    : one.state === 'stopped' && one.panel ? say('state.stopped.panel') : one.state !== 'pass' && say(`state.${one.state}.why`);
  return el('section', { class: `now ${one.state}`, 'data-key': 'state' }, el('div', el('p.strong', icon(picture, kind), el('span', { role: 'status' }, say(`state.${one.state}`)),
    runs(one) ? el('time', { 'data-since': one.from }, clock(passed)) : one.to && el('span.quiet', say('order.took', { time: length(one.to - one.from) }))),
  runs(one) && one.minutes && el('i.progress', { look: { '--x': Math.min(1, Math.max(0, passed / one.minutes / 60)) } }),
  why && el('p.by', why), one.left && warn('state.left')), works(one) && pill('orders-stop', {}, icon('stop'), say('order.stop'), '…'));
}

const MENDS = ['check', 'several', 'ended', 'none']; // why a new spec does not wait for the person, when the agent can correct it
const moves = (one) => one.moved?.map(({ id }) => id) || [];
/** What it added that waits for the person. */
const ready = (one, data) => (one.added || []).filter((id) => !moves(one).includes(id) && featured(data, one.root).some((each) => each.id === id && each.status === 'spec_ready'));
/** What it did to the features, of an order that could write. */
function written(one, data) {
  if (one.may !== 'write' || runs(one)) return null;
  const link = (id) => { const item = featured(data, one.root).find((each) => each.id === id && each.spec); return chips(el('b', item?.title || id), item && pill('spec', { 'data-root': one.root, 'data-feature': item.key }, say('order.spec.read'))); };
  const [moved, fine] = [moves(one), ready(one, data)];
  const { why, said = [] } = one.spec || {};
  return [moved.length > 0 && el('section.asked', { 'data-key': 'moved' }, warn('order.moved', { names: one.moved.map(({ id, folder }) => (folder && folder !== one.folder ? `${id} (${where({ root: one.root, folder })})` : id)).join(', ') }), moved.map(link)),
    one.moved === null && warn('order.moved.unknown'),
    why && !['moved', 'list'].includes(why) && !fine.length && el('section.asked', { 'data-key': 'check' }, el('h3', say('unready')), el('p', say(`unready.${why}`)),
      said.length > 0 && pre(said.join('\n'), 'said'), one.session && MENDS.includes(why) && pill('orders-mend', {}, say('order.check.take'))),
    fine.length > 0 && el('section.asked', { 'data-key': 'spec' }, el('h3', say('order.spec')), fine.map(link), !why && said.length > 0 && p('order.spec.hooks'))];
}

function files(one) {
  if (runs(one)) return null;
  if (!one.files) return remark('unknown', say('order.files.unknown'));
  if (!one.files.length) return one.may === 'write' && remark('doc', say('order.files.none'));
  return fold('files', count('order.files', one.files.length + one.more), p('order.files.why'), el('ul.files', { tabindex: one.files.length > 10 ? 0 : null }, one.files.map((path) => el('li', el('code', path)))), one.more > 0 && p('order.files.more', { n: one.more }));
}

const going = (one) => ({ text: more().text, may: more().may || one.may, minutes: more().minutes ?? String(one.minutes || told.minutes), cli: one.cli, folder: { path: one.folder }, busy: occupied() });

function further(one) {
  if (works(one)) return null; // what is left of it is stopped first
  if (!one.session) return remark('unknown', say('more.none'));
  const now = going(one);
  const without = lacks(now);
  return el('section.form.write.further', { 'data-key': 'further' }, el('h3', say('more.title')), el('div.field', area('more-text', say('more.text'), now.text)),
    fold('more', [say('more.limits'), el('small', say(`may.${now.may}`), timed(now.minutes) && [' · ', length(now.minutes * 60)])], el('div.fields', permission('more-may', now.may, one.cli, told.clis[one.cli].may), minutes('more-minutes', now.minutes))),
    lacking(without.filter((each) => each !== 'text')), sending('orders-more', now.text.trim(), without, 'order-more'));
}

function order(one, data, now) {
  const before = one.continues && all().find(({ id }) => id === one.continues);
  const body = read?.body;
  return sheet(one.id, one.title || one.id,
    el('p.by', dotted(nameOf(one.cli), where(one), one.feature, say(`may.${one.may}`), since(one.from, now))),
    before && el('p.by', press('orders-see', { class: 'link', ...its(before) }, say('order.before'))),
    state(one, now), written(one, data),
    read && !read.text && !read.id ? warn('read.failed') : [
      body && el('h3.part-name', say('order.answer')), body && (body.isConnected ? el('div', { 'data-key': body.dataset.key, 'data-kept': 'yes' }) : body),
      read && one.state === 'pass' && !body && remark('unknown', say('order.answer.none')), files(one),
      read?.output && [el('h3.part-name', say('order.output')), pre(read.output, 'said')],
      read?.text && el('details', { 'data-key': 'asked', open: runs(one) }, el('summary', icon('open'), say('order.asked')), pre(read.text, 'said'))],
    further(one));
}

/* All of them */

const unready = (one, data) => one.state === 'pass' && one.spec?.why && !ready(one, data).length;
const row = (one, data, now) => el('li', { 'data-key': one.id }, press('orders-see', { ...its(one), 'aria-current': shown?.id === one.id || null },
  icon(...(unready(one, data) ? ['warn'] : MARKS[one.state])), el('span', el('b', one.title || one.id), el('small', dotted(say(unready(one, data) ? 'unready' : `state.${one.state}`), featured(data, one.root).find(({ id }) => id === one.feature)?.title || one.feature, nameOf(one.cli), project(one.root), since(one.to || one.from, now))))));

export function orders(data, now) {
  if (!told) return [el('h1.say', waiting())];
  const list = all().sort((one, other) => runs(other) - runs(one) || other.from - one.from);
  const running = list.filter(runs).length;
  const one = found();
  const inside = shown || !list.length;
  if (wanted) requestAnimationFrame(taken);
  return [el('div.time.orders', el('div.top-line', el('h1.say', rich(running ? count('orders.running', running) : say('orders.rest'))), !list.length && el('p.quiet', say('orders.why'))),
    el('div', { class: `desk${inside ? ' reading' : ''}${list.length ? '' : ' alone'}` }, list.length > 0 && el('nav.papers', { 'aria-label': say('orders.list') },
      press('orders-new', { class: one ? 'pill main' : 'pill', 'aria-current': !one || null }, icon('edit'), say('orders.new')), el('ul', list.map((each) => row(each, data, now)))),
    one ? order(one, data, now) : shown?.id ? sheet('none', null, by(read && !read.id ? 'read.failed' : 'live.reading')) : writing(data)))];
}

function set(field, value) {
  if (field.startsWith('more-')) more()[field.slice(5)] = value;
  else form[field] = value;
}

export const acts = {
  'orders-new': () => show('new'),
  'orders-see': ({ root, id }) => leave(() => go(root, id)),
  'orders-back'() {
    const from = shown?.id;
    show(null);
    if (from) requestAnimationFrame(() => document.querySelector(`.papers [data-id="${from}"]`)?.focus());
  },
  'orders-set'({ field, value }) {
    set(field, value);
    if (field === 'root') Object.assign(form, { folder: null, feature: '' });
  },
  'orders-send'() {
    const now = chosen();
    if (lacks(now).length) return;
    const given = { cli: now.cli, folder: now.folder.path, minutes: now.minutes, text: form.text.trim() };
    decide(form.kind, [{ root: now.of.root, seen: { cli: now.cli, place: place(now.of.root, now.folder) }, given: now.fresh ? given : { ...given, may: now.may, feature: form.feature } }]);
  },
  'orders-more'() {
    const [one, now] = [found(), going(found())];
    if (lacks(now).length) return;
    decide('order-more', [{ root: one.root, seen: { cli: one.cli, place: where(one), fresh: one.new }, given: { order: one.id, may: now.may, minutes: now.minutes, text: now.text.trim() } }]);
  },
  'orders-stop': () => found() && decide('order-stop', [{ root: shown.root, seen: {}, given: { order: shown.id } }]),
  'orders-mend'() {
    Object.assign(more(), { text: [say('order.mend'), say(`unready.${found().spec.why}`), ...found().spec.said].join('\n'), may: 'write' });
    turn += 1;
    requestAnimationFrame(() => document.getElementById('more-text').focus());
  },
};

/** Closes the sheet, and goes on once it has given back the focus. */
function leave(then) {
  const there = document.getElementById('act');
  if (!there.open) return then();
  there.addEventListener('close', then, { once: true }); // after the one of act.js
  return there.close();
}

sheets((root, id, action, { order }) => {
  if (action === 'order-stop') return leave(() => page.ask()); // its page says so
  if (action === 'order-more') delete drafts[order];
  else Object.assign(form, { text: '', feature: '' });
  return leave(() => go(root, id));
});

document.addEventListener('input', ({ target }) => {
  const field = target.dataset?.order;
  if (!field) return;
  set(field, target.value);
  page.draw(); // what is missing, and the button
});

plug('orders', { draw: orders, ask, acts }, TEXT);
