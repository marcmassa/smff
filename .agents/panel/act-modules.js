// A change of modules in the sheet of act.js: which ones the person puts or takes, and what the plan of each project says of it.
import { el, icon, press, remark } from './draw.js';
import { count, has, say } from './text.js';

let wanted = null; // module -> `put` or `take`; null while the sheet is of an update
const seen = new Map(); // folder -> what its last plan says of its modules
let about = {}; // module of the release -> its purpose and its commands
const choices = new Map(); // code -> what was wanted

export const changing = () => wanted !== null;
/** The actions of the sheet: what applies, and what completes its plan. */
export const kinds = () => (wanted ? ['modules', 'modules-plan'] : ['update', 'plan']);
export function begin(kind, name) {
  wanted = kind ? { [name]: kind } : null;
  seen.clear();
}
export const keep = (codes) => codes.forEach((code) => choices.set(code, wanted));
/** Goes back to the choice of these codes, when it is one. */
export function recall(codes) {
  const [first = null, ...others] = codes.map((code) => choices.get(code) ?? null);
  if (others.some((one) => JSON.stringify(one) !== JSON.stringify(first))) return false;
  begin();
  wanted = first;
  return true;
}

/** What had the focus on the drawing, which may have moved: the piece of the first module. */
export const home = () => wanted && `[data-ground] [data-id="${CSS.escape(Object.keys(wanted)[0] || '')}"]`;

const those = (kind) => Object.keys(wanted).filter((name) => wanted[name] === kind).sort().join(',');
/** What the address of a plan ends with. */
export const asks = () => (wanted ? `&put=${those('put')}&take=${those('take')}` : '');

export function learn(root, { modules }) {
  if (!modules || !wanted) return;
  about = modules.about;
  seen.set(root, modules);
}

/** What an action needs of what was seen of a project. */
export const given = ({ release, modules }) => (modules ? { release, modules: modules.list } : { release });

/** Whether a plan does something of what was asked for: a project that has nothing to change is not updated by the way. */
export const does = ({ modules }) => !wanted || Boolean(modules) && (modules.come.some((name) => wanted[name] === 'put') || modules.leave.some((name) => wanted[name] === 'take'));

/** What a press on a module does next, of what the server says that it can. */
export function turn(name) {
  const steps = [undefined, ...['put', 'take'].filter((kind) => [...seen.values()].some(({ can }) => can?.[kind].includes(name)))];
  const next = steps[(steps.indexOf(wanted[name]) + 1) % steps.length];
  delete wanted[name];
  if (next) wanted[name] = next;
}

/** What a module is for. */
export const gives = ({ name, purpose }) => (has(`module.${name}`) ? say(`module.${name}`) : purpose);
export const loses = (name, purpose) => (has(`lost.${name}`) ? say(`lost.${name}`) : say('act.without', { what: purpose }));
/** What the person gets and loses with each module of these plans and of what was `asked` for. */
export function meant(plans, asked = {}) {
  const each = (names = [], kind) => names.map((name) => `${name} ${kind}`);
  const all = [...Object.keys(asked).map((name) => `${name} ${asked[name]}`), ...plans.flatMap((one) => [...each(one?.come, 'put'), ...each(one?.leave, 'take')])];
  return [...new Set(all)].sort().map((one) => {
    const [name, kind] = one.split(' ');
    const { purpose, commands = [] } = about[name] || {};
    const words = kind === 'put' ? gives({ name, purpose }) : loses(name, purpose);
    return el('p', { 'data-key': one }, el('b', name), '. ', words, commands.length > 0 && [' ', say(`act.${kind}.commands`, { names: commands.join(', ') })]);
  });
}

export const chooser = () => wanted && seen.size > 0 && el('div.which', el('p.by', { id: 'act-which' }, say('act.which')), el('div.chips', { role: 'group', 'aria-labelledby': 'act-which' }, Object.keys(about).map((name) =>
  press('act-module', { class: 'chip', 'data-key': name, 'data-id': name, 'aria-pressed': Boolean(wanted[name]) }, wanted[name] && icon(wanted[name] === 'put' ? 'check' : 'cross'), el('span', name), wanted[name] && el('small', say(`act.${wanted[name]}`))))),
  meant([...seen.values()], wanted));

const line = (mark, key, list) => list?.length > 0 && remark(mark, count(key, list.length, { names: list.join(', ') }));
const slashed = (list) => list?.map((name) => `/${name}`);
/** What a change does to the modules of a project, in its plan and in its result. */
export const moved = (modules) => modules && [line('check', 'act.arrives', modules.come), line('cross', 'act.goes', modules.leave),
  line('task', 'act.arrives.commands', slashed(modules.commands?.add)), line('task', 'act.goes.commands', slashed(modules.commands?.take)),
  modules.commands?.kept.map(({ name, reason }) => remark('warn', say(reason.startsWith('changed') ? 'act.kept' : 'act.lacking', { name }))),
  modules.also > 0 && remark('down', count('act.also', modules.also))];

export const whose = ({ by, more }) => by.join(', ') + (more ? ` ${say('more', { n: more })}` : '');
/** What cannot leave a project, and who asks for it. */
export const needing = (modules) => modules?.needs?.map((one) => el('p', say('act.needs', { module: one.module, by: whose(one) })));
/** What undoing a change does to the modules. */
export const back = (modules) => modules && [line('cross', 'act.back.come', modules.come), line('check', 'act.back.leave', modules.leave)];
