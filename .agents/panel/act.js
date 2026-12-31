// What the person asks SMFF to do: a plan, its confirmation, how it goes and ends, the different files, and undoing. Only the codes
// of a confirmation on the page are sent to run. To look runs nothing of a project.
import { asks, begin, changing, chooser, does, given, home, keep, kinds, learn, meant, needing, recall, turn } from './act-modules.js';
import { about, attend, certain, check, decides, how, ofFeature, onward, over as tally, pressed, settled, tipped, tipping, verdict, well } from './act-decide.js';
import { doing, ends, going, join, known, lasting, listed, named, others, page, sent, theirs, twin, way } from './act-known.js';
import { CHANGES, applies, because, by, choosing, gist, good, heading, kindOf, left, listed as below, live, nameless, noted, opened, outcome, p, pill, plans, pre, rest, truth, typed } from './act-parts.js';
import { counts, hold, listen, waits } from './act-press.js';
import { adrift, byId, el, fold, icon, press, remark, seek, ticking } from './draw.js';
import { count, say } from './text.js';

const [PAUSE, AWAY] = [600, 5000]; // milliseconds between two questions about what runs; and when nobody answered

let step = null; // null while it is closed, `pick`, `look`, `sure` or `went`
let roots = []; // the projects that it is about
export let ready = []; // what waits for a yes: { root, action, given, seen }, with what the server said, or `why` it refuses
let went = []; // the codes whose end is shown
let news = null; // what has just ended, or why nothing was sent
let file = null; // the different file that is open: { path, said }
let sending = false;
let cut = null; // `silent` or `refused`, while nobody says how it goes
let visit = {}; // another at each step, and when the sheet closes
const looks = new Map(); // folder -> its plan, its last update and its different files, as the server gave them
const turns = new Map(); // folder -> its newest look
const ran = new Set(); // the projects that were drawn while something ran there

export const sheet = () => byId('act');
const touched = (seen) => CHANGES.flatMap((kind) => seen?.files?.[kind] || []).length > 0 && does(seen);
/** Once all are read, the projects that can be updated, with their whole plan or without it. */
const able = (whole) => (roots.some((root) => !looks.has(root)) ? [] : roots).filter((root) => !doing(root) && !looks.get(root)?.why && touched(looks.get(root)) && (looks.get(root).plan !== null) === whole);

/* What it asks */

const fate = (code) => page.tell(`/action?id=${encodeURIComponent(code)}`);

function forget(root) {
  looks.delete(root);
  turns.delete(root);
}

async function look(which = roots) {
  await Promise.all(which.map(async (root) => {
    const turn = {};
    turns.set(root, turn);
    const [plan, now] = [await page.tell(way('/plan', root) + asks()), await page.tell(way('/update', root))];
    for (const { id } of lasting().filter((one) => one.project === root && !live(one) && !ends.has(one.id))) {
      const { said } = await fate(id);
      if (said) ends.set(id, said);
    }
    if (turns.get(root) !== turn) return;
    looks.set(root, { ...plan.said, ...(now.said && { last: now.said.last, different: now.said.different, open: now.said.open }), why: plan.why || now.why || plan.said.why });
    learn(root, looks.get(root));
    still();
    page.draw();
  }));
}

const still = () => hold(step === 'sure' ? page.draw : null);

function show(next) {
  const began = !step;
  [step, sending, visit] = [next, false, {}];
  still();
  page.draw();
  if (began) sheet().showModal();
  sheet().querySelector('.act').scrollTop = 0;
  sheet().querySelector('h2').focus();
}

/** Another step, for these projects, from its beginning. `what` has just ended. */
export function go(next, which, what = null) {
  [roots, news, file] = [which, what, null];
  show(next);
}

function open(which) {
  which.forEach(forget);
  go('look', which);
  look();
}

/** Opens the plans of putting or taking a module in some projects. Nothing changes. */
export function change(kind, name, which) {
  begin(kind, name);
  open(which);
}

const confirmed = (list) => Promise.all(list.map(async ({ root, action, given, seen }) => {
  const { said, why } = await page.tell('/act', { action, project: root, ...given });
  return { root, action, given, seen, why, ...said };
}));

/** One thing at a time. `work` is given `here`: once the person has left, nothing more is sent nor shown. */
async function once(work) {
  if (sending) return;
  const mine = visit;
  sending = true;
  page.draw();
  await work(() => mine === visit && sheet().open !== false);
}

/** Asks for the confirmation of an action in some projects. `given` is what it needs of each one. Nothing runs. */
const prepare = (action, which, given) => once(async (here) => {
  const found = await confirmed(which.map((root) => ({ root, action, seen: looks.get(root), given: given(looks.get(root)) })));
  if (!here()) return;
  [ready, news] = [found, null];
  show('sure');
  look(ready.filter((one) => one.why).map((one) => one.root)); // which says what is open
});

/** The same for something of act-decide.js, that needs no plan: [{ root, given, seen }]. */
export function decide(action, list) {
  ready = list.map((one) => ({ ...one, action }));
  go('sure', list.map((one) => one.root));
  once(async (here) => {
    const found = await confirmed(ready);
    if (!here()) return;
    ready = found;
    show('sure');
  });
}

/** What the person says yes to is asked for again, and runs only if it is still what they see. */
const send = () => once(async (here) => {
  const [seen, before] = [({ command, text, open: there, why, tasks }) => JSON.stringify([command, text, there, why, tasks]), ready.filter((one) => !one.why)];
  const now = await confirmed(before);
  if (!here()) return null;
  if (others[before[0]?.action]?.needs?.(before)) return show('sure');
  const codes = now.map((one) => one.code);
  ready = now;
  const changed = now.filter((one, at) => seen(one) !== seen(before[at]));
  if (changed.length) news = { changed };
  else {
    keep(codes);
    now.forEach(({ code, action, root, command, seen, given }) => sent.set(code, { id: code, action, project: root, command,
      copy: given.copy && { path: given.copy, branch: seen.branch }, state: 'waiting', sent: Math.floor(Date.now() / 1000), fresh: true }));
    const { why } = await page.tell('/act', { codes });
    const may = !why || why === 'silent'; // without an answer, it may have arrived
    if (may && here()) {
      [went, news] = [codes, null];
      return follow(now);
    }
    for (const code of codes) if (!may || why && (await fate(code)).why === 'gone') sent.delete(code);
    if (!here()) return page.ask();
    news = why;
  }
  return show('sure');
});

/** Shows how it goes until all ends, and then how the projects are, whatever each command said. `began`: it was just sent. */
async function follow(began) {
  const [mine, checks] = [went, new Map()];
  const same = mine.map(known).every(plans) && recall(mine);
  const gone = () => mine !== went || step !== 'went'; // the person left
  cut = null;
  mine.forEach((code) => forget(known(code).project));
  show('went');
  for (;;) {
    for (const code of mine) {
      if (!ends.has(code) || live(ends.get(code))) {
        const { said, why } = await fate(code);
        if (said) ends.set(code, said);
        else if (why === 'gone') ends.set(code, { ...ends.get(code), ...known(code), state: 'lost' });
        if (gone()) return;
        cut = said || why === 'gone' ? null : why === 'refused' ? why : 'silent';
        if (cut) break;
      }
      const one = ends.get(code);
      if (!live(one) && (!good(one) || decides(one)) && !checks.has(code)) checks.set(code, decides(one) ? check(one) : look([one.project]));
    }
    if (gone()) return;
    page.draw();
    if (mine.every((code) => ends.has(code) && !live(ends.get(code)))) break;
    await new Promise((done) => { setTimeout(done, cut ? AWAY : PAUSE); });
  }
  await Promise.all(checks.values());
  const all = mine.map((code) => ends.get(code));
  const chosen = all.length === 1 && ['take', 'keep'].includes(all[0].action) && good(all[0]);
  const which = [...new Set(all.filter((one) => !decides(one) && (chosen || plans(one) || !good(one))).map((one) => one.project))];
  await look(which);
  page.ask();
  if (gone()) return;
  if (began && all.length === 1 && good(all[0]) && others[all[0].action]?.then) others[all[0].action].then(all[0], began[0].given);
  else if (chosen || same) go('look', which.every((root) => roots.includes(root)) ? roots : which, chosen ? all[0] : all.every(good) ? 'planned' : null);
  else {
    all.forEach((one) => attend(one, () => !gone()));
    page.draw();
  }
}

/* What it draws */

const main = (act, ...said) => pill(act, { class: 'pill main', 'aria-disabled': sending || (step === 'sure' && waits()) || null }, said);

const titled = (one, which) => others[one.action]?.title?.(which) || `${nameless(kindOf(one))}: ${(ofFeature(one) && about(one)) || listed(which)}`;

function card(root) {
  const runs = doing(root);
  if (runs) ran.add(root);
  else if (ran.delete(root)) { // what was read meanwhile counts no more
    forget(root);
    look([root]);
  }
  const [seen, owed] = [looks.get(root), left([...ends.values()].filter((one) => one.project === root))];
  const acts = touched(seen);
  const more = owed.filter((one) => !news?.result?.notes?.includes(one) && !(acts ? seen.notes?.includes(one) : roots.length === 1 && !changing() && below(one, seen?.different)));
  const failed = seen?.plan === null && [...ends.values()].findLast((one) => one.action === kinds()[1] && one.project === root);
  return el('section.part', { 'data-key': root }, (roots.length > 1 || twin(root)) && el('h3', named(root)),
    going(runs),
    !seen ? by('live.reading') : [!runs && opened(seen.open),
      seen.why ? [remark('warn', because(seen.why)), seen.said && el('p', seen.said), seen.command && typed(seen.command), needing(seen.modules)]
        : acts ? [gist(seen), seen.plan === null && remark('ask', say('act.partial', { clis: seen.clis.join(', ') }))] : remark(more.length ? 'dots' : 'check', say(changing() ? 'act.same' : 'act.current')),
      more.length > 0 && [p('act.owed'), noted(more)],
      failed && failed.state !== 'pass' && ending(failed)]);
}

function ending(one, moment) {
  const { id, action, state, why, project, output, command, since: began } = one;
  const [fine, over] = [good(one), !live(one)];
  const [seen, mute] = [looks.get(project), cut && !over];
  const [ours, now] = [decides(one), over && !decides(one) && !plans(one) && !['refused', 'pass'].includes(state) && !lasting().some((other) => other.project === project && other.since > began) && (seen ? truth(one, seen) : 'checking')];
  return el('section.part', { 'data-key': id }, el('h3', others[action]?.label?.(sent.get(id)?.copy || one.result) || named(project)),
    el('p.strong', icon(mute ? 'unknown' : !over ? 'work' : well(one) ? 'check' : 'warn', mute ? null : state === 'running' ? 'turning' : well(one) ? 'good' : null), el('span', nameless(action), ': ',
      mute ? say(one.pid ? 'act.off.running' : 'act.off.waiting') : how(one),
      !mute && state === 'running' && began && [' ', ticking(began, Date.now() / 1000)])),
    over && why && el('p', because(why, action)), why === 'large' && typed(command.replace(/ --json$/, '')), state === 'refused' && opened(seen?.open),
    ours ? over && settled(one, moment) : state === 'pass' && !plans(one) && outcome(one), now && p(`act.now.${now}`),
    now && action === 'undo' && output?.includes('--overwrite-edits') && [p('act.overwrite'), typed(`${command} --overwrite-edits`)],
    output && state !== 'pass' && !(others[action]?.label && one.result) && [by('act.output'), pre(output)],
    command && fold('command', say('act.whole'), typed(command)),
    over && step === 'went' && (ours ? onward(one) : el('div.chips', pill('act-project', { 'data-root': project, 'data-id': plans(one) ? id : null }, say(now === 'half' ? 'act.repair' : 'act.see')))));
}

/** The title, what is below it and the buttons of each step. add.js has one more. */
export const steps = {
  pick: () => [say('act.several'), [p('act.pick.why'), choosing('act-choose', theirs().filter((one) => one.framework && !['origin', 'ahead'].includes(one.framework.state)).map((one) => ({ ...one, name: named(one.root) })), roots,
    pill('act-behind', {}, say('act.behind', { n: behind(theirs()).length })), ({ framework }) => say(`framework.${framework.state}`))], roots.length > 0 && main('act-look', say('act.look'), ` (${roots.length})`)],
  look(now) {
    const [all, part] = [able(true).length, able(false).length];
    return [say(changing() ? 'act.modules' : 'act.title', { name: listed(roots) }), [el('p.heard', { role: 'status' }, say(roots.every((root) => looks.has(root)) ? `act.read${changing() ? '.modules' : ''}` : 'live.reading', { n: all + part, all: roots.length })), chooser(), news === 'planned' && el('div', { role: 'status' }, remark('check', say('act.planned'))), news?.id && ending(news, now), roots.map(card), roots.length === 1 && !changing() && rest(roots[0], looks.get(roots[0]), { file, later: touched(looks.get(roots[0])), runs: doing(roots[0]) }, now)],
      [went.length > 1 && pill('act-all', {}, say('act.changes')), pill('act-look', {}, say('act.again')), all > 0 && (part ? pill('act-update', {}, nameless(kinds()[0], all), '…') : main('act-update', nameless(kinds()[0], all), '…')),
        part > 0 && main('act-plan', nameless('plan', part), '…')]];
  },
  sure(now) {
    const [kind, all] = [kindOf(ready[0]), ready.filter((one) => one.command)];
    const sure = all.length;
    const needs = others[kind]?.needs?.(all);
    return [titled(ready[0], ready.map((one) => one.root)), [news && el('div.asked', { role: 'status' }, because(news.changed ? 'again' : news),
      ready.length > 1 && news.changed?.map(({ root }) => el('p', named(root)))), sure > 0 && others[kind]?.first?.(), applies({ action: kind }) && meant(all.map((one) => one.seen.modules)), ready.map((one) => certain(one, named(one.root), looks.get(one.root)?.open, now))],
      [needs && el('p', { role: 'status' }, needs), pill(!decides(ready[0]) ? 'act-look' : ofFeature(ready[0]) || others[kind] ? others[kind]?.back || 'act-close' : 'act-tip-look', {}, say(sure ? 'act.no' : 'act.again')),
        sure > 0 && (needs ? pill('act-send', { disabled: true, 'aria-disabled': true }, nameless(kind, sure)) : main('act-send', nameless(kind, sure)))]];
  },
  tips: (now) => tipping(roots, main, now),
  went(now) {
    const list = went.map((id) => ends.get(id) || known(id));
    const [over, all] = [list.filter((one) => !live(one)).length, list.length];
    const title = cut ? say('act.off', { over, all }) : over < all ? say('act.going', { over, all }) : tally(list, { good: list.filter(good).length, all }) || say('act.over', { good: list.filter(good).length, all });
    return [all === 1 ? verdict(listed([list[0].project]), list[0]) || titled(list[0], [list[0].project]) : title, [el('p.heard', { role: 'status' }, all === 1 && !cut ? how(list[0]) : title),
      cut ? el('div.asked', cut === 'silent' ? [p('stopped.why'), typed('./.agents/bootstrap.sh panel')] : el('p', because(cut)), p('act.off.then')) : over < all && by('act.leave'), list.map((one) => ending(one, now))]];
  },
};

/** What the sheet holds; nothing while it is closed. */
export function acting(now) {
  if (!step || !page.last()) return [];
  const [title, body, buttons] = steps[step](now);
  return [heading('act', 'act-close', title),
    el('div.act', { 'aria-busy': sending }, body), el('footer', buttons)];
}

/* Where it starts */

/** What was asked for since the panel opened, also from another tab. */
export function button() {
  const going = lasting().filter(live).length;
  const name = going ? count('act.running.many', going) : say('act.changes');
  return lasting().length > 0 && press('act-all', { class: 'tray', 'aria-label': name }, icon(going ? 'work' : 'task', going && 'turning'), el('span', name));
}

/** The button of a project: in its row, when there is something to update, and always `inside` it. */
export function offer({ root, name, framework }, inside) {
  const runs = doing(root);
  if (runs) return pill('act-all', {}, icon('work', 'turning'), nameless(runs.action));
  if (!framework || framework.state === 'origin' || framework.state !== 'behind' && !inside) return null;
  const words = framework.state === 'behind' ? `${nameless('update')}…` : say('act.see');
  return pill('act-project', { 'data-root': root, 'aria-label': [words, name, twin(root, name)].filter(Boolean).join(' ') }, words);
}

const behind = (projects) => projects.filter((one) => one.framework?.state === 'behind').map((one) => one.root);
/** The button of several, where there are several to update. */
export function several(projects, first) {
  const all = [first, behind(projects).length > 1 && pill('act-pick', {}, say('act.several'), '…'), projects.filter((one) => one.checks === false).length > 1 && pill('act-tips', {}, say('tip.several'), '…')];
  return all.some(Boolean) && el('div.several', all);
}
/** The button of the last commit of a project, inside it. */
export const tip = (project) => !doing(project.root) && tipped(project, twin(project.root, project.name));

export const acts = {
  ...pressed({ chosen: () => roots, choose: (root) => acts['act-choose']({ root }), decide, open: (which) => go('tips', which) }),
  'act-pick'() {
    roots = [];
    show('pick');
  },
  'act-behind'() { roots = behind(theirs()); },
  'act-none'() { roots = []; },
  'act-choose': ({ root }) => { roots = roots.includes(root) ? roots.filter((one) => one !== root) : [...roots, root]; },
  'act-look': () => open(roots),
  'act-project': ({ root, id }) => recall([id]) && open([root]),
  'act-module'({ id }) {
    turn(id);
    [news, sending, visit] = [null, false, {}];
    roots.forEach(forget);
    look();
  },
  'act-plan': () => prepare(kinds()[1], able(false), given),
  'act-update': () => prepare(kinds()[0], able(true), (seen) => ({ ...given(seen), plan: seen.plan })),
  'act-undo': ({ root }) => prepare('undo', [root], ({ last }) => ({ update: last.id, through: last.through })),
  'act-take': ({ path }) => prepare('take', roots, ({ release }) => ({ release, file: path, current: file.said.current })),
  'act-keep': ({ path }) => prepare('keep', roots, () => ({ file: path })),
  'act-send': () => counts() && send(),
  async 'act-file'({ path }) {
    const mine = file?.path === path ? null : { path };
    file = mine;
    if (!mine) return;
    Object.assign(mine, await page.tell(way('/difference', roots[0], { file: path })));
    page.draw();
  },
  'act-all'() {
    went = lasting().map((one) => one.id).reverse();
    follow();
  },
  'act-close': () => sheet().close(),
};

/** Joins the sheet to the page: `tell` asks the server and gives what it said, or why not. */
export function connect(what) {
  join(what);
  listen();
  sheet().addEventListener('close', () => { // with Escape too; what runs goes on
    const there = home();
    begin();
    [step, news, file, sending, visit] = [null, null, null, false, {}];
    still();
    page.draw();
    if (adrift()) ((there && seek(there)) || seek('#view .title') || seek('[data-do^=act-]'))?.focus();
  });
}
