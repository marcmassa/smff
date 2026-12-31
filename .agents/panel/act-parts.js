// The pieces of the sheet of act.js: files, commands, reasons, a difference and how something ended.
import { back, changing, loses, moved } from './act-modules.js';
import { chip, el, fold, icon, press, remark } from './draw.js';
import { count, has, say, since } from './text.js';

export const CHANGES = ['change', 'new', 'gone']; // what an update touches
/** A text that the server gives as it is, with what is not seen in it by its number. */
export const plain = (text) => text.replace(/(?! )[\p{C}\p{Z}\p{DI}\u2800\u{1d159}]| (?=\/|$)/gu, (one) => `<U+${one.codePointAt(0).toString(16).toUpperCase().padStart(4, '0')}>`);
/** A name by what the eye sees of it: two that are the same here can be taken for each other. */
export const like = (name) => name.toLowerCase().replace(/[1i|]/g, 'l').replace(/0/g, 'o').replace(/[^a-z\d]/g, '');
export const WROTE = ['files', 'generated', 'accepted']; // by an update
const LINES = { '+': 'smff', '-': 'ours', '@': 'place' };

export const live = ({ state }) => state === 'waiting' || state === 'running';
/** What changes the framework of a project, and what only completes a plan. */
export const applies = ({ action }) => ['update', 'modules'].includes(action);
export const plans = ({ action }) => ['plan', 'modules-plan'].includes(action);
export const good = (one) => one.state === 'pass' && (!applies(one) || Boolean(one.result?.version?.accepted));
/** Whether a note only tells something, and leaves nothing to do. */
const tells = (note) => /^note: modules that arrive: .+\. The project has no/.test(note);
export const well = (one) => good(one) && !one.result?.notes?.some((note) => !tells(note));
export const p = (...given) => el('p', say(...given));
export const by = (...given) => el('p.by', say(...given));
export const warn = (...given) => remark('warn', say(...given));
export const chips = (...inside) => el('div.chips', ...inside);
/** The top of a sheet. */
export const heading = (id, close, title) => el('header.top', el('h2', { id: `${id}-name`, tabindex: -1 }, title), press(close, { class: 'round', 'aria-label': say('read.close') }, icon('cross')));
export const pre = (text, kind) => el('pre', { tabindex: 0, class: kind }, el('code', text));
/** A request takes 64 KB, with the rest. */
export const long = (text) => new TextEncoder().encode(JSON.stringify(text)).length > 60000;
export const unseen = (hidden) => hidden > 0 && remark('warn', count('act.hidden', hidden));
export const typed = (text) => pre(text.split(/( )/).map((one) => (one === ' ' ? one : el('span', one))), 'typed'); // a command
export const paths = (list) => el('ul.files', { tabindex: list.length > 10 ? 0 : null }, list.map((one) => el('li', el('code', one.shown ?? one))));
export const whole = (key, list) => list?.length > 0 && [el('p', count(`act.${key}`, list.length)), paths(list)];
export const names = (key, list) => list?.length > 0 && fold(key, count(`act.${key}`, list.length), paths(list));
export const pill = (act, given, ...said) => press(act, { class: 'pill', ...given }, said);
export const nameless = (action, list) => `${say(`act.name.${action}`)}${list > 1 ? ` (${list})` : ''}`;

/** What its name goes by: undoing has that of what it undoes, when the record says it. */
export const kindOf = ({ action, seen }) => (action === 'undo' && seen?.last?.modules ? 'undo-modules' : action);

export function because(why, action) {
  const key = [`act.why.${why}.${action}`, `act.why.${why}`, `open.${why}`].find((one) => has(one));
  return key ? say(key, { who: '' }) : say('act.said', { why: plain(why) });
}

export const opened = (list, now = Date.now() / 1000) => (list || []).map(({ what, who, since: at, why }) => remark(['session', 'log', 'tasks'].includes(what) ? 'warn' : 'stop',
  say(`open.${what}`, { who: who ? ` (${who}${at ? `, ${since(at, now)}` : ''})` : '' }), why && [' ', has(`open.log.${why}`) ? say(`open.log.${why}`) : why]));

export const versions = (one) => one.from !== one.to && el('span', say('act.versions', one));
/** What a plan does, by files. */
export const gist = (seen) => [moved(seen.modules), versions(seen), CHANGES.map((kind) => names(kind, seen.files[kind])), names('different', seen.files.different),
  seen.edited?.length > 0 && el('div.asked', whole('edited', seen.edited)), seen.unsure && warn('act.unsure'), noted(seen.notes)];

// What a command left to do, in words of here.
const NOTES = { 'note.yours': /^your (?<path>.+?) stays in (?<of>.+?), and that of SMFF .*?as here: (?<keep>\{.+?\})\.(?:.* would fail there: (?<gone>.+))?/,
  'note.goes': /^the module '(?<of>.+?)' leaves: .* What goes: (?<lost>.+)\. To keep it, .* (?<keep>--modules=\S+)$/, 'note.render': /^the generated files of (?<of>.+) are not/, 'note.left': /^(?<of>.+) has nothing/,
  'act.later': /^update-apply will refuse this: (?<of>these)/, 'note.needs': /^(?<what>.+?)(?: is on in \S+ and needs| uses) the module '(?<of>.+)', which/, 'note.stays': /^(?<path>.+) stays, .+'(?<of>.+)' leaves/,
  'note.together': /^not changed yet, nor copied: (?<of>.+)\. The files/,
  'note.lacks': /^(?:the module .+ is not complete(?::| without) )?(?<path>.+?)(?: is not|, deleted|, which update-keep)/,
  'note.command': /^the module '(?<of>.+)' comes without its command (?<path>\S+):/, 'note.arrives': /^modules that arrive: (?<of>.+)\. The project has no/ };
export const noted = (list) => (list || []).filter((one) => !/^(note: )?they are /.test(one)).map((one) => {
  const [text, command] = one.replace(/^note: /, '').split(/run after this: (.+)/i);
  const key = Object.keys(NOTES).find((name) => NOTES[name].test(text));
  const { lost, keep, gone, ...rest } = key ? text.match(NOTES[key]).groups : {};
  return [remark('warn', key ? say(key === 'act.later' && changing() ? 'note.apart' : key, { ...rest, lost: loses(rest.of, lost) }) : text), keep && typed(keep), gone && p('note.fails', { of: gone }), command && [command.startsWith('./') && p('note.where'), typed(command)]];
});

/** The deleted files that a note asks to bring. */
const asked = (note) => note.match(/ update-accept (?:'[^']*'|\S+) (.+)$/)?.[1].split(' ') || [];
/** The note without the file that a command decided about, or null. */
function without(note, command) {
  const [all, rest] = [asked(note), asked(note).filter((path) => !command?.endsWith(` ${path}`))];
  return rest.length === all.length ? note : rest.length ? note.replace(` without ${all.join(', ')}, `, ` without ${rest.join(', ')}, `).replace(all.join(' '), rest.join(' ')) : null;
}
/** Whether all that a note asks for has its buttons among the different files. */
export const listed = (note, different) => asked(note).length > 0 && asked(note).every((path) => different?.some((one) => one.path === path));

/** What the actions of a project left to do, but for those undone. */
export function left(all) {
  const levels = [[]];
  for (const { action, result, command } of all.filter((one) => one.result && !plans(one)).sort((one, two) => one.since - two.since)) {
    if (action === 'undo') levels.pop();
    if (applies({ action }) || !levels.length) levels.push([]);
    const last = levels.at(-1);
    if (['take', 'keep'].includes(action)) levels.splice(-1, 1, last.map((one) => without(one, command)).filter((one) => one && !/update-apply will refuse this/.test(one))); // that file is decided, and its answer says what is left
    levels.at(-1).push(...(result.notes || []).filter((one) => !tells(one)));
  }
  return [...new Set(levels.at(-1))];
}

const MODULE = /^module '?([\w-]+)'? not selected$/;
const reasonOf = (said) => (MODULE.test(said) ? say('reason.module', { name: said.match(MODULE)[1] }) : has(`reason.${said}`) ? say(`reason.${said}`) : said);

/** The difference of the open file, and its buttons. */
export function difference({ path, take, keep }, { said, why }) {
  if (!said) return el('p.by', why ? because(why) : say('live.reading'));
  return el('div.inside', said.kind === 'text' ? [by('act.signs'), !said.ours && p('act.absent'), !said.smff && p('act.dropped'),
    el('pre.diff', { tabindex: 0 }, said.text.split('\n').map((one) => el('span', { class: LINES[one[0]] }, one || ' '))), said.cut && p('act.cut')]
    : p(`act.kind.${said.kind}`),
  chips(take && said.take && pill('act-take', { 'data-path': path }, nameless('take'), '…'), keep && pill('act-keep', { 'data-path': path }, nameless('keep'), '…')));
}

/** The different files of one project, and its last update. */
export function rest(root, { different = [], last } = {}, { file, later, runs }, now) {
  return [different.length > 0 && el('section.part', el('h3', count('act.different', different.length)), p(later ? 'act.later' : 'act.decide'),
    el('ul.choices', different.map((one) => el('li', { 'data-key': one.path },
      press('act-file', { 'data-path': one.path, 'aria-expanded': file?.path === one.path }, icon('open'), el('span', el('code', one.shown), el('small', reasonOf(one.reason)))),
      file?.path === one.path && difference(later && !one.first ? { path: one.path } : one, file))))),
  last && !runs && el('section.part', el('h3', say('act.last')), el('p', versions(last), versions(last) && ' · ', since(last.at, now)),
    last.state === 'started' && warn('act.cutoff', { id: last.shown }), back(last.modules), WROTE.map((key) => names(key, last[key])),
    chips(pill('act-undo', { 'data-root': root }, say(last.state === 'started' ? 'act.repair' : 'act.undo'))))];
}

/** How a project is now, after something that did not end well: `half`, `same`, `done` or `unknown`. */
export function truth({ action, since, sent, command }, { why, last, different = [] }) {
  if (last?.state === 'started') return 'half';
  const began = since ?? sent;
  if (why && !['checkout', 'origin', 'ahead'].includes(why) || !began || !command || command.includes("$'")) return 'unknown';
  return (applies({ action }) ? !(last?.at >= began) : action === 'undo' ? last && command.includes(`--id=${last.id} `)
    : different.some(({ path }) => command.endsWith(` ${path}`) || command.endsWith(`'${path}'`))) ? 'same' : 'done';
}

/** What a command that ended well says that it did. */
export function outcome({ action, result }) {
  if (!result) return p('act.silent');
  const { conflicts, rendered, version, backup } = result;
  return [noted(result.notes), applies({ action }) && [moved(result.modules), !version?.accepted && [warn('act.unaccepted'), version?.said && pre(version.said)],
    el('p', count('act.changed', result.changed), rendered?.changed.length > 0 && [' ', count('act.rendered', rendered.changed.length)]),
    conflicts?.length > 0 && [names('different', conflicts), p('act.decide')],
    rendered?.replaced.length > 0 && el('div.asked', whole('replaced', rendered.replaced), p('act.copy', { folder: `${backup}/generated` }))],
  action === 'take' && !result.notes?.some((one) => one.includes('not changed yet')) && p('act.copy', { folder: `${backup}/before` }), action === 'undo' && el('p', count('act.returned', result.files)),
  action !== 'keep' && remark('branch', say('act.uncommitted')), (applies({ action }) || action === 'take') && p('act.ignored'), applies({ action }) && p('act.undoable')];
}

/** The projects to choose from, `all` with what is `known` of each: those of `roots` are chosen. `most` chooses many at once. */
export const choosing = (act, all, roots, most, known) => [chips(most, pill('act-none', {}, say('act.none'))), chips({ role: 'group', 'aria-label': say('choose') },
  all.map((one) => chip(act, roots.includes(one.root), { 'data-key': one.root, 'data-root': one.root }, el('span', one.name), el('small', known(one)))))];

export const how = (one) => say(one.state !== 'pass' ? `act.${one.state}` : !good(one) ? 'act.done.part' : !well(one) ? 'act.done.notes' : applies(one) ? 'act.done.update' : 'act.done');
