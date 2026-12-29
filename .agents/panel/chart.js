// The charts: bars that lie, for names, and that stand, for a time. One axis from zero, and each value by pointer and by keyboard:
// a chart is one stop of Tab, and the arrows go along its bars.
import { el, icon, sum } from './draw.js';
import { dateOf } from './text.js';

const DAY = 86400;
const LABELS = 6; // at most, below the bars
let held = null; // the bar that the keyboard is on: { id of its chart, its place }

/** The end of an axis: the first round number that is not less than `most`, and never zero. */
export function round(most) {
  const ten = 10 ** Math.max(0, Math.floor(Math.log10(Math.max(1, most))));
  return [1, 2, 4, 6, 8, 10].map((one) => one * ten).find((one) => one >= most) ?? Math.max(1, most);
}

/** What happened at some times, by days, weeks, months or years, those without anything too: [{ from, to, unit, all }].
 * One that a wrong clock put after now is in the last. */
export function buckets(all, now) {
  if (!all.length) return [];
  const first = all.reduce((least, one) => Math.min(least, one.at), now);
  const days = (now - first) / DAY;
  const unit = days < 31 ? 'day' : days < 210 ? 'week' : days < 1100 ? 'month' : 'year';
  const at = new Date(first * 1000);
  at.setHours(0, 0, 0, 0);
  if (unit === 'week') at.setDate(at.getDate() - ((at.getDay() + 6) % 7));
  if (unit === 'month') at.setDate(1);
  if (unit === 'year') at.setMonth(0, 1);
  const found = [];
  while (at / 1000 <= now) {
    const from = at / 1000;
    if (unit === 'month') at.setMonth(at.getMonth() + 1);
    else if (unit === 'year') at.setFullYear(at.getFullYear() + 1);
    else at.setDate(at.getDate() + (unit === 'week' ? 7 : 1));
    found.push({ from, to: at / 1000, unit, all: [] });
  }
  for (const one of all) found.findLast(({ from }) => from <= one.at)?.all.push(one);
  return found;
}

export const nameOf = ({ from, to, unit }) => (unit === 'day' ? dateOf(from) : unit === 'year' ? String(new Date(from * 1000).getFullYear()) : `${dateOf(from)} – ${dateOf(to - DAY / 2)}`);

const part = (most) => ([kind, n]) => n > 0 && el('i', { class: kind, look: { '--x': Math.min(1, n / most) } });
const chart = (id, name, kind, ...said) => el('div', { class: `chart ${kind}`, role: 'group', tabindex: 0, 'data-chart': id, 'aria-label': name }, said);

/** Bars that lie, one for each `{ name, note, mark, parts: [[colour, number]], said, tip }`, with its value beside it. `middle` is a line
 * across them. */
export function lying(id, name, rows, { most = Math.max(...rows.map((one) => sum(one.parts, ([, n]) => n))), middle } = {}) {
  const line = middle > 0 && { '--m': Math.min(1, middle / most) };
  return chart(id, name, 'lying', el('ol', rows.map((one, index) => el('li', { 'data-tip': one.tip || `${one.name}\n${one.said}`, 'data-at': index },
    el('span.name', one.mark && icon(...one.mark), el('span', one.name, one.note && el('small', one.note))),
    el('span', { class: line ? 'lane middle' : 'lane', look: line || {} }, one.parts.map(part(most || 1))), el('b', one.said)))));
}

/** Bars that stand, one for each `{ name, parts, tip }`, on an axis with its end and its half. */
export function standing(id, name, all) {
  const top = round(Math.max(1, ...all.map((one) => sum(one.parts, ([, n]) => n))));
  const long = all.some((one) => (one.label ?? '').length > 8); // with its year, a date takes twice the place
  const every = Math.ceil(all.length / (long ? LABELS / 2 : LABELS));
  return chart(id, name, 'standing', el('div.axis', { 'aria-hidden': 'true' }, [top, top > 1 && top / 2, 0].map((one) => one !== false && el('span', one.toLocaleString(document.documentElement.lang || 'en')))),
    el('ol', all.map((one, index) => el('li', { 'data-tip': one.tip, 'data-at': index }, el('span.stack', one.parts.map(part(top))),
      index % every === 0 && el('small', one.label ?? one.name)))));
}

/* The value of a bar */

const bar = () => held && document.querySelector(`[data-chart="${held.id}"] [data-at="${held.at}"]`);

function tell(node) {
  const tip = document.getElementById('tip');
  if (tip.of === node && !tip.hidden) return;
  tip.hidden = !node;
  tip.of = node;
  if (!node) return;
  const [name, ...said] = node.dataset.tip.split('\n');
  tip.replaceChildren(el('b', name), ...said.map((one) => el('span', one)));
  const [at, wide] = [(node.querySelector('.stack, .lane') || node).getBoundingClientRect(), tip.offsetWidth / 2 + 8];
  tip.style.setProperty('--x', `${Math.max(wide, Math.min(innerWidth - wide, at.left + at.width / 2))}px`);
  tip.style.setProperty('--y', `${at.top - tip.offsetHeight < 60 ? at.bottom + 8 : at.top - tip.offsetHeight - 8}px`);
}

/** After each drawing: the bar of the keyboard is still marked. */
export const again = () => bar()?.classList.add('held');

function hold(chart_, at) {
  bar()?.classList.remove('held');
  held = chart_ && { id: chart_.dataset.chart, at };
  bar()?.scrollIntoView({ block: 'nearest' });
  tell(bar());
  again();
}

export function values() {
  document.addEventListener('pointermove', (event) => tell(event.target.closest?.('[data-tip]')));
  document.addEventListener('scroll', () => held || tell(null), { passive: true });
  document.addEventListener('focusin', ({ target }) => hold(target.matches('[data-chart]:focus-visible') ? target : null, 0));
  document.addEventListener('focusout', () => hold(null));
  document.addEventListener('keydown', (event) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1, Home: -Infinity, End: Infinity }[event.key];
    if (event.key === 'Escape') tell(null);
    if (!step || !event.target.dataset?.chart || event.metaKey || event.ctrlKey || event.altKey) return;
    event.preventDefault();
    const last = event.target.querySelectorAll('[data-at]').length - 1;
    hold(event.target, Math.max(0, Math.min(last, (held?.at ?? 0) + step)));
  });
}
