// The map of a project: its pieces in columns and what each one uses, large in Architecture and small in each row of Projects. The answers of
// `/map` stay here, so the large one is there when the small one grows.
import { way } from './act-known.js';
import { dayName } from './day.js';
import { byId, dotted, el, enter, icon, press, seek, still, sum, svg } from './draw.js';
import { grow } from './move.js';
import { page } from './play.js';
import { TEXT } from './text-map.js';
import { count, learn, say } from './text.js';

learn(TEXT);

const KINDS = { ui: 'panel', app: 'play', module: 'feature', shared: 'fleet', store: 'origin' }; // with the icon of each one
const [HIGH, GAP, TOP, EDGE, LEAST, MOST] = [66, 16, 46, 18, 112, 196]; // pixels: of a piece, between two, above them, beside them, and its width
const DEEP = 8; // pieces of a column that go one below the other, while there is room for more columns
const [AT_ONCE, AGAIN] = [3, 60]; // maps that are asked for together; seconds before one that failed is asked for again
const DAY = 86400;

const maps = new Map(); // root -> { said, mark, failed (when) }
let [chosen, wide, busy] = [null, 0, false];
let agents = []; // those of the last answer of `/agents`

export const mapOf = (root) => maps.get(root);
export const idOf = (piece) => `map:${piece}`; // apart from the name of a module of SMFF
export function shown(projects) {
  const at = ({ overview }) => overview.commit?.at || 0;
  const one = projects.find(({ root }) => root === chosen) || projects.toSorted((a, b) => at(b) - at(a))[0];
  chosen ??= one?.root;
  return one;
}

async function bring(root, mark) {
  const said = await page.get(way('/map', root));
  maps.set(root, said ? { said, mark } : { ...maps.get(root), mark, failed: Date.now() / 1000 });
}
/** The map of the project that is shown, and who works in it. */
export async function ask(root, now) {
  const [, said] = await Promise.all([bring(root, maps.get(root)?.mark), page.get(`/agents?day=${dayName(now)}`)]);
  if (said) agents = said.projects.flatMap(({ root: home, agents: all }) => all.map((one) => ({ home, ...one })));
}
export function asks({ projects }, now) {
  if (busy) return;
  busy = true;
  const left = projects.filter((one) => one.overview).map((one) => [one.root, `${one.overview.commit?.id} ${dayName(now)}`])
    .filter(([root, mark]) => { const had = maps.get(root); return had?.mark !== mark || now - had.failed > AGAIN; });
  return Promise.all(Array.from({ length: AT_ONCE }, async () => {
    for (let one = left.shift(); one; one = left.shift()) {
      await bring(...one);
      page.draw();
    }
  })).finally(() => { busy = false; });
}

export const workers = (root, piece) => agents.filter((one) => one.home === root && one.working && one.pieces?.some(({ id }) => id === piece));
/** What there is of each kind, in words. */
export const makes = (pieces) => Object.keys(KINDS).map((kind) => [kind, pieces.filter((one) => one.kind === kind).length])
  .filter(([, n]) => n).map(([kind, n]) => count(`map.n.${kind}`, n)).join(', ');
const recent = ({ last }, now) => Boolean(last) && now - last.at < DAY;
export const sign = (kind) => el('span', { class: `sign k-${kind}` }, icon(KINDS[kind]));

const columns = (pieces) => Object.values(Object.groupBy(pieces, (one) => one.column));
/** Where each piece goes: in columns or, where they do not fit, each column in rows of its own. */
function placed(pieces) {
  const [at, heads, all] = [new Map(), [], columns(pieces)];
  const width = (lanes) => Math.min(MOST, (wide - 2 * EDGE - (lanes - 1) * 2 * GAP) / lanes);
  const lanes = (deep) => sum(all, (one) => Math.ceil(one.length / deep));
  let deep = DEEP;
  while (width(lanes(deep)) < LEAST && lanes(deep) > all.length) deep += 1;
  let [w, n, height] = [width(lanes(deep)), lanes(deep), 0];
  if (n > 1 && w >= LEAST) {
    const step = (wide - 2 * EDGE - w) / (n - 1);
    const most = Math.max(...all.map((one) => Math.min(deep, one.length)));
    height = Math.max(280, TOP + most * (HIGH + GAP) + 4);
    let lane = 0;
    for (const column of all) {
      heads.push([EDGE + lane * step, 14, column]);
      for (let from = 0; from < column.length; from += deep) {
        const part = column.slice(from, from + deep);
        const each = Math.min(118, (height - TOP - 4) / part.length);
        const top = TOP + (height - TOP - 4 - each * part.length) / 2 + (each - HIGH - GAP) / 2;
        part.forEach((one, index) => at.set(one.id, [EDGE + lane * step, top + index * each]));
        lane += 1;
      }
    }
    return { at, heads, w, height };
  }
  const per = Math.max(2, Math.floor((wide - 12) / 180));
  w = (wide - 12 * (per + 1)) / per;
  height = 14;
  for (const column of all) {
    heads.push([12, height, column]);
    height += 26;
    column.forEach((one, index) => {
      const row = Math.floor(index / per);
      const free = per - Math.min(per, column.length - row * per);
      at.set(one.id, [12 + (index % per + free / 2) * (w + 12), height + row * (HIGH + 14)]);
    });
    height += Math.ceil(column.length / per) * (HIGH + 14) + 22;
  }
  return { at, heads, w, height: height - 18, rows: true };
}

/** The line from a piece to the one that it uses. */
function wire([ax, ay], [bx, by], { w, rows }) {
  if (rows) {
    const [x1, x2, down] = [ax + w / 2, bx + w / 2, by >= ay];
    if (ay === by) return `M${x1} ${ay + HIGH}C${x1} ${ay + HIGH + 18} ${x2} ${by + HIGH + 18} ${x2} ${by + HIGH}`;
    const [y1, y2] = down ? [ay + HIGH, by] : [ay, by + HIGH];
    return `M${x1} ${y1}C${x1} ${(y1 + y2) / 2} ${x2} ${(y1 + y2) / 2} ${x2} ${y2}`;
  }
  const [y1, y2] = [ay + HIGH / 2, by + HIGH / 2];
  if (Math.abs(ax - bx) < 2) return `M${ax + w} ${y1}C${ax + w + 26} ${y1} ${ax + w + 26} ${y2} ${ax + w} ${y2}`;
  const [x1, x2] = bx < ax ? [ax, bx + w] : [ax + w, bx];
  return `M${x1} ${y1}C${(x1 + x2) / 2} ${y1} ${(x1 + x2) / 2} ${y2} ${x2} ${y2}`;
}

/** The commits of each day, as small as they fit in a piece. */
function days(numbers) {
  const most = Math.max(1, ...numbers);
  const line = (some) => numbers.map((n, index) => (Boolean(n) === some ? `M${index * 4 + 1.5} 11v-${some ? Math.max(3, (n / most) * 11) : 1.5}` : '')).join('');
  return svg('svg.ticks', { viewBox: `0 0 ${numbers.length * 4 - 1} 11` }, svg('path', { d: line(false) }), svg('path.full', { d: line(true) }));
}

function block(root, one, { at, w }, near, pick, now) {
  const [x, y] = at.get(one.id);
  const [fresh, here] = [recent(one, now), workers(root, one.id).length];
  const words = [one.tech, one.files > 0 && count('map.files', one.files)];
  return el('li', { class: `k-${one.kind}`, 'data-key': one.id, 'data-fly': one.id, look: { '--x': `${x}px`, '--y': `${y}px`, '--w': `${w}px` } },
    pick(idOf(one.id), { class: `block${near.has(one.id) ? ' near' : ''}`, title: one.name,
      'aria-label': dotted(one.name, say(`map.${one.kind}`), ...words, fresh && say('map.fresh'), here > 0 && count('map.here', here)) },
    sign(one.kind), el('span', el('b', one.name), el('small', dotted(one.tech, one.files > 0 && count('map.files.short', one.files))), one.path !== null && days(one.days)),
    here > 0 ? el('span.here-now', icon('work', 'turning')) : fresh && el('i.dot')));
}

/** How wide it is: before it is there, what the page will leave for it. */
function room() {
  const there = seek('.map')?.clientWidth;
  if (there) return there;
  const view = byId('view');
  const { paddingLeft, paddingRight } = getComputedStyle(view);
  return view.clientWidth - parseFloat(paddingLeft) - parseFloat(paddingRight) - (matchMedia('(min-width: 1200px)').matches ? 340 : 0);
}
const watched = new ResizeObserver(([{ target }]) => { if (target.isConnected && Math.abs(target.clientWidth - wide) > 1) page.draw(); });
let watching = null;

const titled = (column) => [...new Set(column.map((one) => one.kind))].map((kind) => say(`map.${kind}${/app|mod/.test(kind) ? '.all' : ''}`)).join(' · ');
/** The large map. `pick` makes the button of a piece, and `picked` is the piece whose lines are lit, or a list of them. */
export function large(root, { pieces, uses }, picked, pick, now) {
  wide = room();
  queueMicrotask(() => {
    const there = seek('.map');
    if (there === watching) return;
    watched.disconnect();
    if (there) watched.observe(there);
    watching = there;
  });
  const places = placed(pieces);
  const several = Array.isArray(picked); // those of a phase: only what goes from one to another is lit
  const lit = (use) => (several ? picked.includes(use[0]) && picked.includes(use[1]) : use[0] === picked || use[1] === picked);
  const near = new Set([...several ? picked : [picked], ...uses.filter(lit).flat()]);
  const lines = uses.map((use) => ({ use, key: `${use[0]} ${use[1]}`, d: wire(places.at.get(use[0]), places.at.get(use[1]), places) }));
  const titles = places.heads.map(([x, y, column]) => [x, y, titled(column)]);
  return el('div', { class: several ? 'map picked lit' : picked ? 'map picked' : 'map', 'data-key': root, 'data-grow': root, 'data-ground': 'map', look: { '--h': `${places.height}px`, '--w': `${places.w}px` } },
    svg('svg.wires', {}, lines.map(({ use, key, d }) => svg('path', { 'data-key': key, class: use[2] + (lit(use) ? ' on' : ''), d, pathLength: use[2] === 'declared' ? 1 : null }))),
    titles.map(([x, y, words], index) => el('span.column', { 'data-key': `column ${index}`, title: words, look: { '--x': `${x}px`, '--y': `${y}px` } }, words)),
    el('ul', { 'aria-label': say('map.pieces') }, pieces.map((one) => block(root, one, places, near, pick, now))),
    workers(root, picked).length > 0 && !still() && lines.filter(({ use }) => lit(use)).map(({ key, d }, index) => el('i.bead', { 'data-key': `bead ${key}`, look: { '--p': `path("${d}")`, '--d': `${-(index * 0.37) % 1.7}s` } })));
}

const [W, H, LONG] = [132, 60, 15];
/** The map of a project in its row, which opens the large one. Until it is known, its place. */
export function small({ root, name }) {
  const { pieces = [], uses = [] } = maps.get(root)?.said || {};
  const [all, at] = [columns(pieces), new Map()];
  const tall = Math.min(6, (H - 4) / Math.max(1, ...all.map((one) => one.length)) - 1.5);
  all.forEach((column, index) => column.forEach((one, row) => at.set(one.id,
    [all.length > 1 ? 1 + index * (W - LONG - 2) / (all.length - 1) : (W - LONG) / 2, H / 2 + (row - (column.length - 1) / 2) * Math.min(13, (H - 4) / column.length)])));
  const words = pieces.length ? say('map.open', { name, what: makes(pieces) }) : say('map.open.none', { name });
  return press('map-open', { class: 'small-map', 'data-root': root, 'data-grow': root, 'aria-label': words, title: words },
    svg('svg', { viewBox: `0 0 ${W} ${H}` }, uses.map(([from, to, how]) => {
      const [[x1, y1], [x2, y2]] = [at.get(from), at.get(to)];
      const half = (x1 + LONG + x2) / 2;
      return svg('path', { class: how, d: `M${x1 + LONG} ${y1}C${half} ${y1} ${half} ${y2} ${x2} ${y2}` });
    }), pieces.map(({ id, kind }) => svg('rect', { class: `k-${kind}`, x: at.get(id)[0], y: at.get(id)[1] - tall / 2, width: LONG, height: tall, rx: kind === 'store' ? tall / 2 : 1.5 }))));
}

/** What the lines and the marks of a map mean. */
export function legend({ pieces, uses }, now) {
  const line = (how) => uses.some((one) => one[2] === how) && el('li', svg('svg.stroke', { viewBox: '0 0 26 4' }, svg('path', { class: how, d: 'M0 2H26' })), say(how === 'deduced' ? 'source.deduced' : 'map.declared'));
  return el('ul.legend', Object.keys(KINDS).filter((kind) => pieces.some((one) => one.kind === kind)).map((kind) => el('li', sign(kind), say(`map.${kind}`))),
    line('declared'), line('deduced'), pieces.some((one) => recent(one, now)) && el('li', el('i.dot'), say('map.fresh')));
}

export const choose = (root) => {
  chosen = root;
  if (!maps.has(root)) bring(root).then(page.draw);
};
/** Goes to the map of a project: the small one, if it is there, grows. */
export function open(root) {
  choose(root);
  grow(root);
  enter('modules');
}
