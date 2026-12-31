import { stepOf, titled } from './chain.js';
import { agentsCount, cliOf, dayName, drawing, fortnight, joined, table, unseen } from './day.js';
import { chip, dotted, el, enter, facts, icon, its, press, rich, svg, ticking } from './draw.js';
import { inOrder, most, spans, stacked, stateAt } from './place.js';
import { clockwork, page, waiting } from './play.js';
import { opens } from './read.js';
import { bare, built, card, counted, measured, namedIn, places, progress, tasksAt, ties, whole } from './task.js';
import { count, length, momentOf, say } from './text.js';

const WORK = { spec: 'doc', build: 'build', fix: 'fix', review: 'eye', other: 'task' };
const ENDS = { log: 'check', session: 'back', limit: 'unknown' };
const LINGER = 60; // seconds that a session without agents stays once it finished
const IDLE = 300; // without anybody at work, more than this is not played
const [SESSIONS, CARDS, FEW] = [12, 20, 4]; // that are drawn at once; of a session, at work or finished; of those that finished, until more are asked for

const seats = new Map(); // session -> its sub-agents at work, in their order
const unfolded = new Set(); // sessions whose finished sub-agents the person asked for
let held = null; // { day, projects } of the last answer
let day = null; // null is today
let open = false; // the table of the day
let state = '';
let only = null; // the phase whose agents are shown: {root, feature, step}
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
  const chosen = [...time.chosen, only?.root, only?.feature, only?.step.id].join('\n');
  if (made.data === data && made.held === held && made.chosen === chosen) return;
  const known = new Map(data.projects.map((one) => [one.root, one]));
  const active = data.projects.map((one) => [one, held.projects.find(({ root }) => root === one.root)?.days || []]).filter(([one, days]) => days.some(Boolean) || one.overview?.working);
  let all = held.projects.flatMap(({ root, agents }) => agents.map((one) => ({ ...one, root, id: [root, one.session, one.id, one.from].join('\n'), centre: `${root}\n${one.session}`,
    origin: known.get(root)?.name || root, project: known.get(one.home) || { root: one.home, name: one.home } }))).map((one) => {
    const feature = !one.feature && one.given && namedIn(one.given, one.project.features);
    return feature ? { ...one, feature, source: 'deduced' } : one;
  }).filter((one) => time.has(one.project));
  if (only) {
    const its = all.filter((one) => one.kind === 'agent' && one.project.root === only.root && built(one, only.feature, only.step.n));
    all = [...all.filter((one) => one.kind === 'session' && its.some(({ centre }) => centre === one.centre)), ...its];
  }
  const bars = all.flatMap((one) => spans(one).map(([from, to, ended]) => ({ one: at(one, from), from, to, ended }))).sort((one, other) => one.from - other.from);
  const start = new Date(`${held.day}T00:00:00`).getTime() / 1000;
  const live = held.day === dayName(now);
  const first = Math.max(start, bars[0]?.from || 0);
  const end = Math.max(first + 600, live ? now : Math.min(start + 86400, Math.max(...bars.map((one) => one.to ?? now))));
  const top = most(bars.filter(({ one }) => !only || !talks(one)).map((one) => [one.from, one.to ?? now]));
  made = { data, held, chosen, all, bars, live, first, end, now, most: top.top, at: live ? null : top.at ?? end, // another day opens when the most were at work
    active: active.map(([one]) => one), several: data.projects.length > 1,
    counts: Array.from({ length: 14 }, (_, index) => active.filter(([one]) => time.has(one)).reduce((sum, [, days]) => (days[index] == null ? sum : sum + days[index]), null)),
    events: [...new Set(bars.flatMap(({ from, to }) => [from, to]))].filter((one) => one !== null && one >= first && one <= end).sort((one, other) => one - other),
    led: new Set(all.filter(({ kind }) => kind === 'agent').map(({ centre }) => centre)),
    x: (at) => Math.min(1, Math.max(0, (at - first) / (end - first))), t: (x) => first + x * (end - first) };
}

/* What each one is */

const at = (one, from) => ({ ...one.orders?.findLast(([begun, , to]) => begun <= from && !(to < from && to))?.[1], ...one });
const states = (moment, linger) => made.all.map((one) => [one, stateAt(one, moment, talks(one) && !made.led.has(one.centre) ? linger : Infinity)]).filter(([, where]) => where).map(([one, where]) => [at(one, where.from), where]);
const works = ({ state }) => state === 'working';
const talks = ({ kind }) => kind === 'session';
const featureOf = (one) => one.feature && one.project.features?.find((item) => item.key === one.feature || item.id === one.feature);
const nameOf = (one) => (talks(one) ? one.order ? say('session.order') : say('session') : one.type || say('agent'));
const phaseOf = ({ tasks }) => tasks && { n: tasks.phase, all: tasks.of, title: bare(tasks.title), deduced: tasks.source === 'deduced' };
const titleOf = (one, none = say('duty.unknown')) => (talks(one) ? one.title || nameOf(one) : one.given || phaseOf(one)?.title || featureOf(one)?.title || one.feature || one.title || none);
const link = (one, name, item = featureOf(one)) => (one.order && (talks(one) || !item) ? press('orders-see', { 'data-root': one.root, 'data-id': one.order }, name)
  : item?.spec && opens(one.project, { feature: item.key }, name));
const markOf = (one, where) => (!works(where) ? ENDS[where.ended] : talks(one) ? 'team' : WORK[one.work || 'other']);
const wordOf = (one, where) => (!works(where) ? say(`ended.${where.ended}`) : say(`work.${talks(one) ? (one.order ? 'order' : 'session') : one.work || 'other'}`));

/* The sessions and their cards */

const phased = (one, phase = phaseOf(one)) => phase && dotted(say('duty.phase', phase), one.given && phase.title, phase.deduced && say('source.deduced'));
const passed = ({ from }, moment, live) => (live ? ticking(from, moment) : length(moment - from));
/** Below its title: the feature, unless that is the title or the session says it, or who it is; and its project, when the session is of another. */
function aboutOf(one, goal) {
  const item = featureOf(one);
  const name = item?.title || one.feature;
  const said = [one.feature && one.feature === goal?.feature ? null : name && name !== titleOf(one) ? link(one, name, item) || name : link(one, one.feature || say('session.order')) || nameOf(one), one.home !== one.root && one.project.name].filter(Boolean);
  return said.flatMap((part, index) => (index ? [' · ', part] : [part]));
}

function sized(members, moment, live, all, goal) {
  const room = all < 3 ? 8 : all < 6 ? 4 : 1;
  return members.map(([one, where]) => {
    const [tasks, about] = [tasksAt(one, live ? null : moment, true), aboutOf(one, goal)];
    return { one, where, tasks, about: about.length > 0 && about, ...measured(tasks, { room, place: one.pieces?.length > 0, about: about.length > 0 }) };
  });
}

function duty({ one, where, tasks, about, rest, ...size }, wide, narrow, moment, live, goal) {
  const look = { '--y': `${wide}px`, '--h': `${size.wide}px`, '--y2': `${narrow}px`, '--h2': `${size.narrow}px` };
  if (!one) return el('li.duty.past', { 'data-key': 'rest', look }, press('agents-rest', { class: 'more', 'data-id': rest.key, 'aria-expanded': rest.open }, rest.open ? dotted(say('less'), rest.left > CARDS - FEW && say('more', { n: rest.left + FEW - CARDS })) : count('duty.more', rest.left)));
  const over = !works(where);
  const same = goal && one.feature === goal.feature; // the session says it
  const title = titleOf(same ? { ...one, feature: null } : one, over || same ? nameOf(one) : undefined);
  const words = dotted(...new Set([nameOf(one), wordOf(one, where), title, one.feature, cliOf(one.cli), one.project.name]));
  const pick = (name) => time.pick(one.id, { class: 'aim', 'aria-label': words, title: words }, name);
  const given = { class: `is-${where.state}`, 'data-key': one.id, look };
  const parts = where.stretches > 1 && say('agents.stretches', { n: where.stretches });
  if (over) return el('li', { ...given, class: 'duty past' }, icon(ENDS[where.ended]), pick(title), el('small', dotted(one.work && say(`did.${one.work}`), parts, length(where.spent), wordOf(one, where))));
  return card(one, tasks, size, { mark: markOf(one, where), word: wordOf(one, where), time: passed(where, moment, live), phase: dotted(phased(one), parts), title, about, pick }, given);
}

function goalOf(work, over) {
  const pool = (work.length ? work : over.slice(0, 1)).map(([one]) => one).filter(featureOf);
  const on = ({ feature }) => pool.filter((one) => one.feature === feature);
  const [one] = pool.toSorted((a, b) => on(b).length - on(a).length);
  if (!one) return null;
  const { key, title: name, phases: all } = featureOf(one);
  const busy = work.length ? on(one).map(({ tasks }) => tasks?.phase) : [];
  const phases = (all || []).map(({ title, tasks, done }, index) => ({ title, state: done === tasks ? 'done' : done || busy.includes(index + 1) ? 'now' : 'todo' }))
    .filter(({ title }) => !/^(phase\s*\d+\s*[—–:.-]\s*)?((closure|cierre)\b|(delivery|entrega)$)/i.test(title));
  return phases.length > 0 && { feature: one.feature, name: opens(one.project, { feature: key }, name || one.feature), phases, done: phases.filter(({ state }) => state === 'done').length };
}

function cell({ key, session, work, over }, moment, live, all, several) {
  const goal = live && goalOf(work, over); // of a past moment, nobody knows when each phase ended
  const open = unfolded.has(key);
  const items = [...sized(work.slice(0, CARDS), moment, live, all, goal), ...over.slice(0, open ? CARDS : FEW).map(([one, where]) => ({ one, where, past: true, wide: 34, narrow: 44 }))];
  if (over.length > FEW) items.push({ rest: { key, open, left: over.length - FEW }, wide: 28, narrow: 28 });
  const [wide, narrow] = ['wide', 'narrow'].map((name) => stacked(items.map((one) => one[name]), name === 'narrow', goal ? 50 : 0));
  const [one, where] = session || [(work[0] || over[0])[0], { state: 'quiet' }];
  const name = works(where) ? titleOf(one) : one.title || say('session.over');
  const waits = session && !works(where) && work.length > 0;
  const word = waits ? say('session.waits') : session ? wordOf(one, where) : say('session.unknown');
  const order = session && one.order && link(one, say('session.order'));
  const words = [name, one.origin, cliOf(one.cli), word].join(', ');
  const lost = over.filter(([, where]) => where.ended === 'limit').length;
  const summary = dotted(several && work.length && count('duty.work', work.length), several && over.length > lost && count('duty.over', over.length - lost),
    several && lost && count('agents.limit', lost), work.length > CARDS && say('more', { n: work.length - CARDS }));
  return el('li', { class: `cell${items.length ? ' led' : ''}`, 'data-key': key, 'data-fly': key, look: { '--tall': `${wide.tall}px`, '--tall2': `${narrow.tall}px`, '--lead': `${wide.lead}px`, '--lead2': `${narrow.lead}px` } },
    goal && progress(goal), items.length > 0 && [ties(items, wide.tops, wide, 'across'), ties(items, narrow.tops, narrow, 'down')],
    el('div', { 'data-key': 'host', class: `host is-${where.state}${works(where) || work.length ? ' busy' : ''}` }, el('span.disc', icon(where.ended && !waits ? markOf(one, where) : 'team')),
      el('div', time.pick(one.id, { class: 'aim', disabled: !session, 'aria-label': words, title: words }, name), el('small', dotted(cliOf(one.cli), made.several && one.origin)),
        el('small', order || (session ? word : null), works(where) && [' · ', passed(where, moment, live)]),
        summary && el('small', summary))),
    items.length > 0 && el('ol', { 'aria-label': say('duty.agents') }, items.map((each, index) => duty(each, wide.tops[index], narrow.tops[index], moment, live, goal))));
}

function cells(found) {
  const groups = new Map();
  for (const pair of found) {
    const { centre, kind } = pair[0];
    if (!groups.has(centre)) groups.set(centre, { key: centre, session: null, work: [], over: [] });
    if (kind === 'session') groups.get(centre).session = pair;
    else groups.get(centre)[works(pair[1]) ? 'work' : 'over'].push(pair);
  }
  for (const key of seats.keys()) if (!groups.has(key)) seats.delete(key);
  for (const [key, group] of groups) {
    [group.work, group.over] = joined(group);
    const ids = inOrder(seats.get(key) || [], group.work.map(([one]) => one.id));
    seats.set(key, ids);
    group.work = ids.map((id) => group.work.find(([one]) => one.id === id));
    group.last = group.work.length || group.session && works(group.session[1]) ? Number.MAX_VALUE : Math.max(group.over[0]?.[1].to ?? 0, group.session?.[1].to ?? 0);
  }
  return [...seats.keys()].map((key) => groups.get(key));
}

/* Beside it */

function detail(picked, moment, live) {
  const where = stateAt(picked, moment, Infinity) || { ...picked, state: 'finished' };
  const one = at(picked, where.from);
  const all = tasksAt(one, live ? null : moment, works(where));
  const said = { who: nameOf(one), project: one.project.name, session: one.home !== one.root && one.origin, cli: cliOf(one.cli), start: [momentOf(where.from), one.started === false && [' · ', say('session.unstarted')]],
    length: length((works(where) ? moment : where.to) - where.from), end: wordOf(one, where),
    feature: one.feature ? [opens(one.project, { feature: featureOf(one)?.key }, featureOf(one)?.title || one.feature), ' · ', one.feature, one.source === 'deduced' && [' · ', say('source.deduced')]] : say('source.null'),
    pieces: places(one) };
  return [time.back('all'), el('h2', { tabindex: -1 }, link(one, titleOf(one)) || titleOf(one)),
    facts(Object.entries(said).map(([name, value]) => [say(`fact.${name}`), value])), all && [el('h3', say('duty.list')), el('p', dotted(phased(one), counted(all))), whole(all)]];
}

export function agents(data, now) {
  if (!held) return [el('p.quiet', failed ? say('read.failed') : waiting())];
  model(data, now);
  const { all, bars, active, live: today, first, end, x } = made;
  const live = time.at === null && today;
  const moment = live ? now : time.at ?? made.at;
  const linger = live ? LINGER : time.playing ? (end - first) / 45 : 0;
  const found = states(moment, linger);
  const busy = found.filter(([, where]) => works(where));
  const counts = { working: 0, finished: 0, limit: 0 };
  const visible = new Set();
  for (const [one, where] of found) if (!talks(one)) {
    const key = where.ended === 'limit' ? 'limit' : where.state;
    counts[key]++;
    if (key === state) visible.add(one.id);
  }
  const groups = cells(found.filter(([one]) => !state || talks(one) || visible.has(one.id))).filter(({ work, over }) => !state || work.length || over.length);
  const filtered = state ? { ...made, chosen: [made.chosen, state, ...visible].join('\n'), bars: bars.filter(({ one }) => visible.has(one.id)) } : made;
  clearTimeout(wake); // who finished has to leave
  const leaving = live ? found.map(([, where]) => where.to + LINGER - Date.now() / 1000).filter((left) => left > 0) : [];
  if (leaving.length) wake = setTimeout(() => page.draw(), Math.min(...leaving) * 1000 + 50);
  const projects = new Set(busy.map(([one]) => one.project.root)).size;
  const when = live ? say('now') : momentOf(moment);
  const picked = all.find(({ id }) => id === time.picked && (!state || visible.has(id) || groups.some(({ session }) => session?.[0].id === id)));
  const newest = new Set([...groups].sort((one, other) => other.last - one.last).slice(0, SESSIONS));
  const shown = groups.filter((one) => newest.has(one));
  const drawn = shown.reduce((sum, { work }) => sum + work.length, 0);
  return [el('div.time', el('div.top-line',
    el('h1.say', only ? say('agents.only', { what: titled(only.step) }) : rich([`${when}: `, busy.length ? count('busy', busy.length) + count('busy.in', projects) : say('busy.none'), all.length ? say('born', { n: all.length, most: made.most }) : ''].join(''))), time.chips(active, (one) => one.overview?.working),
    only && el('div.only', el('p.quiet', agentsCount(all.filter((one) => !talks(one)))), press('line-open', { class: 'chip back', ...its(only.root, only.feature), 'data-step': only.step.id }, icon('back'), say('map.chain')), press('agents-all', { class: 'chip' }, say('all')))),
  el('div.chips', { role: 'group', 'aria-labelledby': 'agent-states' }, el('b.mark', { id: 'agent-states' }, say('agents.states')), ['', ...Object.keys(counts)].map((key) =>
    chip('agents-state', key === state, { 'data-state': key }, key ? count({ working: 'duty.work', finished: 'duty.over', limit: 'agents.limit' }[key], counts[key]) : say('all')))),
  page.room?.draw(data.projects.filter(time.has), live, busy),
  el('div', { class: `ground swarm${busy.length && (live || time.playing) ? ' moves' : ''}`, 'data-ground': 'agents' }, shown.length ? el('ul.cells', shown.map((one) => cell(one, moment, live, drawn, groups.length > 1)))
    : state ? el('p.quiet', say('agents.none'))
    : el('div.nobody', icon('team'), el('p', say('nobody')), !active.length && el('p', say('nobody.ever'))), groups.length > SESSIONS && el('p.quiet', say('more', { n: groups.length - SESSIONS }))),
  bars.length > 0 && time.bar(say('days'), when, x(moment), drawing(filtered, moment, time.picked), live),
  active.length > 0 && el('div.below', fortnight(made), bars.length > 0 && [press('agents-table', { class: 'more', 'aria-expanded': open }, say(open ? 'less' : 'table')), open && table(filtered, nameOf)]),
  unseen(data.projects.filter(time.has)),
  picked && el('aside.aside', detail(picked, moment, live)))];
}

function visit(wanted) {
  time.stop();
  day = wanted;
  [time.at, time.picked] = [null, null];
  page.ask();
}

export const acts = { ...time.acts,
  ...page.room?.acts,
  'agents-state': ({ state: key }) => { state = key; time.picked = null; },
  /** From a chain: those that built a phase, in the day when it began. */
  'agents-of'({ root, feature, id, from }) {
    state = '';
    only = { root, feature, step: stepOf(root, feature, id) };
    time.chosen.clear();
    acts['agents-day']({ day: dayName(Number(from)) });
    enter('agents');
  },
  'agents-all': () => { only = null; time.at = null; },
  'agents-now': () => visit(null),
  'agents-day': ({ day: wanted }) => visit(wanted === dayName(Date.now() / 1000) ? null : wanted),
  'agents-table': () => { open = !open; },
  'agents-rest': ({ id }) => { if (!unfolded.delete(id)) unfolded.add(id); },
  /** From the view of the projects: that one alone. */
  team({ root }) {
    only = null;
    time.chosen.clear();
    time.chosen.add(root);
    enter('agents');
  } };

export function stop() {
  page.room?.stop();
  time.stop();
  if (only) [only, day, time.at] = [null, null, null]; // it is of the way from a chain
  clearTimeout(wake);
}
