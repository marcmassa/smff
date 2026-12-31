// The view Line: each piece of work in its station, from the idea to main, now or at a past moment, and what happened up to then.
import * as chain from './chain.js';
import { dotted, el, enter, happened, icon, its, press, rich, svg } from './draw.js';
import { axis, GOING, KINDS, percent, pieces, placed, plain } from './place.js';
import { clockwork, page } from './play.js';
import { STAGES } from './projects.js';
import { opens } from './read.js';
import { count, dateOf, has, momentOf, say } from './text.js';

const STATIONS = STAGES.filter(([name]) => name !== 'ready' && name !== 'blocked');
const GAP = 6 * 3600; // the most that a wait takes on the bar of the time
const [FEW, MANY, FEED] = [4, 12, 14]; // pieces of a project in a station, with several projects and with one; events
const ROWS = { feature: 7, amendment: 16, fix: 25, other: 34 };
// The icon of each event; a merge has the one of its kind.
const EVENTS = { 'spec started': 'doc', 'approval recorded': 'person', 'feature transitioned': 'flag', 'phase checked': 'build', 'work stopped': 'stop',
  'review started': 'eye', 'review recorded': 'eye', 'faults finished': 'warn', 'merge finished': 'cross', 'action finished': 'person' };
const STATUS = { pending: 'pending', spec_ready: 'approval', in_progress: 'building', done: 'main', blocked: 'blocked' };

const APART = ['faults finished', 'work stopped', 'action finished']; // what no step of a chain says

const whole = new Set(); // lists that the person opened
const past = new Map(); // folder -> { mark, timeline }
let made = {}; // what is worked out of an answer
let drawn = 0;
const time = clockwork('line', () => made);
export const { acts, stop } = time;
Object.assign(acts, chain.acts);
acts['line-more'] = ({ list }) => { if (!whole.delete(list)) whole.add(list); };
const pick = acts['line-pick'];
/** Another piece begins without a step open. */
acts['line-pick'] = (given) => {
  chain.choose();
  pick(given);
  if (time.picked) asks(page.last());
};
/** From another view: the chain of a feature, now, with a step open or none. */
acts['line-open'] = ({ root, feature, step }) => {
  if (!time.has({ root })) time.chosen.clear();
  stop();
  [time.at, time.picked] = [null, `${root}\n${feature}`];
  chain.choose(step);
  chain.arrive();
  enter('line');
};

/** The chain of the feature that is open first, and those of the features under way. */
function asks({ projects }) {
  const [root, key] = (time.picked || '').split('\n');
  const project = projects.find((one) => one.root === root);
  const item = project?.features.find((one) => one.key === key);
  chain.follow(projects.filter((one) => one.moments), item && [project, item]);
}

/** Asks for what happened, only when some project says that it is another. */
export async function history(data) {
  asks(data);
  if (data.projects.every((one) => !one.moments || past.get(one.root)?.mark === one.past)) return;
  const said = await page.get('/line');
  for (const { root, timeline } of said?.projects || []) {
    if (timeline) past.set(root, { mark: data.projects.find((one) => one.root === root)?.past, timeline });
  }
  made = {};
}

function model(data, now) {
  const key = [...time.chosen].join('\n');
  if (made.data === data && made.key === key && made.turn === chain.turn) return;
  const all = data.projects.filter((one) => one.moments);
  const shown = all.filter(time.has);
  const told = shown.map((project) => {
    const held = chain.held(project); // what went into the branch of a feature is of that feature
    return [project, (past.get(project.root)?.timeline || []).map((one) => (one.event === 'merge' && held.has(one.branch) ? { ...one, kind: 'feature', features: [held.get(one.branch)] } : one)), held];
  });
  const work = told.flatMap(([project, timeline, held]) => pieces(project, timeline, now, held));
  const feed = told.flatMap(([project, timeline]) => timeline.map((one, index) => ({ ...one, project, id: `${project.root}\n${index}` }))).sort((one, other) => one.at - other.at);
  const starts = work.flatMap((one) => one.path.map(({ from }) => from));
  const scale = axis([...feed.map((one) => one.at), ...starts, now].filter((one) => one !== null && one <= now), GAP);
  made = { ...scale, data, key, turn: chain.turn, all, shown, work, feed, events: feed.map((one) => one.at), live: true };
  made.strip = strip(feed, scale);
}

function strip(feed, { points, x }) {
  const place = (at) => percent(x(at));
  const names = [];
  let [name, last] = [null, -1];
  for (const one of points) {
    if (dateOf(one) === name) continue;
    name = dateOf(one);
    if (x(one) - last < 0.09 || x(one) > 0.92) continue;
    last = x(one);
    names.push(svg('text', { x: place(one), y: 62, class: [names.length % 2 && 'odd', (names.length % 4 || last > 0.6) && 'few'].filter(Boolean).join(' ') }, name));
  }
  const mark = (one, kind, y, width, height) => svg('rect', { class: kind, x: place(one.at), y, width, height });
  return svg('svg', { 'data-key': `strip-${drawn++}` }, names, feed.map((one) => (one.event === 'merge' ? svg('circle', { class: one.kind, cx: place(one.at), cy: ROWS[one.kind], r: 3.5 })
    : one.event !== 'verification' ? mark(one, 'tick', 42, 1.5, 4) : one.result === 'pass' ? mark(one, 'good', 41, 3, 5) : mark(one, 'bad', 47, 3, 5))));
}

function tasks(item) {
  const [done, all] = (item?.phases || []).reduce((sum, one) => [sum[0] + one.done, sum[1] + one.tasks], [0, 0]);
  return all > 0 && [el('small', say('tasks', { done, all })), el('i.progress', { look: { '--x': done / all } })];
}

function piece([one, { source, blocked, stage }]) {
  const card = GOING.includes(stage);
  const words = dotted(say(`kind.${one.kind}`), blocked && say('stage.blocked'), stage === 'ready' && say('stage.ready'), source === 'deduced' && say('source.deduced'));
  return el('li', { 'data-key': one.id, 'data-fly': one.id }, time.pick(one.id, { class: `piece${card ? ' card' : ''}${source === 'deduced' ? ' deduced' : ''}`,
    title: dotted(one.name, one.title, words) },
  icon(KINDS[one.kind], one.kind), el('span', el('b', card ? one.title : one.name || one.title), card && el('small', one.name || say(`kind.${one.kind}`)),
    card && time.at === null && one.kind === 'feature' && tasks(one.item)),
  blocked && el('span.mark', icon('stop', 'bad'), card && say('stage.blocked')), stage === 'ready' && icon('flag'), el('span.heard', ` ${card ? '' : one.title}, ${words}`)));
}

function group(name, project, all) {
  const list = `${name}\n${project.root}`;
  const several = made.shown.length > 1;
  const left = all.length - (several ? FEW : MANY);
  const open = whole.has(list) || left < 2;
  return el('div.group', { 'data-key': list }, several && el('h4', project.name), el('ul', all.slice(0, open ? all.length : -left).map(piece)),
    left > 1 && press('line-more', { class: 'more', 'data-list': list, 'aria-expanded': open }, open ? say('less') : say('more', { n: left })));
}

const late = ([one, a], [other, b]) => (b.since ?? 0) - (a.since ?? 0) || other.name.localeCompare(one.name, undefined, { numeric: true });

/** Whether one of them waits for a person: its project goes first in the station. */
const waits = (some) => Number(some.some(([, one]) => one.stage === 'approval'));

function station([name, mark], found) {
  const all = found.filter(([, one]) => (one.stage === 'ready' ? 'approval' : one.stage) === name).sort((a, b) => (a[1].stage === 'ready') - (b[1].stage === 'ready') || late(a, b));
  const features = all.filter(([one]) => one.kind === 'feature').length;
  const ready = all.filter(([, one]) => one.stage === 'ready').length; // approved and not begun: nobody waits for them
  return el('li', { class: all.length ? 'station' : 'station empty', 'data-key': name }, el('span.disc', icon(mark)),
    el('h3', say(`stage.${name}`), ' ', el('b', features - ready), ready > 0 && el('small', icon('flag'), say('stage.ready'), ' ', el('b', ready)), all.length > features && el('small', say('line.changes', { n: all.length - features }))),
    el('div.groups', made.shown.map((project) => [project, all.filter(([one]) => one.project === project)]).sort((one, other) => waits(other[1]) - waits(one[1])).map(([project, some]) => some.length > 0 && group(name, project, some))));
}

const unplaced = (all) => all.length > 0 && el('details.unplaced', el('summary', icon('open'), icon('unknown'), say('line.unplaced', { n: all.length })),
  el('ul', all.map(([one]) => el('li', { 'data-key': one.id }, el('b', one.name), ' ', one.title,
    el('small', one.project.name, ' · ', time.at === null ? say('line.status', { status: one.item.status }) : say('source.null'))))));

/* Beside it */

function told(one) {
  if (one.event === 'merge') return plain(one.text);
  const name = [`${one.event}.${one.result}`, one.event].find((each) => has(`event.${each}`));
  return name ? say(`event.${name}`, { phase: '—', phases: '—', caught: '—', missed: '—', action: '—', ...one, to: STATUS[one.to] ? say(`stage.${STATUS[one.to]}`) : one.to,
    reason: say(`reason.${one.reason || 'other'}`) }) : one.event; // a later version can add one
}

/** What happened; with `only`, those that it lets through, or nothing. */
function feed(title = say('feed'), only = null) {
  const seen = made.feed.filter((one) => (time.at === null || one.at <= time.at) && (!only || only(one))).slice(-FEED).reverse();
  if (only && !seen.length) return null;
  return [el('h2', title), seen.length ? el('ol.feed', seen.map((one) => {
    const good = one.result === 'pass';
    const about = one.event === 'merge' ? dotted(say(`kind.${one.kind}`), one.source && say('source.deduced')) : one.features.map((key) => one.project.features.find((item) => item.key === key)?.title || key).join(', ');
    return happened(one.id, one.event === 'merge' ? icon(KINDS[one.kind], one.kind) : one.event === 'verification' ? icon(good ? 'check' : 'cross', good ? 'good' : 'bad') : icon(EVENTS[one.event] || 'work'),
      told(one), dotted(!only && about, !only && made.shown.length > 1 && one.project.name, momentOf(one.at)));
  })) : el('p', say('source.null'))];
}

const detail = (one) => [time.back('feed'), el('h2', { tabindex: -1 }, opens(one.project, { feature: one.item?.key }, one.title)),
  el('p', dotted(say(`kind.${one.kind}`), one.name, one.project.name)), page.talk?.(its(one.project.root), { 'data-branch': one.branch, 'data-what': one.title }),
  el('ol.feed', one.path.map((step) => happened(step.stage, icon(STAGES.find(([name]) => name === step.stage)[1]), say(`stage.${step.stage}`),
    step.from === null ? say('source.null') : [momentOf(step.from), ' · ', say(`source.${step.source}`)])))];

export function line(data, now) {
  model(data, now);
  const { all, work, strip: drawing, x } = made;
  const found = work.map((one) => [one, placed(one, time.at)]).filter(([, where]) => where);
  const known = found.filter(([, where]) => where.stage);
  const features = known.filter(([one]) => one.kind === 'feature').map(([, where]) => where.stage);
  const blocked = known.filter(([, where]) => where.blocked && GOING.includes(where.stage)).length;
  const lost = found.length - known.length;
  const number = (stage) => features.filter((one) => one === stage).length;
  const picked = work.find((one) => one.id === time.picked);
  const open = picked?.kind === 'feature' && picked;
  const when = time.at === null ? say('now') : momentOf(time.at);
  return [el('div.time', el('div.top-line',
    el('h1.say', rich([say('line.say', { when, going: features.filter((one) => GOING.includes(one)).length, blocked: blocked ? count('line.blocked', blocked) : '', main: number('main') }),
      number('approval') ? count('line.approval', number('approval')) : '', number('ready') ? count('line.ready', number('ready')) : '',
      lost ? say('line.lost', { n: lost }) : ''].join(''))), time.chips(all)),
  made.feed.length > 0 && time.bar(say('line.history'), when, time.at === null ? 1 : x(time.at), drawing.isConnected ? svg('svg', { 'data-key': drawing.dataset.key, 'data-kept': 'yes' }) : drawing),
  !open && el('ul.legend', Object.keys(KINDS).map((kind) => el('li', icon(KINDS[kind], kind), say(`kind.${kind}`), ' ', el('b', known.filter(([one]) => one.kind === kind).length)))),
  el('div.ground', { 'data-ground': 'line' }, open ? chain.chain(open, time, now) : [el('ol.stations', STATIONS.map((one) => station(one, found))), !all.length && el('p', say('line.none')), unplaced(found.filter(([, where]) => !where.stage))]),
  el('aside.aside', open ? chain.beside(open, time, now, feed(say('chain.also'), (one) => APART.includes(one.event) && one.project.root === open.project.root && one.features.includes(open.item.key))) : picked ? detail(picked) : feed()))];
}
