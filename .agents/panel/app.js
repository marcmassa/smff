// The page: its bar, the secret of its address, the data every few seconds, and the view that is shown.
import * as change from './act.js';
import * as add from './add.js';
import * as team from './agents.js';
import { again as marked, values } from './chart.js';
import { acts as decisions } from './decide.js';
import { adrift, byId, el, flying, focus, heed, icon, press, renew, seek, sum } from './draw.js';
import * as line from './line.js';
import { asks } from './map.js';
import * as parts from './modules.js';
import { listen as presses, mark as here, move, waits as moving } from './move.js';
import { page, plugged, slides } from './play.js';
import { acts as rows, lagging, projects } from './projects.js';
import { acts as documents, again as reread, button, connect, reading, waits } from './read.js';
import { clock, LANGUAGE, say, timeOf } from './text.js';

const html = document.documentElement;
// Each view: `draw` gives its elements from the answer of `/data`; `ask`, what else it needs; `stop`, when the person leaves it. The bar has a
// link for each when there are several, but for one that is `of` another.
const VIEWS = { projects: { draw: projects, ask: (said, now) => { asks(said, now); } }, line: { draw: line.line, ask: line.history, stop: line.stop },
  agents: { draw: team.agents, ask: team.swarm, stop: team.stop },
  ...plugged, modules: { draw: parts.modules, ask: parts.catalogue, stop: parts.stop } };
const acts = { ...rows, ...documents, ...decisions, ...change.acts, ...add.acts, ...line.acts, ...team.acts, ...parts.acts, ...Object.assign({}, ...Object.values(plugged).map((one) => one.acts)) };
const EVERY = 4600; // from the start of a question to the end of the next: a change has to be seen within 5 seconds
const REST = 1000; // at least, between an answer and the next question
const LONGEST = 30000; // for an answer
const THEME = 'smff-theme';

const seconds = () => Date.now() / 1000;

let data = null; // the last answer
let answered = null; // when it came
let trouble = null; // null, `address` (it has no secret), `refused` or `stopped`
let asking = false;
let timer = null;
let again = false; // a view wants something else, and a question was on its way
const neared = new Set(); // views whose data was asked for before they were seen
let seen = null; // the view that is shown

let key = history.state?.key;
/** The secret of `#secret/view` leaves the address once read: only this tab keeps it. */
function address() {
  const [given, view] = location.hash.slice(1).split('/');
  const secret = key = given || key;
  if (given || key !== history.state?.key) history.replaceState({ key }, '', `#/${view || ''}`);
  return { secret, view: Object.hasOwn(VIEWS, view || '') ? view : Object.keys(VIEWS)[0] };
}

/* The bar */

const isDark = () => (html.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')) === 'dark';

/** What the person chose, or null for what the system says. A browser may keep nothing. */
function theme(chosen) {
  try {
    if (chosen === undefined) return localStorage.getItem(THEME);
    if (chosen) localStorage.setItem(THEME, chosen);
    else localStorage.removeItem(THEME);
  } catch { /* it lasts as long as the page */ }
  return chosen;
}

function dress(chosen) {
  if (chosen === 'dark' || chosen === 'light') html.dataset.theme = chosen;
  else delete html.dataset.theme;
}

function bar(view) {
  const [word, mark, kind] = trouble === 'stopped' ? ['live.stopped', 'cross', 'bad'] : trouble ? ['live.refused', 'cross', 'bad']
    : data ? ['live.on', 'dot', 'good'] : ['live.reading', 'work', 'turning'];
  const names = Object.keys(VIEWS).filter((name) => !VIEWS[name].of);
  const other = say(isDark() ? 'theme.light' : 'theme.dark');
  return [el('span.brand', 'SMFF'),
    names.length > 1 && el('nav', { 'aria-label': say('views') }, names.map((name) =>
      el('a', { href: `#/${name}`, 'aria-current': name === view ? 'page' : name === VIEWS[view].of ? 'true' : null }, say(`view.${name}`))), el('i.here', { 'data-kept': 'yes' })),
    el('span.live', { role: 'status' }, mark === 'dot' ? el('i.dot') : icon(mark, kind), el('span', say(word))),
    data && change.button(),
    data && button(data),
    press('theme', { class: 'round', 'aria-label': other, title: other }, icon(isDark() ? 'sun' : 'moon'))];
}

/* What is shown */

const command = () => el('code', './.agents/bootstrap.sh panel');

function whole() {
  const what = trouble || 'reading';
  return [el('div.whole', icon({ reading: 'work', stopped: 'cross' }[what] || 'warn', trouble ? null : 'turning'), el('h1', say(`${what}.title`)), el('p', say(`${what}.why`)),
    trouble === 'stopped' && el('p', command()))];
}

/** Trouble with data on the page: it stays, with a notice of how old it is. The projects that are slow, where no row says it. */
function notice(view) {
  const late = trouble || !data || view === 'projects' ? [] : data.projects.filter(lagging);
  if (late.length) return [el('div.notice', icon('work'), el('div', late.map((one) => el('p', el('b', one.name), '. ', lagging(one)))))];
  if (!trouble || !data) return [];
  return [el('div.notice', icon('warn'), el('p', el('b', say(`${trouble}.title`), '.'), ' ',
    say(`${trouble}.why`), trouble === 'stopped' && [' ', command(), '.'], ' ', say('stopped.old', { time: timeOf(answered) })))];
}

function draw() {
  const { view } = address();
  if (moving(view, draw)) return;
  const all = Object.keys(VIEWS);
  if (data && seen && seen !== view) move(seen, view, Math.sign(all.indexOf(view) - all.indexOf(seen)), paint);
  else paint();
}

function paint() {
  let moved = null; // the view that the person leaves
  const held = document.activeElement;
  const { view } = address();
  const pending = data ? sum(data.projects, (one) => waits(one).length) : 0;
  document.title = pending ? `(${pending}) SMFF` : 'SMFF';
  renew(byId('bar'), bar(view));
  here(seek('#bar nav'));
  const notices = notice(view);
  if (data?.actions_why) {
    const message = LANGUAGE === 'es' ? 'Podrían faltar acciones en curso.' : 'Some running actions may be missing.';
    notices.push(el('div.notice', { role: 'status' }, icon('warn'), el('p', message, ' (', data.actions_why, ')')));
  }
  renew(byId('notice'), notices);
  if (seen !== view) {
    VIEWS[seen]?.stop?.();
    if (seen) scrollTo(0, 0);
    moved = seen;
    seen = view;
  }
  const show = () => renew(byId('view'), data ? VIEWS[view].draw(data, seconds()) : whole());
  if (moved) show();
  else flying(show);
  renew(byId('tray'), reading(data, seconds()));
  renew(byId('act'), change.acting(seconds()));
  marked();
  const inner = moved && VIEWS[view].of && seek('#view .title'); // no link of the bar goes there
  if (inner) focus(inner);
  else if (moved && adrift()) seek('#bar [aria-current]')?.focus(); // what had it is gone
  else if (held && held !== document.body) queueMicrotask(() => { // unless the view gives it to another
    if (adrift()) focus(seek('#view .title') || seek('#bar [aria-current]'));
  });
}

/* The data */

/** Asks the server at an address: with a `body`, for something to be done. */
const reach = (address, secret, body) => fetch(address, { method: body ? 'POST' : 'GET', body: body && JSON.stringify(body),
  headers: { 'X-Panel-Secret': secret, 'Content-Type': 'application/json' }, signal: AbortSignal.timeout(LONGEST) });

/** What it gives; null when it does not give it. */
async function get(address, secret) {
  const said = await reach(address, secret);
  if ([403, 404].includes(said.status)) return null;
  if (!said.ok) throw new Error(String(said.status));
  return said.json();
}

/** For what the person asks for: `said`, or `why` there is no answer. */
async function tell(path, body) {
  try {
    const answer = await reach(path, address().secret, body);
    const said = await answer.json().catch(() => null);
    if (!answer.ok && said?.why === 'cli' && said.excluded) {
      return { why: say('act.why.excluded', { folder: said.excluded }) };
    }
    return answer.ok ? { said } : { why: said?.why || { 403: 'refused', 404: 'gone' }[answer.status] || 'request' };
  } catch {
    return { why: 'silent' };
  }
}

/** Asks, one question at a time, and not while the page is hidden. */
async function ask() {
  clearTimeout(timer);
  again = asking;
  if (asking || document.hidden) return;
  const { secret, view } = address();
  if (!secret) {
    trouble = 'address';
    draw();
    return;
  }
  asking = true;
  const began = Date.now();
  try {
    const said = await get('/data', secret);
    trouble = said ? null : 'refused';
    if (said) {
      [data, answered] = [said, seconds()];
      reread();
      page.heard?.(data);
      await VIEWS[view].ask?.(data, answered);
    }
  } catch {
    trouble = 'stopped';
  } finally {
    asking = false;
  }
  if (secret !== address().secret || again) ask(); // the address changed while it was asked
  else if (trouble !== 'refused') timer = setTimeout(ask, Math.max(REST, EVERY - 2 * (Date.now() - began)));
  draw();
}

const nearing = ({ target }) => {
  const view = target.closest?.('#bar nav a')?.hash.split('/')[1];
  if (!data || !view || view === address().view || neared.has(view)) return;
  neared.add(view);
  Promise.resolve(VIEWS[view].ask?.(data, seconds())).catch(() => {});
};
heed('pointerover', nearing);
heed('focusin', nearing);
heed('visibilitychange', () => ask());
addEventListener('hashchange', () => {
  draw();
  ask();
});
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', draw);
presses(); // before any other: a press ends a movement
heed('click', (event) => {
  const asked = event.target.closest('[data-do]');
  if (!asked) return;
  if (asked.dataset.do === 'theme') {
    const chosen = isDark() ? 'light' : 'dark';
    dress(null);
    dress(theme((chosen === 'dark') === isDark() ? null : chosen));
  } else {
    acts[asked.dataset.do](asked.dataset);
  }
  draw();
});
// Escape closes the row where the focus is, or what is picked; a sheet closes by itself.
heed('keydown', ({ key, target }) => {
  if (key !== 'Escape' || byId('tray').open || byId('act').open) return;
  const row = target.closest('.project')?.querySelector('[aria-expanded=true]');
  row?.focus();
  (row || seek('.aside .back') || seek(':is(.opened, .only) .back'))?.click();
});
setInterval(() => {
  for (const running of document.querySelectorAll('[data-since]')) running.textContent = clock(seconds() - running.dataset.since);
}, 1000);

html.lang = LANGUAGE;
dress(theme());
connect(Object.assign(page, { get: (path) => get(path, address().secret).catch(() => null), tell, draw, ask, last: () => data, stopped: () => trouble }));
change.connect(page);
add.listen();
parts.listen();
slides(acts);
values();
draw();
ask();
