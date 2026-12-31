// Where a talk begins: from what, in which folder, with which CLI and what it may do; and what the agent gets first, seen before it is sent.
import { named } from '../act-known.js';
import { because, chips, long, p, plain, pre, typed, unseen, warn } from '../act-parts.js';
import { copier } from '../add.js';
import { held } from '../chain.js';
import { cliOf } from '../day.js';
import { chip, dotted, el, focus, fold, icon, press, remark, rich } from '../draw.js';
import { page, plugged } from '../play.js';
import { say } from '../text.js';

const MAY = { read: 'eye', write: 'edit', checks: 'shield' };
const form = { root: null, cli: null, folder: null, may: 'write', text: '', from: null };
let first = null; // what the server says that the agent gets first: { key, said, why, ready, again (it changed) }
let sending = false;
let failed = null;
let turn = 0; // another when the form begins empty
let clis = {};
let stops = {}; // why one cannot begin now, by its name

const able = () => (page.last()?.projects || []).filter((one) => one.git !== false && one.worktrees?.some((tree) => tree.there));
const project = () => able().find((one) => one.root === form.root) || able()[0];
const places = (one) => one.worktrees.filter((tree) => tree.there);
const usable = () => Object.keys(clis).filter((name) => clis[name].talk && !clis[name].talk.length && !stops[name] && !['absent', 'silent', 'reading'].includes(clis[name].why));
const cli = () => (usable().includes(form.cli) ? form.cli : usable()[0]);

/** The copy where the work of a feature or of a branch is; without one, the folder of the project. */
function placed(one) {
  const all = places(one);
  const { feature, branch } = form.from || {};
  const keys = held(one);
  return (form.folder && all.find(({ path }) => path === form.folder)) || (branch && all.find((tree) => tree.branch === branch))
    || (feature && all.find((tree) => keys.get(tree.branch) === feature)) || all.find(({ path }) => path === one.root) || all[0];
}

function lines(one) {
  const { feature, step, piece, branch, what } = form.from || {};
  const item = one.features?.find(({ key }) => key === feature);
  return [feature && say('talk.from.feature', { what: dotted(item?.id || feature, item?.title || item?.name) }), item?.spec && item.name && say('talk.from.spec', { what: `specs/${item.id}-${item.name}/` }),
    step && say('talk.from.step', { what: what || step }), piece && say('talk.from.piece', { what: dotted(what, piece) }), branch && say('talk.from.branch', { what: dotted(branch, what !== branch && what) })].filter(Boolean).join('\n');
}

function asked() {
  const one = project();
  const { feature, step } = form.from || {};
  return { action: 'talk-begin', project: one.root, cli: cli(), may: form.may, folder: placed(one).path, ...(feature && { feature }), ...(step && { step }), from: lines(one) };
}

/** What the agent would get is asked for as soon as something of it is another. It begins nothing. */
async function look() {
  if (!project() || !cli()) return;
  const what = asked();
  const key = JSON.stringify(what);
  if (first?.key === key) return;
  const mine = first = { key, said: first?.said };
  const { said, why } = await page.tell('/act', what);
  if (first !== mine) return;
  Object.assign(mine, { said, why, ready: Boolean(said) });
  page.draw();
}

export async function begin() {
  if (sending || !form.text.trim() || !first?.ready || long(form.text)) {
    focus(document.getElementById('talk-first'));
    return null;
  }
  [sending, failed] = [true, null];
  page.draw();
  const what = asked();
  const { said, why } = await page.tell('/act', { ...what, text: form.text.trim(), shown: first.said.shown });
  sending = false;
  if (said?.id) {
    Object.assign(form, { text: '', from: null, folder: null });
    [first, turn] = [null, turn + 1];
    return { root: what.project, id: said.id };
  }
  if (said) first = { key: JSON.stringify(what), said, ready: true, again: true };
  else failed = why;
  page.draw();
  return null;
}

export function from({ root, feature, step, piece, branch, what }) {
  Object.assign(form, { root: root || form.root, folder: null, from: feature || piece || branch ? { feature, step, piece, branch, what } : null });
  [first, failed] = [null, null];
}

export const permissions = (act, may, all = Object.keys(MAY)) => el('div.mays', { role: 'group', 'aria-label': say('talk.may') }, all.map((one) =>
  press(act, { class: 'may', 'data-may': one, 'aria-pressed': one === may }, icon(MAY[one]), el('span', el('b', say(`talk.may.${one}`)), el('small', rich(say(`talk.may.${one}.why`)))))));
export const seen = (said, again) => el('section.first-lines', { 'data-key': 'first' }, again && warn('talk.again'),
  said.given && [el('p.strong', say('talk.first')), pre(said.given, 'said')], unseen(said.hidden));

export const back = () => press('talk-back', { class: 'back' }, icon('back'), say('view.talk'));
/** In a sentence, a space before a path hides nothing. */
export const sentence = (said) => said.replaceAll('<U+0020>', ' ');
const STOPS = { keyring: 'login', 'use Codex once': 'once', 'cannot turn it off': 'rules' };
/** Why each CLI that cannot hold a talk cannot. */
const lacking = () => Object.entries(clis).filter(([name]) => !usable().includes(name)).map(([name, { why, talk }]) => {
  const about = { cli: cliOf(name), lacks: (talk || []).join(', ') };
  if (stops[name] && !why && !talk?.length) {
    const known = Object.keys(STOPS).find((one) => stops[name].includes(one));
    return el('div.given', remark('warn', say('talk.cli.stops', about), known && [' ', say(`talk.stops.${STOPS[known]}`)]), el('small', sentence(plain(stops[name]))));
  }
  return remark(why === 'reading' ? 'work' : 'unknown', say(why === 'reading' ? 'talk.cli.reading' : ['absent', 'silent'].includes(why) ? 'talk.cli.absent' : talk?.includes('talk') ? 'talk.cli.none' : 'talk.cli.old', about));
});

export function beginning({ clis: known, stops: why }) {
  [clis, stops] = [known || {}, why || {}];
  const one = project();
  if (!one) return el('article.room-of', { 'data-key': 'new' }, back(), el('h1.say.title', { tabindex: -1 }, say('talk.new')), remark('branch', say('talk.git')));
  look();
  const place = placed(one);
  const wait = sending || !form.text.trim() || !first?.ready || long(form.text);
  return el('article.room-of.new', { 'data-key': 'new' }, back(), el('h1.say.title', { tabindex: -1 }, say('talk.what'), ' ', el('b', one.name), '?'),
    el('div.box-in', el('textarea', { id: 'talk-first', 'data-key': `first-${turn}`, 'data-talk': 'first', rows: 3, 'aria-label': say('talk.write'), placeholder: say('talk.hint') }, form.text),
      el('div.under-in', el('span.by', say('talk.quota')), press('talk-begin', { class: 'send', 'aria-label': say('talk.begin'), title: say('talk.begin'), 'aria-disabled': wait || null }, icon(sending ? 'work' : 'down', sending && 'turning')))),
    long(form.text) && p('talk.big'), (failed || first?.why) && el('p.remark', { role: 'alert' }, icon('warn'), el('span', sentence(because(failed || first.why)))),
    !usable().length && [lacking(), plugged.orders && press('talk-order', { class: 'pill' }, say('talk.order'))],
    permissions('talk-may', form.may),
    form.may !== 'read' && el('p.by', say('talk.risk')),
    able().length > 1 && el('div.field-of', el('p.strong', say('fact.project')), chips(able().map((each) => chip('talk-set', each === one, { 'data-key': each.root, 'data-field': 'root', 'data-value': each.root }, el('span', named(each.root)))))),
    usable().length > 1 && el('div.field-of', el('p.strong', say('fact.cli')), chips(usable().map((name) => chip('talk-set', name === cli(), { 'data-key': name, 'data-field': 'cli', 'data-value': name }, cliOf(name))))),
    places(one).length > 1 ? el('div.field-of', el('p.strong', say('detail.folder')), chips(places(one).map((tree) => chip('talk-set', tree === place, { 'data-key': tree.path, 'data-field': 'folder', 'data-value': tree.path }, el('span', dotted(tree.name, tree.branch)))))) : null,
    el('p.by', el('code', plain(place.path))),
    first?.said && seen(first.said, first.again), form.from && press('talk-from', { class: 'pill' }, icon('cross'), say('talk.from.none')), usable().length > 0 && lacking());
}

export const acts = {
  'talk-may': ({ may }) => { form.may = may; },
  'talk-set'({ field, value }) {
    form[field] = value;
    if (field === 'root') Object.assign(form, { folder: null, from: null });
  },
  'talk-from': () => { form.from = null; },
};
export const write = (text) => { form.text = text; };

const quoted = (text) => (/^[\w./-]+$/.test(text) ? text : `'${text.replaceAll("'", "'\\''")}'`);
const RESUME = { claude: 'claude --resume', codex: 'codex resume' };
/** How to go on with a talk in a terminal; its session is there once its CLI worked. */
export function terminal({ cli: name, folder, session, known }) {
  if (!RESUME[name] || !known || !/^[\w-]+$/.test(session)) return null;
  const command = `cd ${quoted(folder)} && ${RESUME[name]} ${session}`;
  return fold('terminal', say('talk.terminal'), el('div.more', p('talk.terminal.why'), typed(command), copier(command)));
}
