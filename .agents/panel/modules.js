// The view Architecture: the core and the modules, with areas as their sizes, who has each one, how it is put or taken, and who works, step by
// step, in five moments.
import { change } from './act.js';
import { listed } from './act-known.js';
import { chips, pill } from './act-parts.js';
import { gives, whose } from './act-modules.js';
import * as carry from './carry.js';
import { chip, el, fold, icon, press, remark, rich, sum, table as grid } from './draw.js';
import { clockwork, page, waiting } from './play.js';
import { count, has, say } from './text.js';

const SIDES = ['right', 'left', 'top', 'bottom'];
const ICONS = { team: 'team', factory: 'shield', insight: 'chart', fleet: 'fleet', panel: 'panel', measures: 'gauge', orders: 'task', create: 'plus' }; // any other has the one of a feature
// Who can take part: its icon and its place, from 0 to 100, along the work and across it.
const WHO = { person: ['person', 9, 50], writer: ['doc', 29, 17], builder: ['build', 29, 83], core: ['origin', 50, 50], reviewer: ['eye', 50, 17], insight: ['chart', 50, 83],
  factory: ['shield', 71, 17], checks: ['task', 71, 83], main: ['branch', 88, 50] };
// By whom each moment goes: a step from each one to the next.
const MOMENTS = { feature: 'person-writer-core-person-core', phase: 'core-builder-checks-builder-core', review: 'core-reviewer-builder-reviewer-core',
  merge: 'core-factory-checks-factory-main', fix: 'person-builder-checks-builder-factory-main' };
const stepsOf = (name) => MOMENTS[name].split('-').slice(1).map((to, index) => [MOMENTS[name].split('-')[index], to]);
const PAUSE = 2600;

let told = null; // the last answer of `/modules`
let drawn = []; // the projects that are shown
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
function play() {
  halt();
  if (step < stepsOf(moment).length - 1) timer = setTimeout(() => { step += 1; play(); page.draw(); }, PAUSE);
}
const ask = (kind, id) => change(kind, id, able(kind, id).map((one) => one.root));
/** What a piece that was carried does: one that no place takes says why, beside the drawing. */
function drop(kind, id) {
  if (kind) ask(kind, id);
  else if (time.picked !== id) time.acts['modules-pick']({ id });
  page.draw();
}
export const listen = () => carry.listen(drop);
export const acts = {
  'modules-update': ({ kind, id }) => change(null, null, (able(kind, id)).map((one) => one.root)),
  'modules-change': ({ kind, id }) => ask(kind, id),
  'modules-choose': time.acts['modules-choose'],
  'modules-pick': time.acts['modules-pick'], // a module, or `core`
  'modules-moment': ({ id }) => { halt(); [moment, step] = [id, 0]; },
  'modules-step': ({ id }) => { halt(); step = Number(id); },
  'modules-play': () => { if (timer) halt(); else { step = 0; play(); } },
};

export async function catalogue() {
  told = await page.get('/modules') || told;
}

/** The side of the core where each module goes: the largest first, each to the side with the most room. */
function docked(modules) {
  const sides = Object.fromEntries(SIDES.map((side) => [side, []]));
  const taken = (side) => sum(sides[side], (one) => Math.sqrt(one.size));
  for (const one of [...modules].sort((a, b) => b.size - a.size)) sides[SIDES.reduce((best, side) => (taken(side) < taken(best) ? side : best))].push(one);
  return sides;
}

const kb = (bytes) => say('kb', { n: Math.round(bytes / 1000) });
/** The size of a module; one that this installation lacks has none that is known here. */
const sized = ({ size }) => (size ? kb(size) : say('modules.unsized'));
const stateOf = (project, name) => { const [have, all] = project.has?.[name] || [0, 1]; return have === all ? 'whole' : have ? 'some' : 'none'; };
const having = (name) => (project) => stateOf(project, name) === 'whole'; // with a part of it, it does not have it
/** A project that cannot change from here: its plan says why. */
const closed = ({ framework, can }) => !can || Boolean(framework?.why) || framework?.state === 'ahead' || framework?.state === 'no record';
const ours = () => drawn.filter((one) => one.has && one.framework?.state !== 'origin');
/** Of the projects that are shown, where a module can be `put`, `take`n or completed by an update (`part`), and those that are `stuck`. */
const able = (kind, name) => ours().filter((one) => (kind === 'stuck' ? closed(one) : !closed(one) && one.can[kind].includes(name) && !(kind === 'take' && one.needs?.[name])));
const needing = (name) => ours().find((one) => one.needs?.[name]);
const names = (which) => listed(which.map((one) => one.root));
const MARKS = { whole: ['check', 'good'], some: ['dots'], none: ['cross'] };
function spread(projects, name) {
  const [n, part] = ['whole', 'some'].map((state) => projects.filter((one) => stateOf(one, name) === state).length);
  if (projects.length > 1) return say('modules.in', { n, all: projects.length }) + (part ? count('modules.parts', part) : '');
  return say(n ? 'modules.has' : part ? 'modules.part' : 'modules.none');
}

function tile(one, core, projects) {
  const to = ['put', 'take'].filter((kind) => able(kind, one.name).length > 0).join(' ');
  return el('li', { 'data-key': one.name, 'data-fly': one.name, 'data-carry': to || needing(one.name) ? one.name : null, 'data-to': to || null,
    class: `module${projects.some(having(one.name)) ? '' : ' out'}${carry.carried?.id === one.name ? ' carrying' : ''}${one.size ? '' : ' unsized'}`, look: { '--s': Math.sqrt(one.size / core.size) } },
  time.pick(one.name, { class: 'tile', 'aria-label': `${one.name}, ${sized(one)}, ${spread(projects, one.name)}` }, icon(ICONS[one.name] || 'feature')),
  el('span', { 'aria-hidden': 'true', 'data-do': 'modules-pick', 'data-id': one.name }, el('b', one.name), el('small', sized(one)), el('small', spread(projects, one.name))));
}

const zone = (kind, name) => { const { carried } = carry; return { 'data-drop': kind, class: `${name}${carried?.to.includes(kind) ? ' aim' : ''}${carried?.over === kind ? ' over' : ''}` }; };
/** Where the modules are that no project of those that are shown has, and where one is dropped to take it. */
function shelf(out, core, projects) {
  const those = projects.filter((one) => one.has);
  return el('section', { ...zone('take', 'shelf'), 'aria-labelledby': 'shelf' }, el('p.quiet', { id: 'shelf' }, count('modules.out', those.length, { names: names(those) })),
    carry.carried?.to.includes('take') ? el('p', say('modules.drop')) : !out.length && el('p', count('modules.out.none', those.length)), out.length > 0 && el('ul', out.map((one) => tile(one, core, projects))));
}
function ghost() {
  const { id, to, over, x, y } = carry.carried;
  const who = !to.length && needing(id);
  return el('div.ghost', { 'aria-hidden': 'true', look: { '--x': `${x}px`, '--y': `${y}px` } }, icon(ICONS[id] || 'feature'), el('b', id), over && el('span', say(`modules.${over}`, { names: names(able(over, id)) })), who && el('span', say('modules.needed', { name: who.name, by: whose(who.needs[id]) })));
}

/** What can be done with a module without dragging it, and what cannot, with who needs it. */
function changes({ name }) {
  const button = (act, kind, words) => pill(act, { 'data-key': kind, 'data-kind': kind, 'data-id': name }, words, '…');
  const update = (kind, mark, which, word, words) => which.length > 0 && [remark(mark, say(word, { names: names(which) })), chips(button('modules-update', kind, say(words, { names: names(which) })))];
  return [chips(['put', 'take'].filter((kind) => able(kind, name).length > 0).map((kind) =>
    button('modules-change', kind, say(`modules.${kind}`, { names: names(able(kind, name)) })))),
  ours().filter((one) => one.needs?.[name]).map((one) => remark('warn', say('modules.needed', { name: one.name, by: whose(one.needs[name]) }))),
  update('part', 'dots', able('part', name), 'modules.lacking', 'modules.update'), update('stuck', 'stop', able('stuck'), 'modules.stuck', 'modules.see')];
}

const partOf = ({ name }) => (has(`part.${name}`) ? say(`part.${name}`) : name);
function centre({ size, parts }) {
  const shown = parts.filter((one) => one.size > size / 20);
  const rest = size - sum(shown, (one) => one.size);
  return time.pick('core', { class: 'core', 'aria-label': `${say('who.core')}, ${kb(size)}` }, el('span.whole-core', el('b', say('who.core')), el('small', kb(size))),
    el('span.layers', { 'aria-hidden': 'true' }, [...shown.map((one) => [partOf(one), one.size]), ...(rest > 0 ? [[say('part.rest'), rest]] : [])].map(([name, some]) => el('span', { look: { '--p': some / size } }, el('b', name), el('small', kb(some))))));
}

const codes = (title, all) => all.length > 0 && [el('h3', title), el('p.codes', all.map((one) => el('code', one)))];
const facts = (rows) => el('dl.facts.pairs', rows.map(([name, said]) => el('div', el('dt', name), el('dd', said))));
function aside({ core, modules }, projects) {
  const { picked } = time;
  const one = modules.find(({ name }) => name === picked);
  const back = picked && time.back('modules.all');
  if (picked === 'core') return [back, el('h2', say('who.core')), el('p', say('modules.core')), facts(core.parts.map((part) => [partOf(part), kb(part.size)]))];
  if (!one) return [el('h2', count('modules.title', modules.length)), el('p', say('modules.why')), facts([core, ...modules].map((some) => [some.name || say('who.core'), sized(some)]))];
  return [back, el('h2', one.name), el('p', gives(one)), changes(one), el('p', one.size ? [kb(one.size), ' · ', say('files', { n: one.files })] : say('modules.unsized.why')), el('h3', say('modules.projects')),
    el('ul.marks', projects.map((project) => { const state = stateOf(project, one.name); return el('li', { 'data-key': project.root }, icon(...MARKS[state]), el('span', project.name, el('small', project.has ? say(`modules.${state}`, { n: project.has[one.name][0], all: project.has[one.name][1] }) : say('modules.absent')))); })),
    codes(say('modules.commands'), one.commands), codes(say('modules.settings'), one.settings)];
}

function table({ core, modules }, projects) {
  return fold(null, say('modules.table'), el('div.wide', { tabindex: 0 }, grid(['module', 'for', 'size', 'projects'].map((one) => say(`col.${one}`)),
    [[say('who.core'), say('modules.core'), kb(core.size), String(projects.length)], ...modules.map((one) => [one.name, gives(one), sized(one), projects.filter(having(one.name)).map((project) => project.name).join(', ') || '—'])])));
}

function moments(modules, projects) {
  const steps = stepsOf(moment);
  const inside = new Set([...steps.flat(), 'insight']);
  const known = (who) => has(`who.${who}`) || modules.some(({ name }) => name === who);
  const nameOf = (who) => (has(`who.${who}`) ? say(`who.${who}`) : who);
  const lacking = steps.flat().includes('factory') && projects.filter((one) => !having('factory')(one)).map((one) => one.name).join(', ');
  return el('section.moments', { 'aria-labelledby': 'moments' }, el('h2', { id: 'moments' }, say('moments')),
    chips({ role: 'group', 'aria-labelledby': 'moments' }, Object.keys(MOMENTS).map((id) => chip('modules-moment', id === moment, { 'data-id': id }, say(`moment.${id}`)))),
    el('div.acting', el('div.net', { 'aria-hidden': 'true' }, steps.map(([from, to], index) => el('i', { class: `tie${index === step ? ' on' : ''}`, 'data-key': `${moment}-${index}`, look: { '--x1': WHO[from][1], '--y1': WHO[from][2], '--x2': WHO[to][1], '--y2': WHO[to][2] } })),
      Object.entries(WHO).filter(([who]) => known(who)).map(([who, [mark, x, y]]) => el('div', { 'data-key': who, class: `who-is${inside.has(who) ? ' in' : ''}${steps[step].includes(who) ? ' on' : ''}`, look: { '--x1': x, '--y1': y } }, el('span.disc', icon(mark)), el('b', nameOf(who))))),
    el('div', el('ol.steps', steps.map(([from, to], index) => el('li', press('modules-step', { 'data-id': index, 'aria-current': index === step ? 'step' : null }, el('i', index + 1),
      el('span', el('small', nameOf(from), ' → ', nameOf(to)), rich(say(`step.${moment}.${index + 1}`))))))),
    press('modules-play', { class: 'chip' }, icon(timer ? 'pause' : 'play'), say(timer ? 'play.pause' : 'play.play')),
    el('p', icon('chart'), say('also.insight')), ['feature', 'review'].includes(moment) && el('p', icon('team'), say('also.team')), lacking && el('p', icon('warn'), say('also.factory', { names: lacking })))));
}

export function modules(data) {
  if (!told) return [el('h1.say', waiting())];
  const all = data.projects.filter((one) => one.overview).map((one) => ({ root: one.root, name: one.name, framework: one.framework, ...told.projects.find(({ root }) => root === one.root) }));
  const projects = drawn = all.filter(time.has);
  const { core, modules: list } = told;
  const some = projects.some((one) => one.has && one.framework?.state !== 'origin');
  const out = some ? list.filter((one) => projects.every((project) => stateOf(project, one.name) === 'none')) : [];
  const sides = docked(list.filter((one) => !out.includes(one)));
  return [el('div.time.modules', el('div.top-line', el('h1.say', rich(count('modules.say', list.length, { size: kb(sum([core, ...list], (one) => one.size)) }))), time.chips(all), el('p.quiet', say('modules.area'), some && [' ', say('modules.how')])),
    el('div.ground', { 'data-ground': 'modules' }, el('div', zone('put', 'dock'), centre(core), SIDES.map((side) => el('ul', { class: side }, sides[side].map((one) => tile(one, core, projects))))),
      some && shelf(out, core, projects)),
    table(told, projects), el('aside.aside', aside(told, projects)), moments(list, projects), carry.carried && ghost())];
}
