// The chain of a feature, in the view Line: its steps, the waits between them, and what comes next. The answers of `/chain` stay here.
import { way } from './act-known.js';
import { paths, pill } from './act-parts.js';
import { decide } from './act.js';
import { copier } from './add.js';
import { dotted, el, facts, fold, happened, icon, its, press, rich, sight, ticking } from './draw.js';
import { page, waiting } from './play.js';
import { arc, bare } from './task.js';
import { TEXT } from './text-chain.js';
import { clock, count, dateOf, learn, length, momentOf, say, timeOf } from './text.js';

learn(TEXT);

const LOOKS = { spec: ['feature', 'doc'], approval: ['feature', 'person'], phase: ['feature', 'build'], review: ['amendment', 'eye'], fix: ['fix', 'fix'], verify: ['feature', 'shield'], main: ['good', 'branch'] };
const WAITS = { person: 'person', turn: 'gauge', nobody: 'moon' };
const FEW = 5; // branches, without asking for more
const LONGEST = 8 * 3600; // seconds: a longer wait is drawn as this one

const chains = new Map(); // project and feature -> { said, mark }
const asked = new Set();
let step = null; // the one that is open beside
let arrived = false; // from another view, and not drawn yet
let going = false;
export let turn = 0; // another when some chain is

const idOf = (root, key) => `${root}\n${key}`;
const chainOf = (root, key) => chains.get(idOf(root, key))?.said;
const open = ({ status }) => ['spec_ready', 'in_progress', 'blocked'].includes(status);

/** Asks for the chain of a feature, only when something of `/data` that can change it did. */
async function bring(project, item) {
  const { root, past, branches, worktrees, verifications, overview } = project;
  const [id, mark] = [idOf(root, item.key), JSON.stringify([past, item, branches, worktrees?.map((one) => one.head), verifications, overview?.working])];
  const had = chains.get(id);
  if (had?.mark === mark || asked.has(id)) return;
  asked.add(id);
  const said = await page.get(way('/chain', root, { feature: item.key }));
  asked.delete(id);
  chains.set(id, said ? { said, mark } : { said: had?.said, mark: null }); // one that failed is asked for again
  if (said && said.digest === had?.said?.digest) return;
  turn += 1;
  page.draw();
}
/** That of `first`, and those of the features under way, one at a time. Nobody waits for them. */
export async function follow(projects, first) {
  if (first) bring(...first);
  if (going) return;
  going = true;
  for (const project of projects) for (const item of project.features.filter(open)) await bring(project, item);
  going = false;
}

/** The branches that are of a feature by its chain: name -> its key. */
export const held = ({ root, features }) => new Map(features.flatMap(({ key }) => (chainOf(root, key)?.branches || []).map((name) => [name, key])));
/** The features in progress whose phases have a piece: [feature, those phases]. */
export const changing = ({ root, features }, piece) => features.filter(({ status }) => status === 'in_progress')
  .map((one) => [one, (chainOf(root, one.key)?.steps || []).filter(({ pieces }) => pieces.some(({ id }) => id === piece))]).filter(([, some]) => some.length);
const every = (steps = []) => steps.flatMap((one) => [one, ...(one.inside || [])]);
export const stepOf = (root, key, id) => every(chainOf(root, key)?.steps).find((one) => one.id === id);

/** The steps as they were at a moment, or as they are when `at` is null. What no record tells of then is not known. */
export function stepsAt(steps, at) {
  if (at === null) return steps;
  const some = (which, when) => steps.some((one) => which(one.column) && [one.from, one.to].some((time) => time !== null && when(time)));
  const then = (one) => {
    const { from, to, state, column } = one;
    const inside = one.inside?.map(then);
    const all = new Set(inside?.map((each) => each.state));
    const ended = to === null ? some((its) => its > column, (time) => time <= at) : to <= at;
    if (state === 'todo' || ended) return one;
    const is = all.size ? (all.size === 1 ? [...all][0] : 'now') : from > at || some((its) => its < column, (time) => time > at) ? 'todo' : from === null ? 'unknown' : to !== null || state === 'now' ? 'now' : state === 'failed' ? state : 'unknown';
    return { ...one, inside, state: is, to: null, ...(is === 'todo' && { from: null, source: null }), tasks: null, agents: null, checks: null, failed: [] };
  };
  return steps.map(then);
}
/** The waits that had begun, each one with its beginning. Without `seconds`, one goes on. */
function waitsAt({ steps, waits }, at) {
  return waits.map((one) => ({ ...one, from: steps.find(({ id }) => id === one.after)?.to ?? null })).filter(({ from }) => at === null || (from !== null && from < at))
    .map((one) => (at === null ? one : { ...one, seconds: Math.min(one.seconds ?? Infinity, at - one.from) }));
}
/** Seconds of work, of wait and of what no record explains, as `sums` of rs/chain: what was at the same time counts once, and as work before as
 * a wait. What goes on counts up to the moment, or to now, which the server does not know. */
export function sums(said, at, now) {
  const moment = at ?? now;
  const steps = stepsAt(said.steps, at).flatMap((one) => one.inside || one).map((one) => [one.kind === 'approval', one.from ?? one.to, one.to ?? (goes(one) ? moment : one.from)]);
  const spans = [...steps, ...waitsAt(said, at).map(({ from, seconds }) => [true, from, from + (seconds ?? moment - from)])].filter(([, from]) => from !== null);
  const found = [0, 0, 0];
  spans[0] && [...new Set(spans.flatMap(([, ...times]) => times))].sort((one, other) => one - other).reduce((from, to) => {
    const during = spans.filter(([, begun, ended]) => begun <= from && to <= ended).map(([wait]) => Number(wait));
    found[Math.min(2, ...during)] += to - from;
    return to;
  });
  return found;
}

const numbered = ({ kind, n, inside }) => (kind === 'phase' && !inside ? say('chain.phase', { n }) : null);
const nameOf = ({ kind, n, inside, title }) => (inside ? count(`chain.${kind}.all`, inside.length) : (kind === 'phase' && bare(title)) || say(`chain.${kind}`, { n: n ?? '' }));
export const titled = (one) => dotted(numbered(one), nameOf(one));
export const stateOf = ({ state }) => say({ failed: 'verification.fail', unknown: 'source.null' }[state] || `duty.${state}`);
const goes = ({ state, to }) => to === null && ['now', 'failed'].includes(state);
const known = ({ state, source }) => (state === 'todo' ? null : source || 'null');
/** How long it took or, as a clock that runs, how long it goes on. */
function took(one, now, at) {
  const { kind, from, to } = one;
  if (from === null || kind === 'main' || (to === null && !goes(one))) return null;
  return to !== null || at !== null ? length((to ?? at) - from) : ticking(from, now);
}
const counted = ({ tasks }) => tasks && say('tasks', { done: tasks[0], all: tasks[1] });

function drawn(one, now, at) {
  const { kind, state, tasks, pieces } = one;
  const [[look, mark], time, when, phase] = [LOOKS[kind], took(one, now, at), one.from ?? one.to, kind === 'phase'];
  const words = dotted(titled(one), stateOf(one), when !== null && momentOf(when), one.to !== null && time, known(one) && say(`source.${known(one)}`), counted(one));
  const small = kind === 'approval' ? state === 'now' && say('waiting.title') : time || (known(one) === 'null' ? say('source.null') : phase && stateOf(one));
  return press('chain-step', { class: `step ${phase ? 'made' : 'node'} ${look} is-${state} by-${known(one) || ''}`, 'data-id': one.id, 'aria-pressed': step === one.id, 'aria-label': words },
    el('span.disc', phase && arc(tasks?.[1] ? tasks[0] / tasks[1] : Number(state === 'done'), 0), phase && !one.inside && state !== 'done' ? el('b', one.n) : icon(state === 'failed' ? 'cross' : phase && state === 'done' ? 'check' : mark)),
    el('span.named', el('b', nameOf(one)), el('small', small, phase && tasks && state !== 'done' && ` · ${tasks.join('/')}`)),
    phase ? el('span.foot', pieces.length > 0 && el('small', icon('feature'), dotted(pieces[0].name, pieces.length > 1 && `+${pieces.length - 1}`)),
      one.agents > 0 && el('small', icon('team'), one.agents), one.checks === 'pass' ? icon('shield', 'good') : one.checks === 'failed' && icon('cross', 'bad'))
      : when !== null && el('small.when', (at ?? now) - when < 43200 ? timeOf(when) : dateOf(when)));
}

function legs(steps, waits, now, at) {
  const long = ({ seconds, from }) => seconds ?? now - from;
  const most = Math.min(LONGEST, Math.max(60, ...waits.map(long)));
  const leg = (key, look, kind, ...inside) => el('div', { class: `leg ${kind}`, 'data-key': key, 'data-fly': key, look }, inside);
  let before = []; // the waits go with the step that comes after them, also to another row
  const hop = (key, ...inside) => el('li.hop', { 'data-key': `hop ${key}` }, before, inside);
  const all = Object.values(Object.groupBy(steps, ({ column }) => column)).map((some) => {
    const made = hop(some[0].id, leg(some[0].id, { '--n': some.length }, `${some[0].kind === 'phase' ? 'phases' : 'one'}${some.length > 1 ? ' many' : ''}${some.every(({ state }) => state === 'done') ? ' gone' : ''}`, el('div.lanes', some.map((one) => drawn(one, now, at)))));
    before = waits.filter(({ after }) => some.some(({ id }) => id === after)).map((one, index) => leg(`wait ${one.after} ${index}`, { '--x': Math.min(1, long(one) / most) }, 'wait', one.for && icon(WAITS[one.for]),
      el('span', el('span.heard', say('chain.wait'), ' '), one.seconds === null && one.from ? ticking(one.from, now) : length(long(one)), one.for && el('small', say(`chain.for.${one.for}`)))));
    return made;
  });
  return [all, before.length > 0 && hop('last')];
}

export function next({ next: { do: what, who, command }, steps }, project, item) {
  const phases = steps.filter(({ kind }) => kind === 'phase');
  const at = phases.filter(({ state }) => state === 'now');
  const which = at.length ? at : phases.filter(({ state }) => state === 'todo').slice(0, 1);
  const given = { class: 'pill main', ...its(project.root, item.key) };
  const act = what === 'approve' && item.spec ? press('spec', given, say('waiting.approval'), '…') : what === 'start' && press('chain-start', given, say('act.name.start'), '…');
  return el('section', { class: `onward ${who}`, 'aria-label': say('chain.next') }, el('span.disc', icon(who === 'person' ? 'person' : 'build')),
    el('div', el('small', say('chain.next')), el('h3', what === 'build' && which.length ? count('chain.do.phases', which.length, { which: which.map(({ n }) => n).join(', ') }) : say(`chain.do.${what}`)),
      el('p', say(`chain.who.${who}`))),
    el('div.how-to', act || [el('small', say(command.startsWith('/') ? 'chain.paste' : 'chain.type', { name: project.name })), el('code', command), copier(command)]));
}

/** The feature that is open, where the stations were. `time` is that of the view. */
export function chain({ id, project, item, title }, time, now) {
  const [{ said, mark } = {}, { at }] = [chains.get(idOf(project.root, item.key)), time];
  const top = (...more) => el('header', { 'data-key': id, 'data-fly': id }, time.back('chain.back'), el('h2', { tabindex: -1 }, title), el('p.quiet', dotted(title !== item.key && item.key, project.name, at !== null && say('chain.then'))), more);
  if (!said) return el('section.opened', top(), el('p.quiet', mark === null ? say('chain.failed') : waiting()));
  const [steps, waits, shares] = [stepsAt(said.steps, at), waitsAt(said, at), Object.entries(sums(said, at, now)).filter(([, one]) => one > 0)];
  if (arrived) sight(step ? '.aside h2' : '.opened h2', true);
  arrived = false;
  const key = (kind, words) => el('li', el('i', { class: `key ${kind}` }), say(words));
  const by = (source) => steps.some((one) => known(one) === source);
  return el('section.opened', { 'aria-label': say('chain') },
    top(shares.length > 0 && el('div.sum', el('p', rich(shares.map(([kind, one]) => say(`chain.sum.${kind}`, { n: length(one) })).join(' · '))), el('div.shares', shares.map(([kind, one]) => el('i', { class: `share-${kind}`, look: { '--x': one } })))), page.talk?.(its(project.root, item.key))),
    at === null && said.next && next(said, project, item), el('ol.chain', legs(steps, waits, now, at)),
    el('ul.legend', by('deduced') && key('by-deduced', 'source.deduced'), by('null') && key('by-null', 'source.null')));
}

const reads = (item, given) => item.spec && el('p', pill('spec', given, icon('doc'), say('chain.spec.see')));

function near(one, item, given, now, at, up) {
  const { kind, state, agents, pieces, inside, from, to } = one;
  const absent = say('source.null');
  const [begun, phase] = [state !== 'todo', kind === 'phase' && !inside];
  const rows = { end: stateOf(one), start: begun && (from === null ? absent : momentOf(from)), over: begun && from !== to && (to === null ? state === 'done' && absent : momentOf(to)), length: took(one, now, at), source: known(one) && say(`source.${known(one)}`),
    failed: one.failed.join(', '), ...(phase && { list: counted(one), checks: one.checks ? say(`chain.checks.${one.checks}`) : state === 'done' && absent,
      built: begun && (!agents ? absent : from === null ? count('chain.agents', agents) : press('agents-of', { ...given, 'data-id': one.id, 'data-from': from }, count('chain.agents', agents))),
      touches: pieces.map(({ name }) => name).join(', ') || absent }) };
  return [pill('chain-step', { class: 'back', 'data-id': one.id, 'data-up': up }, icon('back'), say('chain.up')), el('h2', { tabindex: -1 }, titled(one)),
    inside && el('ol.feed', inside.map((each) => happened(each.id, icon(LOOKS[each.kind][1]), press('chain-step', { 'data-id': each.id }, titled(each)), stateOf(each)))),
    facts(Object.entries(rows).map(([name, value]) => [say(name === 'list' ? 'duty.list' : `fact.${name}`), value]), '.tight'),
    pieces.length > 0 && el('p', pill('map-light', { ...given, 'data-id': one.id }, icon('panel'), say('chain.map'))), page.talk?.(given, { 'data-step': one.id, 'data-what': titled(one) }), ['spec', 'approval'].includes(kind) && reads(item, given)];
}

/** The step that is open or, without one, what no step says: its branches, and `also`, what else happened. */
export function beside({ project, item }, { at }, now, also) {
  const said = chainOf(project.root, item.key);
  const given = its(project.root, item.key);
  const all = stepsAt(said?.steps || [], at);
  const one = every(all).find(({ id }) => id === step);
  if (one) return near(one, item, given, now, at, all.find(({ inside }) => inside?.includes(one))?.id);
  const branches = said?.branches.toSorted((a, b) => a.localeCompare(b, 'en', { numeric: true })) || [];
  return [said && el('p', say('chain.how')), reads(item, given), branches.length > 0 && at === null && [el('h3', say('chain.branches')), paths(branches.slice(0, FEW)), branches.length > FEW && fold('branches', say('more', { n: branches.length - FEW }), paths(branches.slice(FEW)))], also];
}

export const choose = (id = null) => { step = id; };
export const arrive = () => { arrived = true; };
export const acts = {
  'chain-step'({ id, up }) {
    step = step === id ? up || null : id;
    sight(step ? '.aside h2' : `.chain [data-id="${CSS.escape(id)}"]`);
  },
  'chain-start': ({ root, feature }) => decide('start', [{ root, given: { feature } }]),
};
