// The card of a sub-agent: what it was given, each task of its phase, the part of them that is done, and the pieces where it works.
import { dotted, el, icon, press, svg } from './draw.js';
import { learn, say, timeOf } from './text.js';
import { TEXT } from './text-task.js';

learn(TEXT);

const LOOK = { build: 'feature', review: 'amendment', fix: 'fix' }; // the colour of each kind of work
export const lookOf = (work) => LOOK[work] || 'other';
const PLACES = 2; // pieces named in a card; the rest are counted

/** The title of a phase without its number, which is said apart. */
export const bare = (title) => (title || '').replace(/^(?:phase|fase)\s+\w+\s*[—–:-]\s*/i, '');

/** The tasks at a moment, or now when `at` is null: [task, state], with `done`, `lost` (it has a mark, and nobody knows of when),
 * `now` (the first without a mark, of one that works) or `todo`. Null when they are not known. */
export function tasksAt({ tasks }, at, working) {
  if (!tasks?.list?.length) return null;
  let first = working;
  return tasks.list.map((one) => {
    if (one.done && (at === null || (one.at !== null && one.at <= at))) return [one, 'done'];
    if (one.done && one.at === null) return [one, 'lost'];
    const now = first;
    first = false;
    return [one, now ? 'now' : 'todo'];
  });
}

const literal = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
/** The feature that the title of an agent names, when it names one alone. */
export function namedIn(title, features = []) {
  const all = features.filter(({ key }) => new RegExp(`(?<![\\w-])${literal(key)}(?![\\w-])`, 'i').test(title));
  return all.length === 1 ? all[0].key : null;
}
/** Whether an agent built this phase: its record says it, or its title gives it. */
export const built = ({ feature, work, tasks, given }, key, n) => feature === key && !['review', 'spec'].includes(work) && (tasks ? tasks.source === 'log' && tasks.phase === n
  : new RegExp(`^\\W*((${literal(key)}|haz|construye|implement|build|la|the)\\W+)*(phase|fase)\\W*${n}(?!\\d)`, 'i').test(given));

const number = (all, state) => all.filter(([, one]) => one === state).length;
/** How many are done, in words. */
export const counted = (all) => all && dotted(say('duty.tasks', { done: number(all, 'done'), all: all.length }), number(all, 'lost') > 0 && say('duty.lost', { n: number(all, 'lost') }));

/** The part of the tasks that is done, and after it, in grey, the part whose moment is not recorded. */
const ring = (all) => arc(number(all, 'done') / all.length, number(all, 'lost') / all.length);
export function arc(done, lost) {
  const circle = (part, kind) => svg('circle', { class: kind, cx: 26, cy: 26, r: 24, pathLength: 1, look: { '--part': part } });
  return svg('svg.ring', { viewBox: '0 0 52 52' }, circle(1), circle(done + lost, 'lost'), circle(done, 'done'));
}

const row = ([one, state], whole) => el('li', { class: state === 'now' ? 'going' : state, title: whole ? null : one.text }, el('i.bead', state === 'done' && icon('check')), el('span', one.text),
  state === 'now' ? el('small', dotted(say('duty.now'), say('source.deduced'))) : state === 'lost' ? el('small', say('source.null'))
    : whole && state === 'done' && one.at ? el('small', say('duty.done.at', { time: timeOf(one.at) })) : el('small.heard', say(`duty.${state}`)));

/** Those that fit in `room` lines: around the one in progress, and how many are not shown. */
function near(all, room) {
  if (all.length <= room) return [all, 0];
  const lines = Math.max(1, room - 1);
  const next = all.findIndex(([, state]) => state === 'now' || state === 'todo');
  const from = Math.min(all.length - lines, Math.max(0, next < 0 ? all.length : next - (lines > 1 ? 1 : 0)));
  return [all.slice(from, from + lines), room > 1 ? all.length - lines : 0];
}

export const whole = (all) => el('ul.tasks.every', { 'aria-label': say('duty.list') }, all.map((one) => row(one, true)));

/** The pieces where it works: each one opens the map on it. */
export function places(one, most = Infinity) {
  const all = one.pieces || [];
  return all.length > 0 && [most < Infinity && [say('duty.in'), ' '], all.slice(0, most).map(({ id, name }) => press('map-open', { class: 'to-piece', 'data-root': one.project.root, 'data-id': id, 'aria-label': say('duty.open', { name }), title: name }, name)),
    all.length > most && [' ', say('more', { n: all.length - most })], one.pieces_source === 'deduced' && ` · ${say('source.deduced')}`];
}

/** What a card has, and how tall it is with that: `wide`, with its tasks beside, and `narrow`, with them below. task.css has the same sizes. */
export function measured(all, { room, place, about }) {
  const [shown, left] = all ? near(all, room) : [[], 0];
  const now = shown.some(([, state]) => state === 'now');
  const lines = shown.length * 24 + (left > 0 ? 24 : 0);
  const title = room > 1 ? 41 : 21;
  return { shown, left, few: room < 2, wide: Math.max(44 + title + (place || about ? 24 : 0), lines + (now ? 18 : 0) + 22, 76),
    narrow: (all ? 101 : 81) + (place ? 24 : 0) + (about ? 20 : 0) + (shown.length ? lines + (now ? 34 : 0) + 8 : 0) };
}

/** `words`: {mark, word, time, phase, title, about, pick}, already made by the view. `size` is of `measured`. */
export function card(one, all, size, words, given) {
  const { mark, word, time, phase, title, about, pick } = words;
  const place = places(one, PLACES);
  return el('li', { ...given, class: `duty ${lookOf(one.work)} ${given.class}${size.few ? ' few' : ''}` }, el('span.disc', all && ring(all), icon(mark)),
    el('div.what', el('small.how', el('b', word), ' · ', time, phase && ` · ${phase}`, all && ` · ${counted(all)}`), pick(title),
      (place || about) && el('div.under', place && el('small.spot', place), about && el('small.about', about))),
    size.shown.length > 0 && el('ul.tasks', { 'aria-label': say('duty.list') }, size.shown.map((task) => row(task)), size.left > 0 && el('li.rest', el('span', say('more', { n: size.left })))));
}

export function ties(items, tops, { lead }, kind) {
  const from = lead + 31;
  return svg(`svg.ties.${kind}`, {}, items.map(({ one, where, wide, past }, index) => {
    const to = tops[index] + (kind === 'across' ? wide / 2 : past ? 22 : 34);
    return one && svg('path', { 'data-key': one.id, class: `${lookOf(one.work)} is-${where.state}`, pathLength: 1, d: kind === 'across' ? `M117 ${from}C186 ${from} 162 ${to} 216 ${to}` : `M20 ${lead + 41}L20 ${to - 12}Q20 ${to} 32 ${to}` });
  }));
}

const PHASES = 24; // in segments
/** The phases of a feature, as a bar. */
export function progress({ name, phases, done }) {
  const said = say('goal', { done, all: phases.length });
  const now = phases.filter(({ state }) => state === 'now').map(({ title }) => title);
  return el('div.goal', el('b', name), el('small', said), phases.length > PHASES ? el('i.progress', { look: { '--x': done / phases.length } })
    : el('div.legs', { role: 'img', 'aria-label': dotted(said, now.length > 0 && `${say('duty.now')}: ${now.join(', ')}`) }, phases.map(({ title, state }) => el('i', { class: state === 'now' ? 'going' : state, title: dotted(title, say(`duty.${state}`)) }))));
}
