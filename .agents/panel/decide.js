// Approving a spec and starting its feature, beside its text in the tray of read.js. The form comes once the end of both was on the
// screen, and sends their digest: with another one, all has to be read again.
import { PARTS } from './act-decide.js';
import { because, p, pill, pre, typed, warn } from './act-parts.js';
import { decide } from './act.js';
import { el, focus, icon, press, remark } from './draw.js';
import { markdown } from './markdown.js';
import { questions as asked } from './questions.js';
import { count, say } from './text.js';

let page = null; // { draw } of app.js
let now = null; // { root, feature, decision } of the spec that is shown, as the server gave it
let changed = false; // its texts, while the person had them open
let wide = false; // whether the end of a text was seen, and not the last column of a table
let watcher = null; // of the end of the text that is shown
const reached = new Map(); // a spec and its digest -> the texts whose end was on the screen
const answers = new Map(); // a question, whole -> true for its proposal, or what the person wrote
let name = null; // as the person wrote it

const whole = ({ root, feature, decision }) => [root, feature, decision.digest].join('\n');
const of = ({ id, question, proposed }) => [now.root, now.feature, id, question, proposed].join('\n');
const done = () => (now?.decision?.digest && reached.get(whole(now))) || new Set();
const open = () => now?.decision?.can === 'approve';
const reply = (one) => answers.get(of(one));
const answered = (one) => reply(one) === true || Boolean(reply(one)?.trim());
const signed = () => (name ?? now.decision.name ?? '').trim();
/** What is still missing in the form, in words. */
const lacking = () => [...now.decision.questions.filter((one) => !answered(one)).map(({ id }) => say('decide.lacks.answer', { id })), !signed() && say('decide.lacks.name')].filter(Boolean);
const unread = () => PARTS.filter((one) => !done().has(one));

/** Takes the spec that is shown, or null. */
export function settle(shown, decision, texts) {
  const before = now;
  const found = decision?.can === 'approve' ? asked(...PARTS.map((one) => markdown(texts[one] || '').blocks)) : [];
  now = shown && decision ? { root: shown.root, feature: shown.feature, decision: { ...decision, questions: found } } : null;
  const same = now && before?.root === now.root && before.feature === now.feature;
  changed = Boolean(same && (changed || before.decision.digest !== decision.digest));
}

export const deciding = open;

/** What goes after a text that waits for an approval: what cannot be seen in it, and the mark of its end. */
export function closing(part, left, edges) {
  watcher?.disconnect();
  wide = false;
  if (!open() || !PARTS.includes(part)) return null;
  const [mine, end] = [whole(now), el('div.end')];
  const unseen = new Set([end, ...edges]);
  watcher = new IntersectionObserver((seen) => {
    seen.forEach((one) => one.isIntersecting && unseen.delete(one.target));
    const was = wide;
    wide = unseen.size > 0 && !unseen.has(end);
    if (!unseen.size && !reached.get(mine)?.has(part)) reached.set(mine, new Set([...reached.get(mine) || [], part]));
    else if (wide === was) return;
    page.draw();
  });
  unseen.forEach((one) => watcher.observe(one));
  return [left.length > 0 && el('div.asked.left', p('decide.left'), el('ul', left.map((one) => el('li', el('code', one))))), end];
}

/** The button of a text, with a mark once its end was seen. */
export function part(one, shown) {
  const [read, title] = [open() && done().has(one), say(`read.${one}`)];
  return press('part', { class: 'pill', 'data-part': one, 'aria-pressed': one === shown, 'aria-label': read ? say('decide.reached', { part: title }) : null }, read && icon('check', 'good'), title);
}

/** Above the text: how the spec is, and what can be done with it. */
export function standing() {
  if (!now) return null;
  const { can, why, said, status, approval, roles, people, command, hidden, hook, order } = now.decision;
  const by = approval && { by: approval.by };
  if (can === 'start') return el('div.asked.stand', remark('check', say('decide.ready', by)), pill('decide-start', { class: 'pill main' }, say('act.name.start'), '…'));
  if (order === 'order') return el('div.stand', remark('work', say('open.order', { who: '' })));
  if (!why && !can && order !== 'moved') return status === 'in_progress' && el('div.stand', remark('build', say('decide.started')), hook && [warn('decide.hook'), pre(hook)]);
  return el('div.asked.stand', order === 'moved' ? warn('decide.moved') : approval && warn('decide.stale', by),
    !can && !why ? null : can ? [changed && unread().length > 0 && warn('decide.changed'), remark('person', say('decide.waits')), hidden > 0 && remark('warn', count('decide.hidden', hidden))]
      : [remark(why === 'team' ? 'team' : 'warn', because(why)), said && el('p', said)],
    why === 'team' && [p(...(roles.length ? ['decide.roles', { roles: roles.join(', ') }] : ['decide.roles.unknown'])),
      people.length > 0 && p('decide.people', { people: people.join(', ') }), p('decide.team.how'), typed(command)]);
}

function question(one) {
  const [key, said] = [of(one), reply(one)];
  const field = `answer-${one.id}`;
  return el('li', { 'data-key': key }, el('p.strong', one.question ? [el('b', one.id), ' ', one.question] : say('decide.other')),
    one.proposed && [p('decide.proposed', { text: one.proposed }), press('decide-take', { class: 'pill', 'data-id': one.id, 'aria-pressed': said === true }, said === true && icon('check'), say('decide.take'))],
    said !== true && [el('label', { for: field }, say(one.proposed ? 'decide.own' : 'decide.answer')), el('textarea', { id: field, 'data-answer': one.id, rows: 2, maxlength: 2000 }, said || '')]);
}

/** Below the text: what to read next, or the form. */
export function form(shown) {
  if (!open()) return null;
  const left = unread();
  if (left.length) {
    const next = left.find((one) => one !== shown);
    return el('div.next', { role: 'status' }, p('decide.unread', { part: left.map((one) => say(`read.${one}`)).join(', ') }), wide && p('decide.wide'),
      next && pill('part', { class: done().has(shown) || !PARTS.includes(shown) ? 'pill main' : 'pill', 'data-part': next }, say('decide.next', { part: say(`read.${next}`) })));
  }
  const [{ questions }, lacks] = [now.decision, lacking()];
  return el('section.asked.form', { 'data-key': 'form' }, el('h2', say('decide.title')),
    questions.length ? [p('decide.questions'), questions.filter((one) => one.proposed && reply(one) !== true).length > 1 && el('div.chips', { 'data-key': 'all' }, pill('decide-all', {}, say('decide.all'))),
      el('ol', questions.map(question))] : p('decide.none'), p('decide.elsewhere'),
    el('label', { for: 'signs' }, say('decide.name')), el('input', { id: 'signs', type: 'text', 'data-name': 'yes', maxlength: 100, autocomplete: 'name', spellcheck: 'false', value: name ?? now.decision.name ?? '' }),
    el('p.by', say('decide.name.why')),
    el('p', { role: 'status' }, lacks.length > 0 && say('decide.lacks', { what: lacks.join(', ') })),
    pill('decide-approve', { class: 'pill main', 'aria-disabled': lacks.length > 0 || null }, say('act.name.approve'), '…'));
}

export const acts = {
  'decide-take'({ id }) {
    const one = now.decision.questions.find((other) => other.id === id);
    answers.set(of(one), reply(one) === true ? '' : true);
  },
  'decide-all'() {
    for (const one of now.decision.questions) if (one.proposed && !answered(one)) answers.set(of(one), true);
    queueMicrotask(() => focus(document.querySelector('.form [data-do=decide-take]'))); // once it is drawn, without this button
  },
  'decide-approve'() {
    if (!open() || unread().length || lacking().length) return;
    const { digest, tasks, questions } = now.decision;
    decide('approve', [{ root: now.root, seen: { questions }, given: { feature: now.feature, digest, tasks, read: PARTS.filter((one) => done().has(one)).join(','), reviewer: signed(),
      answers: JSON.stringify(Object.fromEntries(questions.map((one) => [one.id, reply(one) === true || reply(one).trim()]))) } }]);
  },
  'decide-start': () => now?.decision.can === 'start' && decide('start', [{ root: now.root, given: { feature: now.feature } }]),
};

/** Joins it to the page. What is written in the form is kept as it is written. */
export function connect(given, tray) {
  page = given;
  tray.addEventListener('input', ({ target }) => {
    const { answer, name: signs } = target.dataset;
    if (!open() || answer === undefined && signs === undefined) return;
    const before = lacking().join();
    if (signs === undefined) answers.set(of(now.decision.questions.find((one) => one.id === answer)), target.value);
    else name = target.value;
    if (lacking().join() !== before) page.draw();
  });
}
