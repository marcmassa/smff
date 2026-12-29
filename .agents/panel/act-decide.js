// The pieces of the sheet of act.js for what a person decides: approving a spec, starting its feature, and verifying the last commit of a project.
import { back } from './act-modules.js';
import { doing, going, listed, nameOf, others, page, way } from './act-known.js';
import { applies, because, by, chips, choosing, gist, good, how as usual, nameless, opened, p, pill, plain, pre, typed, warn, well as fine, whole, WROTE } from './act-parts.js';
import { el, fold, remark } from './draw.js';
import { count, dayOf, say, since } from './text.js';

const FEATURE = ['approve', 'start'];
const COMMIT = ['verify', 'verify-again'];
export const PARTS = ['requirements', 'design']; // what a person reads to its end before they approve

const facts = new Map(); // code -> how what it was about is, as the server gave it once it ended
let several = false; // whether the projects to verify are chosen in the sheet
const tips = new Map(); // folder -> the last commit of its main line, or `why` it is not known

export const ofFeature = ({ action }) => FEATURE.includes(action);
export const decides = (one) => Boolean(others[one.action]) || ofFeature(one) || COMMIT.includes(one.action);
/** The title of the feature that it is about. */
export function about({ root, project = root, given, feature = given?.feature }) {
  const item = feature && page.last()?.projects.find((one) => one.root === project)?.features?.find((one) => one.key === feature);
  return feature && plain(item?.title || feature);
}

/** Whether it was done: `recorded` is what the server read in the list of the project after the command, whatever that said. One of a tree of
 * verification queues nothing. */
const did = ({ action, output, recorded }) => (ofFeature({ action }) ? Boolean(recorded) : action !== 'verify' || Boolean(output?.includes('[QUEUED]')));
/** The result that a commit has since it was asked for: `pass`, `fail` or undefined. */
const fresh = (one, { commit, state, result } = facts.get(one.id) || {}) => (COMMIT.includes(one.action) && good(one) && !state && one.command?.includes(commit) && result?.at >= Math.floor(one.since) ? result.result : undefined);
export const well = (one) => fine(one) && (!decides(one) || did(one)) && one.recorded !== 'tasks' && fresh(one) !== 'fail';
const hooked = ({ action, result, recorded }) => action === 'start' && result?.hook_failed === true && recorded === true;
/** The title of a verification that has its result. */
export const verdict = (name, one, result = fresh(one)) => result && `${say('tip.title', { name })}: ${say(`act.how.${result}`)}`;
export function how(one) {
  if (others[one.action] && good(one)) return others[one.action].how(one);
  if (hooked(one)) return say('act.how.hook');
  if (fresh(one)) return say(`act.how.${fresh(one)}`);
  if (one.recorded === false && good(one)) return say('act.how.unrecorded');
  return decides(one) && good(one) ? say(did(one) ? `act.how.${one.action}` : 'act.how.silent') : usual(one);
}

/** Asks how what an action was about is now. */
export async function check(one, soon = true) {
  if (others[one.action]) return;
  const spec = (root, key) => page.tell(way('/spec', root, { feature: key }));
  const { said, why } = await (ofFeature(one) ? spec(one.project, one.feature) : last(one.project));
  if (soon && good(one) && said?.state === 'left') said.state = 'queued'; // it was just asked for: who attends to it may not have begun
  if (COMMIT.includes(one.action) && said?.result?.at >= Math.floor(one.since)) said.state = null; // its result is there before its command ends
  facts.set(one.id, said?.decision || said || { why });
}

const SOON = 3; // readings
/** Goes on reading how a commit is until its verification ends, while the person has it before them. */
export async function attend(one, still) {
  if (!COMMIT.includes(one.action)) return;
  for (let turn = 0; facts.get(one.id)?.state; turn += 1) {
    if (turn) page.draw();
    await new Promise((done) => { setTimeout(done, 2000); });
    if (!still()) return;
    await check(one, turn < SOON);
  }
  page.draw();
}

const last = (root) => page.tell(way('/tip', root));

async function read(roots) {
  await Promise.all(roots.map(async (root) => {
    const { said, why } = await last(root);
    tips.set(root, said || { why });
    page.draw();
  }));
}

const commits = (roots) => roots.map((root) => ({ root, seen: tips.get(root), given: { commit: tips.get(root).commit } }));
/** The projects whose last commit has no result, nor anybody at it. */
const able = (roots) => roots.filter((root) => {
  const { commit, result, state } = tips.get(root) || {};
  return commit && !result && (!state || state === 'left');
});

const short = (commit) => commit.slice(0, 12);
const named = ({ commit, text, at }, now) => [el('p.strong', el('span', text)), by('tip.commit', { id: short(commit), when: since(at, now) })];

/** What is known of the last commit of a project. */
function fate({ result, state }, now) {
  return [state && remark(state === 'left' ? 'warn' : 'work', say(`tip.${state}`)),
    result && [remark(result.result === 'pass' ? 'check' : 'cross', say(`tip.${result.result === 'pass' ? 'pass' : 'fail'}`, { when: since(result.at, now) })),
      result.log && fold('log', say('tip.log'), typed(result.log))],
    !state && !result && remark('dots', say('tip.none'))];
}

/** The sheet where the person sees the last commit of one project, or chooses several: its title, its body and its buttons. */
export function tipping(roots, main, now) {
  const all = page.last().projects.filter((one) => typeof one.checks === 'boolean');
  const free = able(roots).filter((root) => !doing(root));
  const { state, result } = tips.get(roots[0]) || {};
  return [several ? say('tip.several') : verdict(listed(roots), null, (!state && result?.result) || null) || say('tip.title', { name: listed(roots) }), [several && [p('tip.pick'),
    choosing('act-tip-choose', all, roots, pill('act-tip-without', {}, say('tip.without', { n: all.filter((one) => !one.checks).length })), ({ checks }) => say(checks ? 'tip.has' : 'tip.has.not'))],
  roots.map((root) => {
    const [tip, runs] = [tips.get(root), doing(root)];
    return el('section.part', { 'data-key': root }, several && el('h3', nameOf(root)), going(runs),
      !tip ? by('live.reading') : tip.why ? [remark('warn', because(tip.why)), tip.said && el('p', tip.said)] : [named(tip, now), fate(tip, now),
        tip.result && !tip.state && !runs && chips(pill('act-verify-again', { 'data-root': root }, nameless('verify-again'), '…'))]);
  })], [pill('act-tip-look', {}, say('act.again')), free.length > 0 && main('act-verify', nameless('verify', free.length), '…')]];
}

/** What is pressed in that sheet and on the way to it. `chosen` gives its projects, and `open` shows it for some. */
export function pressed({ chosen, choose, open, decide }) {
  const show = (which, more) => {
    several = more;
    which.forEach((root) => tips.delete(root));
    open(which);
    read(which);
  };
  return { 'act-tip': ({ root }) => show([root], false), 'act-tips': () => show([], true), 'act-tip-look': () => show(chosen(), several),
    'act-tip-without': () => show(page.last().projects.filter((one) => one.checks === false).map((one) => one.root), true),
    'act-tip-choose'({ root }) {
      choose(root);
      if (!tips.has(root)) read([root]);
    },
    'act-verify': () => decide('verify', commits(able(chosen()).filter((root) => !doing(root)))), 'act-verify-again': ({ root }) => decide('verify-again', commits([root])) };
}

/** The button of the last commit of a project; `twin` is its folder, when its name can be taken for another. */
export function tipped({ root, name, checks }, twin) {
  const words = say(checks ? 'tip.see' : 'tip.ask');
  return typeof checks === 'boolean' && pill('act-tip', { 'data-root': root, 'aria-label': [words, name, twin].filter(Boolean).join(' ') }, words, !checks && '…');
}

/** What a confirmation says besides its command. */
export function confirming({ action, given, seen }, now) {
  if (action === 'start') return null;
  if (action !== 'approve') return named(seen, now);
  const said = JSON.parse(given.answers);
  return [el('p.strong', el('span', say('decide.signs', { name: plain(given.reviewer), day: dayOf(now) }))),
    seen.questions.length > 0 && [p('decide.said'), el('ul.answers', seen.questions.map(({ id, proposed }) =>
      el('li', el('b', id), ' ', said[id] === true ? say('decide.as', { text: proposed }) : plain(said[id]))))]];
}

/** What a person says yes or no to. */
export function certain(one, name, opens, now) {
  const { root, action, given, seen, why, command, open: there, runs, minutes } = one;
  if (!why && !command) return by('live.reading');
  return el('section.part', { 'data-key': root }, el('h3', name), why ? [remark('stop', because(why, action)), opened(opens)] : [
    others[action] ? [others[action].sure(one), others[action].confirming(one)] : p(`act.sure.${action}`), action === 'modules' && p('act.sure.update'), !others[action] && decides(one) && confirming(one, now), given.file && el('p', el('code', seen.different.find(({ path }) => path === given.file)?.shown)), applies({ action }) && gist(seen),
    action === 'undo' && back(seen.last.modules), action === 'undo' && WROTE.map((key) => whole(key, seen.last[key])),
    runs && warn('act.runs'), opened(there),
    there?.some(({ what }) => what === 'tasks') && chips(pill('spec-see', { 'data-root': root, 'data-feature': given.feature, 'data-part': 'tasks' }, say('read.tasks'))), el('p.by', count('act.command', minutes)), typed(command)]);
}

/** How it is, for one that did not end well. */
function truth({ action }, seen) {
  if (!seen) return p('act.now.checking');
  if (action === 'approve' && seen.approval?.stands) return p('act.now.approved', { by: seen.approval.by });
  if (action === 'start' && seen.status === 'in_progress') return p('act.now.started');
  return p(FEATURE.includes(action) && seen.status === 'spec_ready' ? 'act.now.same' : 'act.now.unknown');
}

/** What the command said besides the last line, which is for the page. */
const words = (one, text = (one.result && did(one) ? (one.output || '').trimEnd().split('\n').slice(0, -1).join('\n') : one.output || '').trim()) => text && fold('said', say('act.output'), pre(text));

/** Whether the verification that was asked for broke off: nobody is at it, and it left no result. */
const ended = (one, { state, result }) => good(one) && did(one) && !state && !(result?.at >= Math.floor(one.since));

/** What is known once it ended. */
export function settled(one, now) {
  const { action, state, result, command } = one;
  const seen = facts.get(one.id);
  if (others[action]) return others[action].settled(one);
  if (hooked(one)) {
    return [seen?.hook && pre(seen.hook), warn('act.did.hook', { event: result.event }),
      command && typed(command.replace(/ workflow-transition (.*) --target=in_progress$/, (_, id) => ` workflow-recover ${id} --event=${result.event} --authorized-by=NAME --evidence-ref=WHERE`))];
  }
  const fact = !FEATURE.includes(action) && seen && (seen.why ? p('act.now.unknown') : [named(seen, now), fate(seen, now),
    ended(one, seen) && [warn('tip.nothing'), typed(seen.words[action])]]);
  if (state !== 'pass') return state !== 'refused' && (fact || truth(one, seen));
  if (ofFeature(one) && !did(one)) return [one.recorded === false && p('act.did.not'), truth(one, seen), words(one)];
  return [!did(one) ? p('act.silent') : FEATURE.includes(action) && p(`act.did.${action}`), one.recorded === 'tasks' && warn('act.did.tasks'), result?.hook_warning && warn('act.did.warned', { event: result.hook_warning }), fact,
    FEATURE.includes(action) && remark('branch', say('act.uncommitted')), words(one)];
}

/** Where to go from what ended. */
export const onward = (one) => chips(others[one.action] ? others[one.action].next(one) : ofFeature(one) ? one.feature && pill('spec-see', { 'data-root': one.project, 'data-feature': one.feature }, say('decide.see'))
  : pill('act-tip', { 'data-root': one.project }, say('act.see')));
/** The title of several verifications that ended: to ask for one is not to have it. */
export const over = (list, given) => (list.every((one) => fresh(one)) ? say('act.over', { ...given, good: list.filter(well).length })
  : list.every((one) => COMMIT.includes(one.action)) && say('act.over.verify', given));
