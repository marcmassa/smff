// The tray: the reports of the agents and the texts of each feature. What was read and answered are marks of this browser.
import { others, way } from './act-known.js';
import { by, heading, long, p, pill, pre, typed, unseen } from './act-parts.js';
import { decide, sheet as asked } from './act.js';
import { closing, connect as decides, deciding, form, part as piece, settle, standing } from './decide.js';
import { adrift, byId, el, focus, icon, its, press, remark, seek, still } from './draw.js';
import { markdown, plain } from './markdown.js';
import { plugged } from './play.js';
import { momentOf, say, since } from './text.js';

const PARTS = ['requirements', 'design', 'tasks'];
const INDEX = 30; // headings in the index; with more, only the largest
const TAGS = { quote: 'blockquote', b: 'strong', i: 'em' }; // the others have the name of their element

let page = null; // { get, draw, last } of app.js
let on = false;
let shown = null; // { id } of a report, or { root, feature, part } of a spec
let said = null; // what the server gave of it and its `body`; {} without an answer
let drawn = 0;

const replies = new Map(); // report -> the answer that the person is writing
const marks = { read: new Set(), answered: new Set() };
const tray = () => byId('tray');
const wide = matchMedia('(min-width: 900px)');

/** Reads the marks that the browser keeps, and with `id` adds or takes out one. */
function mark(kind, id, yes) {
  try {
    marks[kind] = new Set(JSON.parse(localStorage.getItem(`smff-${kind}`)) || []);
  } catch { /* they last as long as the page */ }
  if (!id) return;
  marks[kind].delete(id);
  if (yes) marks[kind].add(id);
  try {
    localStorage.setItem(`smff-${kind}`, JSON.stringify([...marks[kind]].slice(-3000)));
  } catch { /* as above */ }
}

const waitsFor = (one) => Boolean(one.ask) && !one.answered && !marks.answered.has(one.id);
const reportsOf = (data) => data.projects.flatMap((project) => (project.reports || []).map((one) => ({ ...one, project })))
  .sort((one, other) => other.at - one.at);

/** What waits for a person in a project, with the questions of its reports. */
export const waits = (project) => [...(project.waiting || []).map((one) => (one.kind === 'ask' ? { ...one, kind: 'talk' } : one)),
  ...(project.reports || []).filter(waitsFor).map((one) => ({ kind: 'ask', id: one.id, title: one.title, since: one.at }))];

/** A name that opens a report or the texts of a feature; alone when there are none. */
export const opens = (project, { id, feature, kind, branch }, name) => (kind === 'talk' ? press('talk-open', { 'data-root': project.root, 'data-id': branch }, name) : id ? press('read', { 'data-id': id }, name)
  : (project.features || []).some((one) => one.key === feature && one.spec) ? press('spec', its(project.root, feature), name) : name);

/** `edges`, for a text that has to be read whole, gets a mark where the last column of each table ends. */
function paint(piece, places, edges) {
  if (typeof piece === 'string') return piece;
  const { t, c = [] } = piece;
  if (t === 'img') return el('em', say('read.image', { text: plain(c) || '—' }));
  const inner = c.map((one) => paint(one, places, edges));
  if (t === 'h') return el(`h${piece.n}`, { id: piece.id, tabindex: -1 }, inner);
  if (t === 'a') return el('a', { href: piece.href, target: '_blank', rel: 'noreferrer', title: piece.href }, inner);
  if (t === 'go') return places.has(piece.to) ? press('go', { class: 'link', 'data-to': places.get(piece.to) }, inner) : inner;
  if (t === 'pre') return [piece.lang && el('p.lang', piece.lang), el(t, { tabindex: 0 }, el('code', inner))];
  if (t === 'table') {
    const [head, ...rows] = piece.rows.map((row, index) => el('tr', row.map((cell) =>
      el(index ? 'td' : 'th', null, cell.map((one) => paint(one, places, edges))))));
    const edge = edges && el('i');
    edges?.push(edge);
    return el('div.wide', { tabindex: 0 }, el('table', el('thead', head), el('tbody', rows)), edge);
  }
  return piece.done === undefined ? el(TAGS[t] || t, { start: piece.start, value: piece.value }, inner) : el('li.task', el('span.box', { role: 'img', 'aria-label': say(piece.done ? 'read.done' : 'read.open') },
    piece.done && icon('check', 'good')), el('div', inner));
}

export function drawing(text, title, part) {
  const { blocks, heads, places, left } = markdown(text);
  const entire = part && deciding(); // what is approved is seen whole
  if (!entire && blocks[0]?.n === 1 && (!title || plain(blocks[0].c) === title)) blocks.shift();
  const all = heads.filter(({ n }) => n === 2 || n === 3);
  const index = (all.length > INDEX ? all.filter((one) => one.n === 2) : all).slice(0, 200);
  const huge = text.split(/\s/).some((one) => one.length > 2000); // kerning a word takes quadratic time
  const edges = entire ? [] : null;
  const pieces = blocks.map((one) => paint(one, places, edges));
  return el('div', { class: huge ? 'body huge' : 'body', 'data-key': `body-${drawn++}` },
    index.length > 2 && el('details.index', { open: wide.matches }, el('summary', icon('open'), say('read.index')),
      index.map((one) => press('go', { class: one.n === 3 ? 'low' : null, 'data-to': one.id }, one.name))),
    el('div', { class: entire ? 'md whole-text' : 'md' }, part && !text.trim() ? by('read.empty') : pieces, part && closing(part, left, edges)));
}

/** A text of `drawing`: once it is on the page, what `renew` leaves as it is. */
export const kept = (body) => (body?.isConnected ? el('div', { 'data-key': body.dataset.key, 'data-kept': 'yes' }) : body);

function featureOf(data, { root, feature }) {
  const project = data.projects.find((one) => one.root === root) || { root, name: root };
  return { project, item: (project.features || []).find((one) => one.key === feature) || { key: feature } };
}

const inside = (what) => tray().querySelector(what);
const upwards = () => { inside('.sheet').scrollTop = 0; };
const there = (part) => typeof said?.texts?.[part] === 'string';

function dress() {
  const { texts, text, title } = said;
  if (texts && !there(shown.part)) shown.part = PARTS.find(there);
  settle(texts && shown, said.decision, texts);
  said.body = texts ? drawing(texts[shown.part] || '', null, shown.part) : drawing(text, title);
}

/** What had the focus may be gone once it is drawn: then the text that is shown has it. */
function held() {
  if (on && adrift()) focus(inside('.parts [aria-pressed=true]'));
}

async function ask() {
  const mine = shown;
  const found = await page.get(mine.id ? `/report?id=${encodeURIComponent(mine.id)}`
    : way('/spec', mine.root, { feature: mine.feature }));
  if (mine !== shown) return;
  const [was, same] = [said, (one) => JSON.stringify([one.texts, one.decision?.digest])];
  if (was?.body && (!found || same(found) === same(was))) { // it was asked again: where the person is in the text stays
    said = { ...was, ...found, decision: found?.decision };
    settle(shown, said.decision, said.texts);
  } else {
    said = found || {};
    if (found) dress();
    if (was?.decision && was.decision.digest !== found?.decision?.digest) upwards(); // where it says that it changed
  }
  if (found && mine.id) mark('read', mine.id, true);
  page.draw();
  if (was) held();
}

/** The answer of an order was read in its own page. */
export function noticed(order) {
  const one = page?.last() && reportsOf(page.last()).find((each) => each.order === order && each.own);
  if (one && !marks.read.has(one.id)) mark('read', one.id, true);
}

/** A text that waits for an approval is read again while it is open: it may change. */
export const again = () => on && deciding() && !asked().open && ask();

function show(what) {
  const began = !on;
  [shown, said, on] = [what, null, true];
  settle(null);
  page.draw();
  if (began) tray().showModal();
  upwards();
  if (began || !wide.matches) inside(what ? '.title' : 'h2').focus();
  if (what) ask();
}

const answer = (one) => {
  const [picture, key] = waitsFor(one) ? ['ask', 'read.asks'] : ['check', 'read.answered'];
  return el('span.line', icon(picture), say(key));
};

function list(data, now) {
  const reports = reportsOf(data).map((one) => {
    const fresh = !marks.read.has(one.id);
    return el('li', { 'data-key': one.id }, press('read', { 'data-id': one.id, class: fresh && 'fresh', 'aria-current': shown?.id === one.id || null },
      icon(fresh ? 'mail' : 'doc'), el('span', el('b', one.title), el('small', null,
        fresh && [el('b', say('read.fresh')), ' · '], one.project.name, ' · ', since(one.at, now), one.ask && answer(one)))));
  });
  return el('nav.papers', { 'aria-label': say('tray') }, reports.length ? el('ul', reports) : el('p', say('read.none')));
}

/** An agent that worked by an order reads an answer only when that order goes on. */
const resumed = ({ project, order }) => (plugged.orders ? [p('reply.order'), pill('orders-see', { class: 'pill main', 'data-root': project.root, 'data-id': order }, say('reply.go'))]
  : [p('reply.order'), typed(`./.agents/bootstrap.sh order --resume=${order}`)]);

function question(one) {
  const open = waitsFor(one);
  const text = replies.get(one.id) || '';
  const lacks = !text.trim() || long(text);
  if (one.answered) return el('section.asked.answered', { 'data-key': 'question' }, el('h2', answer(one)), el('p', one.ask), one.answer && [p('reply.yours'), pre(one.answer, 'said')], one.order && resumed(one));
  return el('section', { class: `form ${open ? 'asked' : 'asked answered'}`, 'data-key': 'question' }, el('h2', answer(one)), el('p', one.ask),
    one.order && plugged.orders ? resumed(one) : [el('label', { for: 'reply' }, say(one.waits ? 'reply.waits' : 'decide.answer')),
      el('textarea', { id: 'reply', 'data-reply': one.id, 'data-key': one.id, rows: 3 }, text), by('reply.only'), el('p.by', { role: 'status' }, long(text) && say('reply.long')),
      one.order && resumed(one), pill('reply', { class: 'pill main', 'aria-disabled': lacks || null }, say('act.name.answer'), '…')],
    press('answer', { class: 'pill', 'data-id': one.id }, say(open ? 'read.answer' : 'read.unanswer')));
}

function sheet(data) {
  if (!shown) return el('article.sheet');
  const report = shown.id && { ...said, ...reportsOf(data).find((one) => one.id === shown.id) }; // it can leave the list while it is read
  const { project, item } = featureOf(data, report ? { root: report.project?.root, feature: report.feature } : shown);
  const { problems = [], body } = said || {};
  return el('article', { class: 'sheet' },
    press('back', { class: 'back' }, icon('back'), say('read.back')),
    el('h1.title', { tabindex: -1 }, report ? report.title : item.title || item.key),
    el('p.by', project.name, item.key && [' · ', report ? opens(project, { feature: item.key }, item.key) : item.key],
      report?.by && [' · ', report.by === 'unknown' ? say('read.terminal') : report.by], report?.at && [' · ', momentOf(report.at)]),
    !report && standing(),
    el('div.parts', PARTS.filter(there).map((one) => piece(one, shown.part))),
    problems.map((one) => remark('warn', say('problem.spec'), ': ', one.why)),
    kept(body) || by(said ? 'read.failed' : 'live.reading'),
    !report && form(shown.part), report?.ask && question(report));
}

/** What the tray holds, from the answer of `/data`; nothing while it is closed. */
export function reading(data, now) {
  if (!on || !data) return [];
  return [heading('tray', 'close', say('tray.title')),
  el('div', { class: shown ? 'desk reading' : 'desk' }, list(data, now), sheet(data))];
}

export function button(data) {
  const fresh = reportsOf(data).filter((one) => !marks.read.has(one.id)).length;
  return press('tray', { class: 'tray', 'aria-label': fresh ? say('tray.unread', { n: fresh }) : say('tray') },
    icon(fresh ? 'mail' : 'tray'), el('span', say('tray')), fresh > 0 && el('b', fresh));
}

export const acts = {
  tray() {
    const all = reportsOf(page.last());
    const first = wide.matches && (all.find((one) => !marks.read.has(one.id)) || all[0]);
    show(first ? { id: first.id } : null);
  },
  read: ({ id }) => show({ id }),
  spec: ({ root, feature }) => show({ root, feature, part: PARTS[0] }),
  part({ part }) {
    shown.part = part;
    dress();
    upwards();
    requestAnimationFrame(held);
  },
  go({ to }) {
    const place = (on ? tray() : document).querySelector(`#${CSS.escape(to)}`);
    place.scrollIntoView({ behavior: still() ? 'auto' : 'smooth' });
    focus(place);
  },
  'spec-see'({ root, feature, part }) {
    asked().close();
    if (part || shown?.root !== root || shown.feature !== feature) show({ root, feature, part: part || PARTS[0] });
    upwards(); // where it says how the spec is now
    focus(inside('.title'));
  },
  answer: ({ id }) => mark('answered', id, !marks.answered.has(id)),
  reply() {
    const one = page?.last() && reportsOf(page.last()).find(({ id }) => id === shown.id);
    const text = replies.get(one.id)?.trim();
    if (text && !long(text)) decide('answer', [{ root: one.project.root, seen: { ask: one.ask }, given: { report: one.id, text } }]);
  },
  back() {
    const from = shown.id;
    show(null);
    if (from) inside(`[data-id="${from}"]`)?.focus();
  },
  close: () => tray().close(),
};

others.answer = { sure: () => p('act.sure.answer'), how: () => say('act.how.answer'), settled: ({ state }) => state === 'pass' && p('act.did.answer'), next: () => null,
  confirming: ({ seen, text, hidden }) => [el('p.strong', el('span', seen.ask)), pre(text), unseen(hidden)], then() {
    asked().close();
    focus(inside('.title')); // the button is gone
  } };

/** Joins the tray to the page: `get` asks the server, `draw` draws it all again, `last` gives the last answer. */
export function connect(given) {
  page = given;
  Object.keys(marks).forEach((kind) => mark(kind));
  tray().addEventListener('click', ({ target }) => target === tray() && tray().close());
  tray().addEventListener('close', () => { // with Escape too
    [on, shown, said] = [false, null, null];
    settle(null);
    page.draw();
    if (adrift()) seek('[data-do=tray]').focus();
  });
  tray().addEventListener('input', ({ target }) => {
    if (target.dataset.reply === undefined) return;
    replies.set(target.dataset.reply, target.value);
    page.draw();
  });
  decides(given, tray());
  asked().addEventListener('close', () => on && shown && ask()); // it may be approved, or be another text
}
