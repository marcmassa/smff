// Adding projects to the list, by a path or by a search, and taking them out: one more step of the sheet of act.js, which confirms them.
import { decide, go, ready, sheet, steps } from './act.js';
import { called, listed as names, nameOf, others, page, theirs } from './act-known.js';
import { because, chips, p, pill, plain, typed, warn } from './act-parts.js';
import { chip, el, fold, icon, remark } from './draw.js';
import { plugged } from './play.js';
import { clock, count, has, say } from './text.js';

let text = ''; // that is written
let asking = null; // { text, since }: the last look that was asked for
let result = null; // { what, text, said }, or `why` there is none; always of `text`
let copied = null; // { text, done }
const chosen = new Set(); // folders of what was found

const code = (value) => el('code', plain(value));
export const reason = (why) => (has(`look.why.${why}`) ? say(`look.why.${why}`) : because(why));
const last = ({ shown }) => plain(shown.split('/').pop() || shown);
const list = (all, words) => el('ul.files', { tabindex: all.length > 10 ? 0 : null }, all.map((one) => el('li', words(one))));

const busy = () => asking?.text === text;

/** Another path: what was found of the one before is gone, as to add is to trust. */
function write(given) {
  if (given === text) return;
  [text, result] = [given, null];
}

async function ask(what, given = text) {
  if (!given.trim()) return;
  write(given);
  if (busy()) return;
  const mine = { text, since: Date.now() / 1000 };
  [asking, result] = [mine, null];
  chosen.clear();
  page.draw();
  const answer = await page.tell('/look', { [what]: given });
  if (asking !== mine) return; // another one was asked for since
  if (busy()) result = { what, text, ...answer };
  asking = null;
  page.draw();
}

const able = () => (result?.said ? result.said.found || [result.said] : []).filter((one) => one.can);
const wanted = () => able().filter((one) => result.what === 'folder' || chosen.has(one.folder));

export const copier = (what, main) => chips(pill('add-copy', { class: main ? 'pill main' : 'pill', 'data-text': what }, say('add.copy')), el('span', { role: 'status' }, copied?.text === what && say(copied.done ? 'add.copied' : 'add.uncopied')));
const command = (is, what) => what && [el('p', say(`add.run.${is}`)), typed(what), /<smff>/.test(what) && p('add.fill'), copier(what)];
const see = (root) => chips(pill('add-see', { 'data-root': root }, say('add.see')));

export const left = ({ what, count: all, places }) => (what !== 'places' ? warn('add.left.roles') : [remark('warn', count('add.left.places', all)),
  list(places, ([name, line, words]) => [code(`${name}:${line}`), ' ', plain(words)]), all > places.length && p('more', { n: all - places.length })]);
/** Why something is not known: of its git, or of the rest. */
const unread = ({ why }, git) => (why || '').split('; ').filter((part) => part && part.startsWith('.git') === git).join('; ');
function facts(one) {
  const why = unread(one, false);
  return [one.left && left(one.left), one.can && one.of && remark('branch', say('add.clone', { of: plain(one.of) })), why && remark('unknown', say('add.unread', { why: plain(why) })),
    command(one.is, one.command)];
}

const folder = (one) => [one.shown && el('p', code(one.shown)), one.is === 'none' && [p('add.several'), chips(pill('add-search', { 'data-path': one.folder }, say('add.search')))], one.is && facts(one), one.is === 'listed' && see(one.folder),
  !one.can && one.of && [el('p', code(one.of)), !one.command && chips(pill('add-other', { 'data-path': one.of }, say('add.other')))]];

const found = (one) => el('li', { 'data-key': one.folder }, chip('add-choose', chosen.has(one.folder), { 'data-root': one.folder, disabled: !one.can },
  el('span', el('b', last(one)), el('small', plain(one.shown)), one.is !== 'project' && el('small', say(`add.is.${one.is}`)))));

function search(said) {
  const free = able().length;
  return [el('p', count('add.seen', said.seen, { folder: plain(result.text.trim()) })),
    said.end && remark('warn', said.end === 'silent' ? say('add.silent', { last: plain(said.last || result.text) }) : say('add.end', { limit: say(`add.end.${said.end}`) })),
    free > 1 && chips(pill('add-all', { 'aria-pressed': chosen.size === free }, say('add.all', { n: free }))),
    el('ul.found', said.found.map(found)),
    said.copies.length > 0 && fold('copies', count('add.copies', said.copies.length), list(said.copies, (one) => [code(one.shown), one.of && [' ', say('add.copy.of', { of: plain(one.of) })], command('worktree', one.command)])),
    said.closed.length > 0 && fold('closed', count('add.closed', said.closed.length), list(said.closed, (one) => [code(one.folder), ' ', reason(one.why)]))];
}

function answered({ what, said, why }) {
  const no = why || !said.is && said.why;
  return [el('h3', { role: 'status' }, no ? reason(no) : what === 'search' ? count('add.found', said.found.length) : say(`add.is.${said.is}`)),
    said && (what === 'folder' ? folder(said) : !no && search(said))];
}

steps.add = (now) => {
  const [off, all] = [!text.trim() || busy() || null, wanted()];
  return [say('add.open'), [p('add.why'),
    el('div.form', el('label', { for: 'folder' }, say('add.folder')), el('input', { id: 'folder', type: 'text', 'data-folder': 'yes', autocomplete: 'off', spellcheck: 'false', placeholder: '~/code/shop', 'aria-describedby': 'folder-how', value: text }),
      el('p.by', { id: 'folder-how' }, say('add.how')),
      chips(pill('add-look', { class: all.length ? 'pill' : 'pill main', 'aria-disabled': off }, say('add.look')), pill('add-search', { 'aria-disabled': off }, say('add.search')))),
    el('section.part', { 'data-key': 'result' }, busy() ? el('h3', { role: 'status' }, say('live.reading'), ' ', el('time', { 'data-since': asking.since }, clock(now - asking.since)))
      : result ? answered(result) : [p('add.home.why'), chips(pill('add-home', {}, say('add.home')))])],
  all.length > 0 && pill('add-sure', { class: 'pill main' }, say('act.name.add'), all.length > 1 && ` (${all.length})`, '…')];
};

const alone = () => page?.last()?.listed === false;
const shown = () => names(theirs().map((one) => one.root));
const GIT = { elsewhere: /another folder/, broken: /not a repository/, bare: /folder of work/, large: /large/, unread: / / }; // the first that fits
function programs(one) {
  const { programs: settings, hooks } = one;
  const all = [...(settings || []).map(({ name, value }) => `${plain(name)} = ${plain(value)}`), ...(hooks || []).map((name) => plain(`.git/hooks/${name}`))];
  const git = unread(one, true);
  const more = [...git.matchAll(/(\d+) more/g)].reduce((sum, [, n]) => sum + Number(n), 0);
  return [all.length > 0 && el('div.asked', p('add.trust.some'), list(all, (one) => el('code', one)), more > 0 && el('p.strong', count('add.trust.more', more))),
    !settings || !hooks ? warn('add.trust.unknown', { why: say(`add.git.${Object.keys(GIT).find((name) => GIT[name].test(git)) || 'unread'}`) }) : !all.length && remark('check', say('add.trust.none'))];
}

others.add = { back: 'add-back', first: () => [warn('add.trust'), alone() && !wanted().some((one) => one.folder === theirs()[0]?.root) && remark('dots', say('add.first', { name: shown() }))],
  sure: () => p('act.sure.add'), confirming: ({ seen }) => [el('p', code(seen.shown)), facts(seen), programs(seen)],
  how: () => say('act.how.add'), settled: () => null, next: ({ project, state }) => [state === 'pass' && see(project), pill('add-open', {}, say('add.open'))] };
others.remove = { sure: () => p('act.sure.remove'), confirming: ({ root }) => [el('p', code(root)), theirs().length === 1 && remark('dots', say('add.alone'))],
  how: () => say('act.how.remove'), next: () => null,
  settled: ({ state, output }) => state === 'pass' && [/it is not known whether/.test(output) && remark('unknown', say('add.order.unknown')), alone() && remark('dots', say('add.alone'))] };

const start = (main) => pill('add-open', { class: main ? 'pill main' : 'pill' }, icon('plus'), say('add.open'));
export const adding = () => (plugged.create ? [plugged.create.offer(), !alone() && start()] : !alone() && start());
export const empty = () => alone() && el('section.part.empty', p('add.empty', { name: shown() }), start(true));
export const leaving = ({ root }) => page?.last()?.listed && pill('add-leave', { 'data-root': root, 'aria-label': `${say('act.name.remove')} ${nameOf(root)}` }, say('act.name.remove'), '…');

export const acts = {
  'add-open'() {
    if (!busy()) [text, result] = ['', null];
    chosen.clear();
    go('add', []);
  },
  'add-back'() {
    const refused = ready.some((one) => one.why);
    go('add', []);
    if (refused) ask(result.what, result.text);
  },
  'add-look': () => ask('folder'),
  'add-search': ({ path }) => ask('search', path),
  'add-home': () => ask('search', '~'),
  'add-other': ({ path }) => ask('folder', path),
  'add-choose': ({ root }) => { if (!chosen.delete(root)) chosen.add(root); },
  'add-all'() {
    const all = able();
    if (chosen.size === all.length) chosen.clear();
    else all.forEach((one) => chosen.add(one.folder));
  },
  'add-sure'() {
    for (const one of wanted()) called.set(one.folder, last(one));
    decide('add', wanted().map((one) => ({ root: one.folder, seen: one, given: {} })));
  },
  'add-leave'({ root }) {
    called.set(root, nameOf(root));
    decide('remove', [{ root, given: {} }]);
  },
  async 'add-copy'({ text: what }) {
    copied = { text: what, done: await navigator.clipboard.writeText(what).then(() => true, () => false) };
    page.draw();
  },
  'add-see'({ root }) {
    sheet().close();
    const row = document.querySelector(`[data-do=open][data-root="${CSS.escape(root)}"]`);
    if (row?.getAttribute('aria-expanded') === 'false') row.click();
    row?.focus();
  },
};

export function listen() {
  document.addEventListener('input', ({ target }) => {
    if (!target.dataset?.folder) return;
    write(target.value);
    page.draw();
  });
  document.addEventListener('keydown', ({ key, target, isComposing }) => key === 'Enter' && target.dataset?.folder && !isComposing && ask('folder'));
}
