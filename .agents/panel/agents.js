// The view Agents: each session in the centre of its sub-agents, now or at a moment of a day of the last 14, and who works.
import { cliOf, dayName, drawing, fortnight, table, unseen } from './day.js';
import { dotted, el, icon, press, rich, svg } from './draw.js';
import { tasks } from './line.js';
import { most, seat, seated, SEATS, spans, stateAt } from './place.js';
import { clockwork, page, waiting } from './play.js';
import { opens } from './read.js';
import { clock, count, length, momentOf, say, timeOf } from './text.js';

// What a sub-agent does, by the record that joins it, and how it can end: the icon of each one.
const WORK = { spec: 'doc', build: 'build', fix: 'fix', review: 'eye', other: 'task' };
const ENDS = { log: 'check', session: 'back', limit: 'unknown' };
const LINGER = 60; // seconds that one that finished stays, to be seen
const IDLE = 300; // without anybody at work, more than this is not played
const [SESSIONS, LAST, LISTED] = [12, 6, 20]; // that are drawn at once; of those that finished; of those that work

const seats = new Map(); // session -> its seats
let held = null; // { day, projects } of the last answer
let day = null; // null is today
let open = false; // the table of the day
let failed = false;
let made = {}; // what is worked out of an answer
let wake = null;
const time = clockwork('agents', () => made, (to) => {
  const next = made.bars.some((one) => one.from <= to && (one.to === null || one.to > time.at)) ? 0 : made.events.find((one) => one > to);
  return next - to > IDLE ? next - 30 : to;
});

/** Asks for the day that is shown: today each time, another one once. */
export async function swarm(data, now) {
  const wanted = day || dayName(now);
  if (held?.day === wanted && wanted !== dayName(now)) return;
  const said = await page.get(`/agents?day=${encodeURIComponent(wanted)}`);
  if (wanted !== (day || dayName(now))) return;
  failed = !said;
  if (said) held = { day: wanted, projects: said.projects };
}

function model(data, now) {
  const chosen = [...time.chosen].join('\n');
  if (made.data === data && made.held === held && made.chosen === chosen) return;
  const known = new Map(data.projects.map((one) => [one.root, one]));
  const active = data.projects.map((one) => [one, held.projects.find(({ root }) => root === one.root)?.days || []]).filter(([one, days]) => days.some(Boolean) || one.overview?.working);
  const all = held.projects.flatMap(({ root, agents }) => agents.map((one) => ({ ...one, root, id: [root, one.session, one.id, one.from].join('\n'), centre: `${root}\n${one.session}`,
    origin: known.get(root)?.name || root, project: known.get(one.home) || { root: one.home, name: one.home } }))).filter((one) => time.has(one.project));
  const bars = all.flatMap((one) => spans(one).map(([from, to, ended]) => ({ one: at(one, from), from, to, ended }))).sort((one, other) => one.from - other.from);
  const start = new Date(`${held.day}T00:00:00`).getTime() / 1000;
  const live = held.day === dayName(now);
  const first = Math.max(start, bars[0]?.from || 0);
  const end = Math.max(first + 600, live ? now : Math.min(start + 86400, Math.max(...bars.map((one) => one.to ?? now))));
  const top = most(bars.map((one) => [one.from, one.to ?? now]));
  made = { data, held, chosen, all, bars, live, first, end, now, most: top.top, at: live ? null : top.at ?? end, // another day opens when the most were at work
    active: active.map(([one]) => one), several: data.projects.length > 1,
    counts: Array.from({ length: 14 }, (_, index) => active.filter(([one]) => time.has(one)).reduce((sum, [, days]) => (days[index] == null ? sum : sum + days[index]), null)),
    events: [...new Set(bars.flatMap(({ from, to }) => [from, to]))].filter((one) => one !== null && one >= first && one <= end).sort((one, other) => one - other),
    x: (at) => Math.min(1, Math.max(0, (at - first) / (end - first))), t: (x) => first + x * (end - first) };
}

/* What each one is */

/** One with the order of its session at `from`. */
const at = (one, from) => ({ ...one.orders?.findLast(([begun, , to]) => begun <= from && !(to < from && to))?.[1], ...one });
/** [each one, its state] at a moment, but those without any. */
const states = (moment, linger) => made.all.map((one) => [one, stateAt(one, moment, linger)]).filter(([, where]) => where).map(([one, where]) => [at(one, where.from), where]);
const talks = ({ kind }) => kind === 'session';
const featureOf = (one) => one.feature && one.project.features?.find((item) => item.key === one.feature || item.id === one.feature);
const nameOf = (one) => (talks(one) ? one.order ? say('session.order') : say('session') : one.type || say('agent'));
/** What it does: of an order, how its text begins; of a sub-agent, its feature, or the order of its session. */
const titleOf = (one) => (talks(one) && one.title) || featureOf(one)?.title || one.feature || one.title || nameOf(one);
/** The way to its order or to its spec, or nothing. */
const link = (one, name, item = featureOf(one)) => (one.order && (talks(one) || !item) ? press('orders-see', { 'data-root': one.root, 'data-id': one.order }, name)
  : item?.spec && opens(one.project, { feature: item.key }, name));
const markOf = (one, where) => (where.state !== 'working' ? ENDS[where.ended] : talks(one) ? 'team' : WORK[one.work || 'other']);
const wordOf = (one, where) => (where.state !== 'working' ? say(`ended.${where.ended}`) : say(`work.${talks(one) ? (one.order ? 'order' : 'session') : one.work || 'other'}`));

/** The phase that a sub-agent builds: the one that was handed out, or now, without it, the first that is open. */
function phaseOf(one) {
  const phases = (featureOf(one)?.phases || []).filter((phase) => !phase.closing);
  const n = one.phase || (/build|fix/.test(one.work) && time.at === null && made.live && phases.findIndex((phase) => phase.open) + 1);
  return n > 0 && el('small', say('phase', { n, all: Math.max(phases.length, n), title: (phases[n - 1]?.title || '').replace(/^(?:phase|fase)\s+\w+\s*[—–:-]\s*/i, '') }), !one.phase && [' · ', say('source.deduced')]);
}

/* The swarm */

function member([one, where], number, crowded) {
  const { x, y } = seat(number);
  const words = [...new Set([nameOf(one), wordOf(one, where), titleOf(one), one.feature, cliOf(one.cli), one.project.name])].filter(Boolean).join(', ');
  return time.pick(one.id, { class: `agent ${where.state}`, 'data-key': one.id, 'aria-label': words, title: words, look: { '--x': x, '--y': y } },
    el('span.disc', icon(markOf(one, where))), !crowded && [one.work && el('small', say(`work.${one.work}`)), el('small.task', titleOf(one))]);
}

function cell({ key, session, members }) {
  const placed = seats.get(key).slice(0, SEATS).map((id, number) => [members.find(([one]) => one.id === id), number]).filter(([pair]) => pair);
  const rings = Math.max(0, ...placed.map(([, number]) => seat(number).ring + 1));
  const size = [90, 170, 224, 278][rings];
  const [one, where] = session || [members[0][0], { state: 'quiet' }];
  const name = where.state === 'working' ? titleOf(one) : one.title || say('session.over');
  const words = [name, one.origin, cliOf(one.cli), session ? wordOf(one, where) : say('session.unknown')].join(', ');
  return el('li', { class: `cell rings-${rings}`, 'data-key': key, 'data-fly': key, look: { '--size': size } }, svg('svg.ties', { viewBox: `${-size} ${-size} ${2 * size} ${2 * size}`, 'aria-hidden': 'true' }, placed.map(([[its, { state }], number]) => {
    const { x, y } = seat(number);
    return svg('line', { 'data-key': its.id, class: state, x1: 0, y1: 0, x2: x, y2: y });
  })),
  time.pick(one.id, { class: `centre ${where.state}`, disabled: !session, 'aria-label': words, title: words },
    el('span.disc', icon(where.ended ? markOf(one, where) : 'team')), el('b.task', name), el('small', dotted(cliOf(one.cli), made.several && one.origin)), members.length > placed.length && el('small', say('more', { n: members.length - placed.length }))),
  placed.map(([pair, number]) => member(pair, number, rings > 1)));
}

/** The sessions with somebody at work or that has just finished, in the order they came. Everybody keeps their seat. */
function cells(found) {
  const groups = new Map();
  for (const pair of found) {
    const { centre, kind } = pair[0];
    if (!groups.has(centre)) groups.set(centre, { key: centre, session: null, members: [] });
    if (kind === 'session') groups.get(centre).session = pair;
    else groups.get(centre).members.push(pair);
  }
  for (const key of seats.keys()) if (!groups.has(key)) seats.delete(key);
  for (const [key, { members }] of groups) seats.set(key, seated(seats.get(key) || [], members.map(([one]) => one.id)));
  return [...seats.keys()].map((key) => groups.get(key));
}

/* Beside it */

function row([one, where], moment, live) {
  const working = where.state === 'working';
  const passed = (working ? moment : where.to) - where.from;
  const who = dotted(wordOf(one, where), cliOf(one.cli), (!talks(one) || !working) && nameOf(one), talks(one) && featureOf(one)?.title, one.feature, made.several && one.project.name);
  const unknown = !one.feature && say('work.unknown');
  return el('li', { 'data-key': one.id }, icon(markOf(one, where)), el('div', el('b', link(one, titleOf(one)) || press('agents-pick', { 'data-id': one.id, 'aria-label': unknown ? dotted(unknown, who) : null }, unknown || titleOf(one))),
    el('small', who), el('small', say('from', { time: timeOf(where.from) }), ' · ', working && live ? el('time', { 'data-since': where.from }, clock(passed)) : length(passed)), working && phaseOf(one), working && live && !talks(one) && tasks(featureOf(one))));
}

const list = (all, moment, live) => el('ol.feed', all.map((pair) => row(pair, moment, live)));
/** Who works: now, below the title; in the past, beside, where they do not move the drawing. */
const workers = (busy, moment, live) => busy.length > 0 && [list(busy.toSorted((a, b) => b[1].from - a[1].from).slice(0, LISTED), moment, live), busy.length > LISTED && el('p.quiet', say('more', { n: busy.length - LISTED }))];

function beside(busy, moment, live) {
  const one = made.all.find(({ id }) => id === time.picked);
  if (one) return detail(one, moment, live);
  const last = states(moment, Infinity).filter(([, where]) => where.to !== null && where.to <= moment).sort((a, b) => b[1].to - a[1].to).slice(0, LAST);
  return (last.length > 0 || !live) && [!live && [el('h2', say('beside', { n: busy.length })), workers(busy, moment, live)], last.length > 0 && [el(live ? 'h2' : 'h3', say('beside.over')), list(last, moment, live)]];
}

function detail(picked, moment, live) {
  const where = stateAt(picked, moment, Infinity) || { ...picked, state: 'finished' };
  const one = at(picked, where.from);
  const facts = { who: nameOf(one), project: one.project.name, session: one.home !== one.root && one.origin, cli: cliOf(one.cli), start: [momentOf(where.from), one.started === false && [' · ', say('session.unstarted')]],
    length: length((where.state === 'working' ? moment : where.to) - where.from), end: wordOf(one, where),
    feature: one.feature ? [opens(one.project, { feature: featureOf(one)?.key }, featureOf(one)?.title || one.feature), ' · ', one.feature, one.source === 'deduced' && [' · ', say('source.deduced')]] : say('source.null') };
  return [time.back('all'), el('h2', { tabindex: -1 }, link(one, titleOf(one)) || titleOf(one)),
    el('dl.facts', Object.entries(facts).map(([name, value]) => value && el('div', el('dt', say(`fact.${name}`)), el('dd', value)))), el('p', phaseOf(one), live && tasks(featureOf(one)))];
}

export function agents(data, now) {
  if (!held) return [el('p.quiet', failed ? say('read.failed') : waiting())];
  model(data, now);
  const { all, bars, active, live: today, first, end, x } = made;
  const live = time.at === null && today;
  const moment = live ? now : time.at ?? made.at;
  const linger = live ? LINGER : time.playing ? (end - first) / 45 : 0;
  const found = states(moment, linger);
  const busy = found.filter(([, where]) => where.state === 'working');
  const groups = cells(found);
  clearTimeout(wake); // who finished has to leave
  const leaving = live ? found.filter(([, where]) => where.to !== null).map(([, where]) => where.to + LINGER + (where.state === 'leaving') - Date.now() / 1000) : [];
  if (leaving.length) wake = setTimeout(() => page.draw(), Math.max(0.2, Math.min(...leaving)) * 1000 + 50);
  const projects = new Set(busy.map(([one]) => one.project.root)).size;
  const when = live ? say('now') : momentOf(moment);
  const side = active.length > 0 && beside(busy, moment, live);
  return [el('div.time', el('div.top-line',
    el('h1.say', rich([`${when}: `, busy.length ? count('busy', busy.length) + count('busy.in', projects) : say('busy.none'), all.length ? say('born', { n: all.length, most: made.most }) : ''].join(''))), time.chips(active, (one) => one.overview?.working), live && workers(busy, moment, live),
    bars.length > 0 && el('ul.legend', Object.entries({ ...WORK, ...ENDS }).map(([name, mark]) => el('li', icon(mark), say(`${name in WORK ? 'work' : 'ended'}.${name}`))))),
  el('div.ground.swarm', { 'data-ground': 'agents' }, groups.length ? el('ul.cells', groups.slice(0, SESSIONS).map(cell))
    : el('div.nobody', icon('team'), el('p', say('nobody')), !active.length && el('p', say('nobody.ever'))), groups.length > SESSIONS && el('p.quiet', say('more', { n: groups.length - SESSIONS }))),
  bars.length > 0 && time.bar(say('days'), when, x(moment), drawing(made, moment, time.picked), live),
  active.length > 0 && el('div.below', fortnight(made), bars.length > 0 && press('agents-table', { class: 'more', 'aria-expanded': open }, open ? say('less') : say('table')), bars.length > 0 && open && table(made, nameOf)),
  unseen(data.projects.filter(time.has)),
  side && el('aside.aside', side))];
}

/** Goes to a day, null for today, and asks for it. */
function visit(wanted) {
  time.stop();
  day = wanted;
  [time.at, time.picked] = [null, null];
  page.ask();
}

export const acts = { ...time.acts,
  'agents-now': () => visit(null),
  'agents-day': ({ day: wanted }) => visit(wanted === dayName(Date.now() / 1000) ? null : wanted),
  'agents-table': () => { open = !open; },
  /** From the view of the projects: that one alone. */
  team({ root }) {
    time.chosen.clear();
    time.chosen.add(root);
    location.hash = `${location.hash.slice(1).split('/')[0]}/agents`;
  } };

export function stop() {
  time.stop();
  clearTimeout(wake);
}
