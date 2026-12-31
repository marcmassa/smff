// What an agent asks the person: all of it is seen before a yes, and a yes is a press or a key on the question itself.
import { because, chips, plain, unseen, warn } from '../act-parts.js';
import { el, focus, icon, press, remark, rich } from '../draw.js';
import { page } from '../play.js';
import { count, say } from '../text.js';
import { diff, given, lines, near, patches, wordsOf } from './talk-lines.js';

const STILL = 700; // milliseconds that a question is there before a yes counts: a press for what was there before is not for it

let now = null;
let watched = null;
let ways = null; // what talk.js does with an answer
export const connect = (give) => { ways = give; };

/** All of the question was in sight once its end was: before that a yes does nothing. */
const ends = new IntersectionObserver((all) => {
  if (!now || now.seen || !all.some((one) => one.isIntersecting)) return;
  now.seen = true;
  page.draw();
});

function begins(question) {
  if (now?.digest === question.digest) return;
  const mine = now = { digest: question.digest, since: performance.now(), seen: false, chosen: {}, sent: false, why: null, question };
  setTimeout(() => mine === now && page.draw(), STILL + 20);
}
export const over = () => { now = null; };

const ripe = () => now && now.seen && !now.sent && performance.now() - now.since >= STILL;
const asks = () => now.question.input?.questions || [];
const own = (index) => document.getElementById(`own-${index}`)?.value.trim() || '';
const answerOf = (one, index) => [...now.chosen[index] || [], own(index)].filter(Boolean).join(', ');
const whole = () => asks().every((one, index) => answerOf(one, index));

async function send(said) {
  const mine = now;
  if (!mine || mine.sent || (said.yes && !ripe())) return;
  [mine.sent, mine.why] = [true, null];
  page.draw();
  const why = await ways.answer({ digest: mine.digest, ...said });
  if (why) [mine.sent, mine.why] = [false, why];
  page.draw();
}
const reason = () => document.getElementById('talk-why')?.value.trim() || '';
const reply = () => whole() && send({ yes: true, answers: Object.fromEntries(asks().map((one, index) => [ways.raw(now.question)?.[index]?.question ?? one.question, answerOf(one, index)])) });

function choose(index, label) {
  const { multiSelect } = asks()[index];
  const some = now.chosen[index] || [];
  now.chosen[index] = some.includes(label) ? some.filter((one) => one !== label) : multiSelect ? [...some, label] : [label];
  if (!multiSelect && asks().length === 1 && ripe()) {
    now.chosen[index] = [label];
    reply();
  }
}

export const acts = {
  'talk-yes': () => send({ yes: true }),
  'talk-always': () => send({ yes: true, talk: true }),
  'talk-no': () => send({ yes: false, text: reason() }),
  'talk-choose': ({ index, label }) => choose(Number(index), label),
  'talk-reply': reply,
};

/** A key inside the question. In a text it is only a letter; there, Enter sends the reason, or what was written. */
export function key(event) {
  const { target, key: what } = event;
  if (!now || !target.closest('.question') || event.metaKey || event.ctrlKey || event.altKey || event.repeat || event.isComposing) return;
  const texts = target.matches('input, textarea');
  if (texts && what === 'Escape') focus(document.querySelector('.question .asks'));
  else if (texts && what === 'Enter') { if (target.id === 'talk-why') acts['talk-no'](); else reply(); }
  else if (texts) return;
  else if (now.question.tool === 'AskUserQuestion') {
    const index = Math.max(0, asks().findIndex((one, at) => !answerOf(one, at)));
    const label = asks()[index].options?.[Number(what) - 1]?.label;
    if (!label) return;
    choose(index, label);
  } else if (/^[ys]$/i.test(what)) acts['talk-yes']();
  else if (/^t$/i.test(what) && now.question.talk) acts['talk-always']();
  else if (/^n$/i.test(what)) focus(document.getElementById('talk-why'));
  else return;
  event.preventDefault();
  page.draw();
}

const kbd = (what) => el('kbd', { 'aria-hidden': 'true' }, what);
const button = (act, main, letter, words, waits, more) => press(act, { class: main ? 'pill main' : 'pill', 'aria-disabled': waits || null, 'aria-keyshortcuts': letter, ...more }, words, letter && kbd(letter));

function choices(waits) {
  const all = asks();
  const alone = all.length === 1 && !all[0].multiSelect;
  return [all.map((one, index) => el('div.choice', { role: 'group', 'aria-labelledby': `choice-${index}`, 'data-key': index }, el('p.strong', { id: `choice-${index}` }, one.question), one.multiSelect && el('p.by', say('talk.several')),
    (one.options || []).map((each, at) => press('talk-choose', { class: 'option', 'data-index': index, 'data-label': each.label, 'aria-pressed': Boolean(now.chosen[index]?.includes(each.label)), 'aria-disabled': waits || null },
      el('span.nth', now.chosen[index]?.includes(each.label) ? icon('check') : String(at + 1)), el('span', el('b', each.label), el('small', each.description), each.preview && el('code', each.preview)))),
    el('input', { id: `own-${index}`, 'data-key': now.digest, 'data-kept': document.getElementById(`own-${index}`)?.dataset.key === now.digest ? 'yes' : null, 'aria-label': say('talk.own'), placeholder: say('talk.own'), autocomplete: 'off' }))),
  chips((!alone || own(0)) && button('talk-reply', true, null, say('talk.reply'), waits || !whole()), button('talk-no', false, null, say('talk.none'), now.sent))];
}

const WHYS = { 'decides what is checked': 'decides', 'record that proves': 'decides', 'spec that is approved': 'spec', 'out of the folder': 'out', 'folder of Git': 'out', 'another name': 'out', 'can lead to another': 'out' };
const whyOf = (why) => { const found = Object.keys(WHYS).find((one) => why?.includes(one)); return found && remark('warn', say(`talk.why.${WHYS[found]}`)); };

export function question(said, folder) {
  begins(said);
  now.question = said;
  const { tool, input, command, file, change, hidden, danger = [], changed = [], unknown } = said;
  const waits = !ripe();
  const asking = tool === 'AskUserQuestion';
  const files = change?.files;
  const title = files?.length > 1 ? count('talk.asks.changes', files.length) : change ? say('talk.asks.change') : wordsOf('asks', tool);
  const skips = files ? ['changes', 'file_path'] : command ? ['command', 'description', 'shell', 'reason'] : change ? ['file_path', 'content', 'old_string', 'new_string'] : ['file_path'];
  queueMicrotask(() => {
    const end = document.querySelector('.question .end');
    if (!end || end === watched) return;
    ends.disconnect();
    ends.observe(watched = end);
  });
  return el('section.question', { 'data-key': said.digest, class: `question${danger.length ? ' danger' : ''}`, 'aria-labelledby': 'talk-asks' },
    el('h2.asks', { id: 'talk-asks', tabindex: -1 }, icon(danger.length ? 'warn' : 'ask'), el('span', title)),
    danger.length > 0 && el('p.danger', rich(say('talk.danger')), ' ', danger.map((one) => [el('code', one), ' '])),
    whyOf(said.why), changed.length > 0 && [warn('talk.changed'), changed.map((one) => [el('p.path', el('code', one.what)), diff(lines({ line: 1, gone: one.before, new: one.after }))])],
    command && [el('pre.entire', { tabindex: 0 }, el('code', command)), input.description && el('p.by', say('talk.says', { what: input.description })),
      input.reason && [el('p.by', say('talk.says', { what: input.reason })), remark('warn', say('talk.leaves'))]],
    !files && file && el('p.path', el('code', near(file, folder))),
    files ? patches(files, folder) : change && diff(lines(change)), unknown && remark('warn', say('talk.unknown', { why: plain(unknown) })),
    !asking && given(input, skips), unseen(hidden),
    !asking && el('p.by', say('talk.in', { folder: said.folder || folder }), command && [input.shell && ` ${say('talk.shell', { shell: input.shell })}`, ' ', say('talk.as-you')]),
    asking && choices(waits),
    now.why && el('p.remark', { role: 'alert' }, icon('warn'), el('span', because(now.why))),
    el('i.end'),
    !asking && el('div.replies', button('talk-yes', true, say('talk.key.yes'), say('talk.yes'), waits), said.talk && button('talk-always', false, 'T', say('talk.always'), waits),
      el('div.no', el('input', { id: 'talk-why', 'data-key': said.digest, 'data-kept': document.getElementById('talk-why')?.dataset.key === said.digest ? 'yes' : null, 'aria-label': say('talk.reason'), placeholder: say('talk.reason'), autocomplete: 'off' }), button('talk-no', false, 'N', say('talk.no'), now.sent))));
}

document.addEventListener('input', ({ target }) => { if (target.closest('.question .choice')) page.draw(); });
