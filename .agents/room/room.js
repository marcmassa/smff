import { decide } from '../act.js';
import { ends, nameOf, others, way } from '../act-known.js';
import { chips, nameless, p, pill, plain } from '../act-parts.js';
import { cliOf } from '../day.js';
import { chip, dotted, el, fold, icon, press, remark, sum } from '../draw.js';
import { page } from '../play.js';
import { count, has, learn, say } from '../text.js';
import { TEXT } from './text-room.js';

learn(TEXT);

const EVERY = 2000, PAGE = 50;
let view;
const sizes = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
function bytes(n) {
  let index = 0;
  while (n >= 1024 && index < sizes.length - 1) { n /= 1024; index++; }
  return count('room.size', n, { unit: sizes[index] });
}

const name = (path) => el('code.room-path', path ? plain(path) : say('source.null'));
function why(word) {
  const reason = word.startsWith('an order already runs in ') ? 'order' : word.includes('Permission denied') ? 'permission' : word;
  return has(`room.why.${reason}`) ? say(`room.why.${reason}`) : plain(word);
}
const amount = (one) => say(one.more ? 'room.atleast' : 'room.amount', { size: bytes(one.size), builds: bytes(one.builds) });
const copyTitle = (one) => [el('b', plain(one.branch || say('room.detached'))), ' · ', el('span.size', amount(one))];

export const resources = (root, since) => page.get(way('/room', root, since && { since }));

/** One entry for the confirmation sheet. Keep the same snapshot until the person decides. */
export const request = (root, seen, builds) => ({
  root, seen, given: { copy: seen.path, digest: seen.digest, ignored: !builds && seen.ignored.length ? 'yes' : 'no' },
});

function stop() {
  clearInterval(view?.timer);
  clearTimeout(view?.expiry);
  view = null;
}

// /agents includes orders started in terminals. Only a successful action of this panel proves it started one.
async function orders(mine) {
  if (!others['order-stop'] || mine.checking) return;
  mine.checking = true;
  for (const { id, action, project, state } of (page.last().actions || []).toReversed()) {
    if (!mine.working.some((one) => one.order && !mine.own.has(one.order))) break;
    if (project !== mine.root || state !== 'pass' || !['order', 'order-new', 'order-more'].includes(action) || mine.checked.has(id)) continue;
    const one = ends.get(id) || await page.get(`/action?id=${encodeURIComponent(id)}`);
    if (view !== mine || document.hidden) return;
    if (one?.state !== 'pass') continue;
    mine.checked.add(id);
    if (one.result?.id) {
      mine.own.add(one.result.id);
      if (mine.working.some((item) => item.order === one.result.id)) page.draw();
    }
  }
  mine.checking = false;
}

async function read(mine) {
  if (mine.pending || document.hidden) return;
  mine.pending = true;
  const began = Date.now();
  const said = await resources(mine.root, mine.data?.version);
  mine.pending = false;
  if (view !== mine || document.hidden) return;
  if (said && !said.copies) said.copies = mine.data.copies;
  mine.data = said;
  if (said?.age != null) {
    mine.samples = new Map(said.sessions.map((one) => [identity(one), one]));
    mine.until = began + 10000 - said.age;
  }
  clearTimeout(mine.expiry);
  if (mine.until > Date.now()) mine.expiry = setTimeout(() => page.draw(), mine.until - Date.now());
  page.draw();
  await orders(mine);
}

function watch(root, previous) {
  stop();
  if (!root) return;
  const mine = { root, working: [], checked: new Set(), own: new Set(), chosen: new Set(), builds: false, pages: new Map(), ...previous, pending: false, checking: false };
  view = mine;
  if (mine.until > Date.now()) mine.expiry = setTimeout(() => page.draw(), mine.until - Date.now());
  mine.timer = setInterval(() => read(mine), EVERY);
  read(mine);
}

document.addEventListener('visibilitychange', () => {
  if (!view) return;
  clearInterval(view.timer);
  if (!document.hidden) watch(view.root, view);
});

document.addEventListener('toggle', ({ target }) => {
  if (!view || !target.matches('.room details')) return;
  if (target.dataset.key === 'room-kept') view.kept = target.open;
  const list = view.pages.get(target.dataset.key);
  if (list) list.open = target.open;
}, true);

const identity = ({ cli, session }) => cli ? `${cli}/${session}` : session;
function reading(id) {
  const { samples, until } = view;
  const fresh = Date.now() < until;
  const sample = fresh && samples.get(id);
  return el('div.size', sample ? [el('b', say('room.usage', { ...sample, memory: bytes(sample.memory) })),
    el('p.quiet', dotted(count('room.processes', sample.processes), sample.shared && say('room.shared')))]
    : say(!samples ? 'room.first' : fresh ? 'room.unknown' : 'room.old'));
}

function locationOf(id) {
  const places = view.data?.copies.filter((one) => one.sessions.includes(id)) || [];
  return el('p', places.length ? places.map((one) => name(one.path)) : [say('room.project'), ' ', name(view.root)]);
}

function detail(one) {
  if (one.root !== view?.root) return pill('room-open', { 'data-root': one.root }, say('room.show'));
  const id = identity(one);
  return el('section', el('h3', say('room.title')), name(one.session), locationOf(id), reading(id), el('p.quiet', say('room.whole')));
}

function sessions({ working, own, until, samples }) {
  const people = new Map(working.map((one) => [identity(one), one]));
  if (Date.now() < until) for (const [id, one] of samples) if (!people.has(id)) people.set(id, one);
  if (!people.size) return null;
  return el('section', { 'data-key': 'live' }, el('h3', say('room.live')), el('p.quiet', say('room.whole')),
    el('ul', [...people].map(([id, { order, cli, title, session }]) => {
      return el('li.use', { 'data-key': id },
        el('div', el('b', dotted(cli && cliOf(cli), title || say(order ? 'session.order' : 'session'))), ' ', name(session), locationOf(id)),
        reading(id),
        order && own.has(order) && pill('room-stop', { 'data-id': order }, icon('stop'), say('order.stop'), '…'));
    })));
}

function files(list, key, pages, root, seen) {
  const total = seen?.ignoredCount ?? list.length;
  if (!pages.has(key)) pages.set(key, { root, digest: seen?.digest, total, at: 0 });
  const { at, remote, pending, failed } = pages.get(key);
  const move = (step) => pill('room-page', { 'data-id': key, 'data-to': at + step, 'aria-disabled': pending || at + step < 0 || at + step >= total },
    say(step > 0 ? 'room.next' : 'room.previous'));
  return el('div.room-files', total > PAGE && chips(move(-PAGE), el('span', { role: 'status' },
    pending ? say('live.reading') : say('room.range', { from: at + 1, to: Math.min(at + PAGE, total), n: total })), move(PAGE),
  total > 2 * PAGE && el('form', { 'data-list': key }, el('label', say('room.page'), ' ',
    el('input', { 'data-key': at, 'data-kept': 'yes', type: 'number', name: 'number', min: 1, max: Math.ceil(total / PAGE), value: at / PAGE + 1, required: true })),
  el('button.pill', { type: 'submit' }, say('room.go')))),
  failed && el('p', { role: 'alert' }, say('room.retry'), pill('room-page', { 'data-id': key, 'data-to': failed }, say('act.again'))),
  el('ul', { 'data-key': at, tabindex: total > 8 ? 0 : null }, (remote || list.slice(at, at + PAGE)).map((file) =>
    el('li', typeof file === 'string' ? name(file) : [name(file.path), ' · ', bytes(file.size)]))));
}

document.addEventListener('submit', (event) => {
  const { target } = event;
  if (!target.dataset.list) return;
  event.preventDefault();
  turn({ id: target.dataset.list, to: (target.elements.number.valueAsNumber - 1) * PAGE });
});

async function turn({ id, to }) {
  const here = document.getElementById('act').open ? pages : view.pages;
  const item = here.get(id);
  const at = Number(to);
  if (!item || item.pending || !Number.isInteger(at) || at < 0 || at >= item.total) return;
  let remote;
  if (item.digest && at) {
    item.pending = true;
    page.draw();
    remote = await page.get(way('/room', item.root, { digest: item.digest, from: at }));
    if (item !== here.get(id)) return;
    item.pending = false;
    if (!Array.isArray(remote) || remote.length !== Math.min(PAGE, item.total - at)) {
      item.failed = at;
      agreed.delete(id);
      page.draw();
      return;
    }
  }
  if (item.failed === at) item.failed = null;
  Object.assign(item, { remote, at });
  page.draw();
}

const allowed = (one, builds) => Boolean(one.path && one.digest && !one.more && (builds ? !one.keeps && one.builds : !one.stays));
const space = (one, builds) => builds ? one.builds : one.size;
const available = ({ data, builds }) => data.copies.filter((one) => allowed(one, builds)).sort((a, b) => space(b, builds) - space(a, builds));
const chosen = (list) => list.filter((one) => view.chosen.has(one.digest));
const action = (builds) => builds ? 'room-builds' : 'room-free';
const estimate = (list, builds) => say('room.estimate', { size: bytes(sum(list, (one) => space(one, builds))) });

function copy(one) {
  const { digest, sessions, keeps, stays, changes, only, ignored } = one;
  const { builds, pages } = view;
  function show(key, list, scan) {
    if (!list.length) return null;
    const id = digest + key;
    const block = fold(id, count(`room.${key}`, scan?.ignoredCount ?? list.length), files(list, id, pages, view.root, scan));
    if (pages.get(id).open) block.open = true;
    return block;
  }
  return el('li.copy', { 'data-key': one.path },
    el('div', el('h4', copyTitle(one)), name(one.path), el('p.quiet', one.more ? say('room.why.unknown') : say(one.joined ? 'room.joined' : 'room.apart')),
      sessions.length > 0 && el('p', say('room.who'), ' ', sessions.map(name)),
      changes.length ? show('changes', changes) : !one.more && el('p.quiet', say('room.clean')),
      show('only', only), show('ignored', ignored, one),
      stays && el('p', say('room.stays', { reason: why(stays) })),
      keeps && el('p', say('room.keeps', { reason: why(keeps) }))),
    allowed(one, builds) && chip('room-pick', view.chosen.has(digest), { 'data-id': digest, 'aria-label': say('room.pick', { name: plain(one.path) }) }, say('room.select')));
}

function copies({ data, builds }) {
  const ready = available(view), list = chosen(ready);
  const kept = data.copies.filter((one) => !allowed(one, builds));
  const rest = kept.length > 0 && fold('room-kept', count('room.kept', kept.length), el('ul', kept.map(copy)));
  if (rest && view.kept) rest.open = true;
  return el('section', { 'data-key': 'copies' }, el('h3', say('room.copies'), ' · ', bytes(data.total)),
    chips([false, true].map((mode) => chip('room-mode', builds === mode, { 'data-mode': mode ? 'builds' : 'free' }, say(mode ? 'room.builds' : 'room.free')))),
    ready.length > 0 && el('ul', ready.map(copy)), rest,
    !data.done && el('p.quiet', { role: 'status' }, say(data.waiting ? 'room.waiting' : 'room.reading')),
    data.error && remark('warn', why(data.error)),
    list.length > 0 && el('div.review', el('b', { role: 'status' }, estimate(list, builds)),
      list.length > 100 ? say('room.many') : pill('room-review', { class: 'pill main' }, nameless(action(builds), list.length), '…')));
}

function draw(projects, live, busy, chosen, found) {
  const roots = new Set(busy.map(([one]) => one.root));
  projects = projects.filter((one) => chosen(one) || roots.has(one.root));
  if (view && (!live || !projects.some(({ root }) => root === view.root))) stop();
  if (!live || !projects.length) return null;
  if (view) {
    const active = new Map();
    for (const [{ root, centre, cli, session }] of busy) if (root === view.root) active.set(centre, { cli, session });
    for (const [one, where] of found) if (one.kind === 'session' && active.has(one.centre)) {
      if (where.state === 'working') active.set(one.centre, one);
      else active.get(one.centre).title = one.title;
    }
    view.working = [...active.values()];
  }
  return el('section.room', { 'data-key': 'room' }, el('div.chips', el('h2', icon('gauge'), say('room.title')),
    projects.map(({ root, name }) => press('room-open', { class: 'chip', 'data-root': root, 'data-key': root, 'aria-expanded': view?.root === root, title: plain(root) },
      icon('open'), name))),
  view && [sessions(view), view.data ? copies(view) : el('p.quiet', { role: 'status' }, say(view.data === null ? 'read.failed' : 'room.reading'))]);
}

const pages = new Map();
const agreed = new Set();

const removal = {
  title: (roots) => roots.length > 1 && count('room.batch', roots.length, { project: nameOf(roots[0]) }),
  label: (one) => one?.path && [one.branch === undefined ? null : el('b', plain(one.branch || say('room.detached'))), ' ', name(one.path)],
  sure: ({ seen }) => el('p', amount(seen)),
  confirming({ root, seen, given, action }) {
    const { ignored, digest } = seen;
    const total = seen.ignoredCount ?? ignored.length;
    const builds = action === 'room-builds';
    return [p(builds ? 'room.leave' : seen.branch ? 'room.remove' : 'room.detached.remove'),
      builds && seen.folders?.length > 0 && files(seen.folders, digest, pages),
      !builds && !seen.joined && remark('warn', say('room.apart')),
      given.ignored === 'yes' && [remark('warn', count('room.loss', total)), files(ignored, digest, pages, root, seen),
        chip('room-agree', agreed.has(digest), { 'data-id': digest, disabled: pages.get(digest).failed || pages.get(digest).pending }, count('room.agree', total))]];
  },
  needs(all) {
    const n = all.filter(({ given, seen }) => given.ignored === 'yes' && (!agreed.has(seen.digest) || pages.get(seen.digest).pending || pages.get(seen.digest).failed)).length;
    return n > 0 && count('room.needs', n);
  },
  how: () => say('room.finished'),
  settled: ({ result, state, action }) => result ? [el('p.strong', say('room.freed', { size: bytes(result.freed) })),
    result.error && remark('warn', say(action === 'room-free' ? 'room.stays' : 'room.incomplete', { reason: why(result.error) }))]
    : p(state === 'refused' ? 'room.refused' : 'room.check'),
  next: () => null,
};
others['room-free'] = { ...removal, first: () => remark('warn', say('room.writers')) };
others['room-builds'] = removal;

const toggle = (set, id) => { if (!set.delete(id)) set.add(id); };
page.room = { draw, stop, detail, acts: {
  'room-open': ({ root }) => watch(view?.root === root ? null : root),
  'room-mode': ({ mode }) => {
    if (view.builds === (mode === 'builds')) return;
    view.builds = !view.builds;
    view.chosen.clear();
  },
  'room-pick': ({ id }) => toggle(view.chosen, id),
  'room-page': turn,
  'room-review': () => {
    const list = chosen(available(view));
    if (!list.length || list.length > 100) return;
    pages.clear();
    agreed.clear();
    decide(action(view.builds), list.map((one) => request(view.root, one, view.builds)));
  },
  'room-agree': ({ id }) => toggle(agreed, id),
  'room-stop': ({ id }) => {
    if (view.own.has(id) && view.working.some((one) => one.order === id)) decide('order-stop', [{ root: view.root, seen: {}, given: { order: id } }]);
  },
} };
