// The live talks: the list of them, the one that is open, which is followed while it is seen, and those that wait for the person.
import { nameOf, way } from '../act-known.js';
import { because, chips, long, p, pill } from '../act-parts.js';
import { next } from '../chain.js';
import { cliOf } from '../day.js';
import { adrift, dotted, el, enter, focus, icon, press, remark, seek, still, sum, ticking } from '../draw.js';
import { page, plug, waiting } from '../play.js';
import { waits } from '../read.js';
import { say, since } from '../text.js';
import * as ask from './talk-ask.js';
import * as start from './talk-begin.js';
import { join, story, told as drawn } from './talk-lines.js';
import { TEXT } from './text-talk.js';

const [PAUSE, FAILED, HIDDEN] = [250, 2000, 5000];
const MARKS = { works: ['work', 'turning'], asks: ['ask', 'amendment'], ended: ['person', 'feature'], rests: ['moon', null] };

let told = null;
let shown = null; // the open one: { root, id, it (its story), said (the last answer), mark, gone, may, first, why, chain }
let fresh = false; // the form was asked for: where there is no room for both, it is there and not the list
let loop = null;
let turn = 0; // another when what was written was sent: so its text begins empty
let arrived = false; // it was opened, and its end is not in sight yet
let deleting = false;
let watch;
let noticed;
const drafts = new Map();

const talks = () => told?.talks || [];
const sleep = (time) => new Promise((done) => { setTimeout(done, time); });
const act = (action, more, { root, id } = shown) => page.tell('/act', { action: `talk-${action}`, project: root, id, ...more });

async function refresh() {
  const said = await page.get('/talks');
  if (said) told = said;
  return said;
}

/** Follows the open one: each answer waits in the server for something new. Another `loop` ends it. */
async function follow() {
  const [mine, own] = [shown, loop = {}];
  while (loop === own) {
    const said = await page.get(way('/talk', mine.root, { id: mine.id, after: mine.it.last, mark: mine.mark }));
    if (loop !== own) return;
    const news = !said !== mine.gone || (said && (said.mark !== mine.mark || said.lines.length > 0));
    mine.gone = !said;
    if (said) {
      const before = mine.said?.state;
      said.lines.forEach((line) => join(mine.it, line));
      [mine.said, mine.mark] = [said, said.mark];
      if (before && before !== said.state) page.ask(); // what waits is another, in every view
      if (said.state === 'ended' && before !== 'ended' && said.feature) page.get(way('/chain', mine.root, { feature: said.feature })).then((one) => { mine.chain = one; page.draw(); });
    }
    if (news && !said?.more) page.draw();
    if (!said?.more) await sleep(said ? (news ? 40 : PAUSE) : FAILED);
  }
}

function open(root, id) {
  if (shown?.id !== id) {
    shown = { root, id, it: story(), mark: '', gone: false };
    [loop, deleting, bottom] = [null, false, true];
    ask.over();
  }
  [arrived, fresh] = [true, false];
  enter('talk');
}

/** Sends what is written. More permission than it had is seen first, as when one begins. */
async function speak() {
  const [mine, text] = [shown, (drafts.get(shown.id) || '').trim()];
  const area = document.getElementById('talk-say');
  if (!text || long(text) || mine.sending) return focus(area);
  mine.sending = true;
  mine.why = null;
  page.draw();
  const { said, why } = await act('say', { text, ...(mine.may && { may: mine.may }), ...(mine.first && { shown: mine.first.shown }) });
  mine.sending = false;
  if (said?.id) {
    drafts.delete(mine.id);
    [mine.first, mine.may, mine.chain] = [null, null, null];
    turn += 1;
    arrived = true;
    if (mine === shown && !loop) follow();
    queueMicrotask(() => focus(document.getElementById('talk-say')));
  } else if (said) mine.first = { ...said, again: Boolean(mine.first) };
  else mine.why = why;
  return page.draw();
}

async function tell(action, more, mine = shown) {
  const { why } = await act(action, more, mine);
  mine.why = why;
  await refresh();
  page.draw();
  return !why;
}

function used({ used: all }) {
  if (!all) return null;
  const part = all.window > 0 && all.context > 0 ? Math.min(1, all.context / all.window) : null;
  const words = dotted(part !== null && say('talk.context', { n: Math.round(part * 100) }), say('talk.tokens', { n: Math.round((all.input + all.output) / 1000) }), all.cost > 0 && say('talk.cost', { n: Math.round(all.cost * 100) / 100 }), say('talk.quota'));
  return el('div.used', part !== null && el('i.progress', { look: { '--x': part } }), el('p.by', words));
}

function head(one) {
  const { state, may } = one;
  return el('header.head-of', { 'data-key': 'head' }, start.back(), el('h1.title', { tabindex: -1 }, one.title || say('view.talk')),
    el('p.by', dotted(nameOf(shown.root), one.feature, cliOf(one.cli), say(`talk.may.${may}`), one.folder !== shown.root && one.folder)),
    used(one), chips(state === 'rests' ? pill('talk-delete', {}, say('talk.delete'), '…') : pill('talk-close', {}, icon('cross'), say('read.close'))),
    deleting && el('div.asked', p('talk.delete.why'), pill('talk-delete-yes', {}, say('talk.delete')), pill('talk-delete', {}, say('talk.keep'))));
}

function pulse({ state, since: from, waits: list = [] }, now) {
  return [state !== 'asks' && el('p', { class: `pulse ${state}`, 'data-key': 'pulse', role: 'status' }, icon(...MARKS[state]), el('span', say(`talk.is.${state}`)), state === 'works' && from && [' ', ticking(from, now)]),
    list.length > 0 && el('ul.queue', { 'data-key': 'queue' }, list.map(({ number, text }) => el('li', { 'data-key': number }, el('span.what', el('small', say('talk.queued')), el('span', text)),
      pill('talk-now', { 'data-number': number }, say(state === 'works' || state === 'asks' ? 'talk.now' : 'talk.send')), pill('talk-take', { 'data-number': number }, say('talk.take')))))];
}

function dock(one, now) {
  const { state } = one;
  const text = drafts.get(shown.id) || '';
  const busy = ['works', 'asks'].includes(state);
  const rests = state === 'rests';
  return el('div.dock', { 'data-key': 'dock' }, pulse(one, now), rests && start.permissions('talk-may-more', shown.may || one.may), shown.first && start.seen(shown.first, shown.first.again),
    shown.why && el('p.remark', { role: 'alert' }, icon('warn'), el('span', start.sentence(because(shown.why)))), long(text) && p('talk.big'),
    el('div.box-in', el('textarea', { id: 'talk-say', 'data-key': `say-${shown.id}-${turn}`, 'data-talk': 'say', rows: 1, 'aria-label': say('talk.write'), placeholder: say(busy ? 'talk.write.wait' : rests ? 'talk.write.rests' : 'talk.write') }, text),
      busy && press('talk-stop', { class: 'send halt', 'aria-label': say('talk.stop'), title: say('talk.stop') }, el('i')),
      press('talk-say', { class: 'send', 'aria-label': say('talk.send'), title: say('talk.send'), 'aria-disabled': !text.trim() || shown.sending || null }, icon('down'))));
}

function onward(one) {
  const project = page.last().projects.find(({ root }) => root === shown.root);
  const item = project?.features?.find(({ key }) => key === one.feature);
  return one.state === 'ended' && item && shown.chain?.next && next(shown.chain, project, item);
}

function room(now) {
  const one = shown.said;
  if (!one) return el('article.room-of', { 'data-key': shown.id }, start.back(), el('h1.title', { tabindex: -1 }, shown.gone ? say('talk.gone') : waiting()));
  if (one.state !== 'asks') ask.over();
  if (!loop && !document.hidden) follow();
  const asks = one.state === 'asks' && one.question;
  return el('article', { class: `room-of is-${one.state}${asks ? ' stops' : ''}`, 'data-key': shown.id }, head(one), drawn(shown.it, one.folder), asks && ask.question(one.question, one.folder), onward(one), one.state === 'rests' && start.terminal(one), dock(one, now));
}

function list(now) {
  const all = talks();
  return el('nav.talks-list', { 'aria-label': say('view.talk') }, pill('talk-new', { class: 'pill main', 'aria-current': !shown || null }, icon('plus'), say('talk.new')),
    window.Notification?.permission === 'default' && all.length > 0 && pill('talk-notify', {}, icon('mail'), say('talk.notify')),
    el('ul', all.map((one) => el('li', { 'data-key': one.id }, press('talk-open', { 'data-root': one.project, 'data-id': one.id, class: one.person && 'person', 'aria-current': shown?.id === one.id || null },
      icon(...MARKS[one.state]), el('span', el('b', one.title), el('small', dotted(nameOf(one.project), one.person ? say(`talk.is.${one.state}`) : since(one.since, now)))))))));
}

const low = () => innerHeight + scrollY >= document.documentElement.scrollHeight - 90;
let bottom = true;
let asked = null;

/** Once it is drawn: the end stays in sight, and a new question gets the focus unless the person writes. */
function settle() {
  const [question, digest] = [seek('.question'), shown?.said?.question?.digest];
  if (shown?.said && (arrived || bottom)) {
    const tall = question && question.offsetHeight > innerHeight - 120;
    const top = tall ? question.getBoundingClientRect().top + scrollY - 76 : document.documentElement.scrollHeight;
    if (!question || digest !== asked || arrived) scrollTo({ top, behavior: still() || arrived ? 'instant' : 'smooth' });
    bottom = true;
  }
  if (digest && digest !== asked) {
    const held = document.activeElement;
    if (adrift() || held.matches('.question *, .title') || (held.id === 'talk-say' && !held.value)) focus(seek('.question .asks'));
  } else if ((arrived || asked) && shown?.said && adrift()) focus(document.getElementById('talk-say'));
  if (shown?.said) arrived = false;
  asked = digest;
}

function draw(data, now) {
  if (!told) {
    refresh().then((said) => said && page.draw());
    return [el('h1.say.title', waiting())];
  }
  if (shown && !shown.said && !loop && !document.hidden) follow();
  queueMicrotask(settle);
  return [el('div', { class: `talks${shown || fresh || !talks().length ? ' reading' : ''}` }, list(now), shown ? room(now) : start.beginning(told))];
}

/** What waits now: the mark of the bar, the notice of what is new and, while nothing draws the page, its title. */
function tells(ids) {
  const fresh = noticed && ids.filter((id) => !noticed.includes(id) && (document.hidden || shown?.id !== id));
  noticed = ids;
  document.documentElement.toggleAttribute('data-talk-waits', ids.length > 0);
  if (document.hidden) {
    const n = ids.length + sum(page.last().projects, (one) => waits(one).filter(({ kind }) => kind !== 'talk').length);
    document.title = n ? `(${n}) SMFF` : 'SMFF';
  }
  if (!fresh?.length || !window.Notification || Notification.permission !== 'granted') return;
  new Notification(say('talk.notice'), { tag: 'smff' }).onclick = () => { // without any text of the talk
    window.focus();
    const one = talks().find(({ id }) => id === fresh[0]);
    if (one) open(one.project, one.id);
    page.draw();
  };
}
page.heard = ({ projects }) => {
  const [had, ids] = [`${noticed}`, projects.flatMap(waits).filter(({ kind }) => kind === 'talk').map(({ branch }) => branch)];
  tells(ids);
  if (had !== `${ids}`) refresh().then(page.draw);
};
document.addEventListener('visibilitychange', async () => {
  loop = null;
  if (!document.hidden) page.draw();
  const own = watch = {};
  while (watch === own && document.hidden && page.last()) {
    await refresh(); // one that went on can be at rest in what was known
    if (talks().every(({ state }) => state === 'rests')) break;
    tells(talks().filter(({ person }) => person).map(({ id }) => id));
    await sleep(HIDDEN);
  }
});

page.talk = (given, more) => el('p', pill('talk-new', { ...given, ...more }, icon('ask'), say('talk.here')));
page.talks = (chosen, now) => {
  const all = talks().filter((one) => one.person && chosen({ root: one.project }));
  return all.length > 0 && el('section.waiting', { 'data-key': 'talks', 'aria-labelledby': 'waiting' }, el('h2', { id: 'waiting' }, say('waiting.title')),
    el('ol', all.map((one) => { const its = { 'data-root': one.project, 'data-id': one.id }; return el('li', { 'data-key': one.id }, icon(...MARKS[one.state]), el('div', el('b', press('talk-open', its, one.title)), el('span', dotted(nameOf(one.project), say(`talk.is.${one.state}`)), ' · ', ticking(one.since, now)),
      chips(pill('talk-open', { ...its, class: 'pill main' }, say('talk.reply')), pill('talk-close', its, say('read.close'))))); })));
};

const acts = { ...start.acts, ...ask.acts,
  'talk-open': ({ root, id }) => open(root, id),
  'talk-new'(given) {
    [shown, loop, fresh] = [null, null, true];
    start.from(given);
    enter('talk');
    scrollTo(0, 0);
    setTimeout(() => focus(document.getElementById('talk-first')), 60);
  },
  'talk-back': () => { [shown, loop, fresh] = [null, null, false]; },
  async 'talk-begin'() {
    const one = await start.begin();
    if (!one) return;
    await refresh();
    open(one.root, one.id);
    page.draw();
  },
  'talk-order': () => enter('orders'),
  'talk-say': speak,
  'talk-close': ({ root, id }) => tell('stop', { close: true }, id ? { root, id } : shown).then(page.ask),
  'talk-now': ({ number }) => tell('say', { number: Number(number) }),
  async 'talk-take'({ number }) {
    const one = shown.said.waits.find((each) => each.number === Number(number));
    if (!await tell('take-back', { number: Number(number) }) || !one) return;
    drafts.set(shown.id, [one.text, drafts.get(shown.id)].filter(Boolean).join('\n')); // to correct it
    turn += 1;
    page.draw();
    focus(document.getElementById('talk-say'));
  },
  'talk-stop': () => tell('stop'),
  'talk-delete': () => { deleting = !deleting; },
  async 'talk-delete-yes'() {
    if (!await tell('delete')) return;
    [shown, loop, deleting, fresh] = [null, null, false, false];
    page.draw();
  },
  'talk-may-more': ({ may }) => { shown.may = may; shown.first = null; },
  'talk-more': () => { shown.it.most += 300; },
  'talk-notify': () => Notification.requestPermission().then(() => page.draw()),
};

ask.connect({ answer: async (said) => (await act('answer', said)).why, raw: ({ id }) => shown?.it.asked.get(id)?.input?.questions });

let height = 0;
addEventListener('scroll', () => { // the way down is of the page too, and only the person goes up
  if (low()) bottom = true;
  else if (scrollY < height - 2) bottom = false;
  height = scrollY;
}, { passive: true });
document.addEventListener('input', ({ target }) => {
  const { talk } = target.dataset;
  if (!talk) return;
  if (talk === 'first') start.write(target.value);
  else drafts.set(shown.id, target.value);
  page.draw();
});
document.addEventListener('keydown', (event) => {
  const { target, key, shiftKey, isComposing } = event;
  if (target.dataset?.talk && key === 'Enter' && !shiftKey && !isComposing && matchMedia('(hover: hover)').matches) {
    event.preventDefault();
    acts[target.dataset.talk === 'first' ? 'talk-begin' : 'talk-say']();
  } else if (target.id === 'talk-say' && key === 'Escape') focus(seek('.question .asks'));
  else if (shown) ask.key(event);
});

plug('talk', { draw, ask: refresh, stop: () => { loop = null; }, acts }, TEXT);
