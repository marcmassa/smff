// The view Architecture, of one project: its map, how many of its features are in each stage, the modules of SMFF that it has, how each one is
// put, taken or completed, and who works, step by step, in five moments.
import { change } from './act.js';
import * as chain from './chain.js';
import { listed } from './act-known.js';
import { chips, pill } from './act-parts.js';
import { gives, whose } from './act-modules.js';
import * as carry from './carry.js';
import { chip, dotted, el, facts, fold, icon, its, press, remark, rich, table as grid } from './draw.js';
import * as map from './map.js';
import { busiest, near, nothing, problems } from './piece.js';
import { clockwork, page, waiting } from './play.js';
import { placed, STAGES, unplaced } from './projects.js';
import { count, has, say } from './text.js';

const ICONS = { factory: 'shield', insight: 'chart', fleet: 'fleet', panel: 'panel', measures: 'gauge', orders: 'task', create: 'plus' }; // any other has the one of a feature
// Who can take part: its icon and its place, from 0 to 100, along the work and across it.
const WHO = { person: ['person', 9, 50], writer: ['doc', 29, 17], builder: ['build', 29, 83], core: ['origin', 50, 50], reviewer: ['eye', 50, 17], insight: ['chart', 50, 83],
  factory: ['shield', 71, 17], checks: ['task', 71, 83], main: ['branch', 88, 50] };
// By whom each moment goes: a step from each one to the next.
const MOMENTS = { feature: 'person-writer-core-person-core', phase: 'core-builder-checks-builder-core', review: 'core-reviewer-builder-reviewer-core',
  merge: 'core-factory-checks-factory-main', fix: 'person-builder-checks-builder-factory-main' };
const stepsOf = (name) => MOMENTS[name].split('-').slice(1).map((to, index) => [MOMENTS[name].split('-')[index], to]);
const PAUSE = 2600;

let told = null; // the last answer of `/modules`
let all = []; // the projects that could be read, with their modules
let one = null; // the one that is shown
let lit = null; // a phase of a feature, while its pieces are: {root, feature, id}
let [moment, step, timer] = ['feature', 0, null];
const time = clockwork('modules', () => ({}));

function halt() {
  clearTimeout(timer);
  timer = null;
}
export function stop() {
  halt();
  carry.leave();
}
const pick = (id) => time.acts['modules-pick']({ id });
function play() {
  halt();
  if (step < stepsOf(moment).length - 1) timer = setTimeout(() => { step += 1; play(); page.draw(); }, PAUSE);
}
const ask = (kind, id) => change(kind, id, able(kind, id).map(({ root }) => root));
/** What a module that was carried does: one that no place takes says why, beside the list. */
function drop(kind, id) {
  if (kind) ask(kind, id);
  else if (time.picked !== id) pick(id);
  page.draw();
}
export const listen = () => carry.listen(drop);
export const acts = {
  'modules-update': ({ kind, id }) => change(null, null, able(kind, id).map(({ root }) => root)),
  'modules-change': ({ kind, id, all: every }) => (every ? change(kind, id, able(kind, id, all).map(({ root }) => root)) : ask(kind, id)),
  'modules-pick': time.acts['modules-pick'], // a module, `core` or a piece of the map
  'map-choose': ({ root }) => { time.picked = null; map.choose(root); },
  'map-open': ({ root, id }) => { time.picked = id ? map.idOf(id) : null; map.open(root); },
  /** From its chain: the pieces of a phase. */
  'map-light': ({ root, feature, id }) => { lit = { root, feature, id }; time.picked = 'phase'; map.open(root); },
  'modules-moment': ({ id }) => { halt(); [moment, step] = [id, 0]; },
  'modules-step': ({ id }) => { halt(); step = Number(id); },
  'modules-play': () => { if (timer) halt(); else { step = 0; play(); } },
};

export async function catalogue(data, now) {
  const shown = map.shown(data.projects.filter(({ overview }) => overview));
  const { root } = shown || {};
  if (shown?.moments) chain.follow([shown]);
  const [said] = await Promise.all([page.get('/modules'), root && map.ask(root, now)]);
  told = said || told;
}

const kb = (bytes) => say('kb', { n: Math.round(bytes / 1000) });
/** The size of a module; one that this installation lacks has none that is known here. */
const sized = ({ size }) => (size ? kb(size) : say('modules.unsized'));
const stateOf = (project, name) => { const [have, whole] = project.has?.[name] || [0, 1]; return have === whole ? 'whole' : have ? 'some' : 'none'; };
/** A project that cannot change from here: its plan says why. */
const closed = ({ framework, can }) => !can || Boolean(framework?.why) || ['ahead', 'no record'].includes(framework?.state);
const changeable = (project) => Boolean(project.has) && project.framework?.state !== 'origin';
/** Of some projects, where a module can be `put`, `take`n or completed by an update (`part`), and those that are `stuck`. */
const able = (kind, name, which = [one]) => which.filter(changeable).filter((project) => (kind === 'stuck' ? closed(project)
  : !closed(project) && project.can[kind].includes(name) && !(kind === 'take' && project.needs?.[name])));
const needing = (name) => changeable(one) && one.needs?.[name];
const names = (which) => listed(which.map(({ root }) => root));
const MARKS = { whole: ['check', 'good'], some: ['dots'], none: ['cross'] };
const saidOf = (project, name) => { const [n, all] = project.has?.[name] || [0, 0]; return project.has ? say(`modules.${stateOf(project, name)}`, { n, all }) : say('modules.absent'); };

/** Whether it is in the list of the project: its files may be missing. */
const held = (name) => stateOf(one, name) !== 'none' || changeable(one) && Boolean(one.can?.part.includes(name));
function entry(it) {
  const { name } = it;
  const to = ['put', 'take'].filter((kind) => able(kind, name).length > 0);
  const button = (act, kind) => able(kind, name).length > 0 && pill(act, { 'data-key': kind, 'data-kind': kind, 'data-id': name, 'aria-label': `${say(`modules.do.${kind}`)}: ${name}` }, say(`modules.do.${kind}`), '…');
  return el('li', { 'data-key': name, 'data-fly': name, 'data-carry': to.length || needing(name) ? name : null, 'data-to': to.join(' ') || null, class: `unit${stateOf(one, name) === 'whole' ? '' : ' lacks'}${carry.carried?.id === name ? ' carrying' : ''}` },
    time.pick(name, {}, el('span.disc', icon(ICONS[name] || 'feature')), el('span', el('b', name), el('small', !held(name) ? sized(it) : stateOf(one, name) !== 'whole' ? say('modules.part') : needing(name) ? say('modules.used') : sized(it)))),
    el('span.does', button('modules-update', 'part'), button('modules-change', held(name) ? 'take' : 'put')));
}

const zone = (kind) => { const { carried } = carry; return { 'data-drop': kind, class: `units${carried?.to.includes(kind) ? ' aim' : ''}${carried?.over === kind ? ' over' : ''}` }; };
function ghost() {
  const { id, to, over, x, y } = carry.carried;
  const who = !to.length && needing(id);
  return el('div.ghost', { 'aria-hidden': 'true', look: { '--x': `${x}px`, '--y': `${y}px` } }, icon(ICONS[id] || 'feature'), el('b', id), over && el('span', say(`modules.${over}`, { names: one.name })), who && el('span', say('modules.needed', { name: one.name, by: whose(who) })));
}

function list({ core, modules }) {
  const [inside, out] = [modules.filter(({ name }) => held(name)), modules.filter(({ name }) => !held(name))];
  const may = changeable(one);
  const stuck = may && closed(one);
  const half = (kind, title, ...those) => el('div', { ...zone(kind), role: 'group', 'aria-label': title }, el('h3', title, carry.carried?.to.includes(kind) && el('span.quiet', say(`modules.drop.${kind}`))), el('ul', those));
  return [may && !stuck && el('p.quiet', say('modules.how')),
    stuck && [remark('stop', say('modules.stuck', { names: one.name })), chips(pill('modules-update', { 'data-kind': 'stuck' }, say('modules.see'), '…'))],
    el('div.lists', { 'data-ground': 'modules' }, half('put', say('modules.in'), el('li.unit', { 'data-key': 'core' }, time.pick('core', {}, el('span.disc', icon('origin')), el('span', el('b', say('who.core')), el('small', kb(core.size))))), inside.map(entry)),
      half('take', say('modules.out'), out.length ? out.map(entry) : el('li.quiet', { 'data-key': 'none' }, say('modules.out.none'))))];
}

/** Every module at once: what it is for, its size, and which projects have it. */
const table = ({ core, modules }) => fold('table', say('modules.table'), el('div.wide', { tabindex: 0 }, grid(['module', 'for', 'size', 'projects'].map((one) => say(`col.${one}`)),
  [[say('who.core'), say('modules.core'), kb(core.size), String(all.length)], ...modules.map((it) => [it.name, gives(it), sized(it), all.filter((project) => stateOf(project, it.name) !== 'none').map(({ name }) => name).join(', ') || '—'])])));

function changes({ name }) {
  const button = (act, kind, words, which, every) => pill(act, { 'data-key': `${kind} ${every || ''}`, 'data-kind': kind, 'data-id': name, 'data-all': every }, say(words, { names: names(which) }), '…');
  const both = ['put', 'take'].flatMap((kind) => {
    const [here, every] = [able(kind, name), able(kind, name, all)];
    return [here.length > 0 && button('modules-change', kind, `modules.${kind}`, here), every.length > here.length && button('modules-change', kind, `modules.${kind}`, every, 'yes')];
  });
  const lacking = able('part', name);
  return [chips(both), needing(name) && remark('warn', say('modules.needed', { name: one.name, by: whose(needing(name)) })),
    lacking.length > 0 && [remark('dots', say('modules.lacking', { names: one.name })), chips(button('modules-update', 'part', 'modules.update', lacking))]];
}

const partOf = ({ name }) => (has(`part.${name}`) ? say(`part.${name}`) : name);
const codes = (title, all) => all.length > 0 && [el('h3', title), el('p.codes', all.map((one) => el('code', one)))];
function aside(now) {
  const { picked } = time;
  const back = picked && time.back('modules.all');
  if (pieceOf(picked)) return near(one.root, pieceOf(picked), back, now);
  const phase = phaseLit();
  if (phase) return [back, el('h2', chain.titled(phase)), el('p', dotted(lit.feature, one.name)), chips(pill('line-open', { ...its(lit.root, lit.feature), 'data-step': lit.id }, icon('back'), say('map.chain')))];
  if (picked === 'core' && told) return [back, el('h2', say('who.core')), el('p', say('modules.core')), facts(told.core.parts.map((part) => [partOf(part), kb(part.size)]), '.pairs')];
  const it = told?.modules.find(({ name }) => name === picked);
  if (!it) return busiest(one.root);
  return [back, el('h2', it.name), el('p', gives(it)), changes(it), el('p', it.size ? [kb(it.size), ' · ', count('map.files', it.files)] : say('modules.unsized.why')), el('h3', say('modules.projects')),
    el('ul.marks', all.map((project) => el('li', { 'data-key': project.root }, icon(...MARKS[stateOf(project, it.name)]), el('span', project.name, el('small', saidOf(project, it.name)))))),
    codes(say('modules.commands'), it.commands), codes(say('modules.settings'), it.settings)];
}

function moments() {
  const steps = stepsOf(moment);
  const inside = new Set([...steps.flat(), 'insight']);
  const known = (who) => has(`who.${who}`) || told?.modules.some(({ name }) => name === who);
  const nameOf = (who) => (has(`who.${who}`) ? say(`who.${who}`) : who);
  const lacking = steps.flat().includes('factory') && told && stateOf(one, 'factory') !== 'whole';
  return el('section.moments', fold('moments', el('h2', { id: 'moments' }, say('moments')),
    chips({ role: 'group', 'aria-labelledby': 'moments' }, Object.keys(MOMENTS).map((id) => chip('modules-moment', id === moment, { 'data-id': id }, say(`moment.${id}`)))),
    el('div.acting', el('div.net', { 'aria-hidden': 'true' }, steps.map(([from, to], index) => el('i', { class: `tie${index === step ? ' on' : ''}`, 'data-key': `${moment}-${index}`, look: { '--x1': WHO[from][1], '--y1': WHO[from][2], '--x2': WHO[to][1], '--y2': WHO[to][2] } })),
      Object.entries(WHO).filter(([who]) => known(who)).map(([who, [mark, x, y]]) => el('div', { 'data-key': who, class: `who-is${inside.has(who) ? ' in' : ''}${steps[step].includes(who) ? ' on' : ''}`, look: { '--x1': x, '--y1': y } }, el('span.disc', icon(mark)), el('b', nameOf(who))))),
    el('div', el('ol.steps', steps.map(([from, to], index) => el('li', press('modules-step', { 'data-id': index, 'aria-current': index === step ? 'step' : null }, el('i', index + 1),
      el('span', el('small', nameOf(from), ' → ', nameOf(to)), rich(say(`step.${moment}.${index + 1}`))))))),
    press('modules-play', { class: 'chip' }, icon(timer ? 'pause' : 'play'), say(timer ? 'play.pause' : 'play.play')),
    el('p', icon('chart'), say('also.insight')), lacking && el('p', icon('warn'), say('also.factory', { names: one.name }))))));
}

/** How many features are in each stage, as they go. */
function stages(project) {
  const n = placed(project);
  return el('section.flow', { 'aria-labelledby': 'flow' }, el('h2', { id: 'flow' }, say('map.flow')), project.features.length
    ? el('ol', STAGES.filter(([stage]) => n[stage] || !['ready', 'blocked'].includes(stage)).map(([stage, mark]) =>
      el('li', { 'data-key': stage, class: n[stage] ? `${stage} has` : 'zero' }, el('span.disc', el('b', n[stage])), el('span', icon(mark), say(`stage.${stage}`))))) : el('p.quiet', say('features.none')), unplaced(project));
}

const phaseLit = () => time.picked === 'phase' && lit?.root === one.root && chain.stepOf(lit.root, lit.feature, lit.id);
const pieceOf = (picked) => picked?.startsWith('map:') && picked.slice(4);
const empty = (...inside) => el('div.map.empty-map', { 'data-key': one.root, 'data-grow': one.root }, inside);
function drawing(now) {
  const { said, failed } = map.mapOf(one.root) || {};
  if (!said) return empty(el('p', failed ? say('map.failed') : waiting()));
  if (!said.pieces.length) return [empty(nothing()), problems(said)];
  return [map.large(one.root, said, phaseLit() ? phaseLit().pieces.map(({ id }) => id) : pieceOf(time.picked), time.pick, now), map.legend(said, now), problems(said)];
}

export function modules(data, now) {
  const read = data.projects.filter(({ overview }) => overview);
  const project = map.shown(read);
  if (!project) return [el('h1.say', data.projects.length ? waiting() : say('map.nobody'))];
  all = read.map(({ root, name, framework }) => ({ root, name, framework, ...told?.projects.find((some) => some.root === root) }));
  one = all.find(({ root }) => root === project.root);
  const said = map.mapOf(one.root)?.said;
  return [el('div.time.modules', el('div.top-line', el('h1.say', el('b', one.name), said?.pieces.length > 0 && [': ', map.makes(said.pieces)]),
    read.length > 1 && chips({ role: 'group', 'aria-label': say('fact.project') }, read.map(({ root, name }) => chip('map-choose', root === one.root, { 'data-key': root, 'data-root': root }, name))),
    said?.pieces.length > 0 && el('p.quiet', say(said.uses.length ? 'map.how' : 'map.how.apart'))),
  el('div.drawing', drawing(now)), el('aside.aside', aside(now)), stages(project),
  el('section.modules-of', { 'aria-labelledby': 'units' }, el('h2', { id: 'units' }, say('modules.title')), told ? [list(told), table(told)] : el('p.quiet', waiting())), moments(), carry.carried && ghost())];
}
