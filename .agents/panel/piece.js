// What goes beside and around the map of a project: a piece from near, where the work is, what could not be read, and how to say it by hand.
import { copier } from './add.js';
import { changing, stateOf, titled } from './chain.js';
import { bars, dotted, el, happened, icon, its, part, press, remark, sum } from './draw.js';
import { idOf, mapOf, sign, workers } from './map.js';
import { page } from './play.js';
import { count, dateOf, has, say, since } from './text.js';

const FEW = 6; // that are named of what a piece has inside, and of the pieces with most work
const work = (one) => sum(one.days, Number);
/** Rows with a bar for the part that each one is of the largest. */
const scale = (rows, most) => el('ul.scale', rows.map(([key, name, n]) => el('li', { 'data-key': key }, name, el('span', String(n)), el('i.progress', { look: { '--x': n / Math.max(1, most) } }))));

function links(map, all, end) {
  const ends = all.map((use) => ({ id: use[end], how: use[2], hidden: map.hidden_uses.includes(use) }));
  return el('ul.links', ends.map(({ id, how, hidden }) => {
    const said = dotted(how === 'deduced' && say('source.deduced'), hidden && say('map.hidden'));
    return el('li', { 'data-key': id }, press('modules-pick', { class: 'chip', 'data-id': idOf(id) }, map.pieces.find((one) => one.id === id)?.name || id, said && el('small', said)));
  }));
}

function agent({ given, tasks, title, type, id, feature }) {
  return remark('work', given || tasks?.title || say('duty.unknown'), el('small', dotted(type || id, feature || title)));
}

/** The features in progress that change it, each one with the way to its chain. */
function changes(root, id) {
  const project = page.last()?.projects.find((one) => one.root === root);
  const all = project?.moments ? changing(project, id) : [];
  return all.length > 0 && part(say('map.changes'), el('ul.feed', all.map(([item, phases]) => happened(item.key, icon('feature', 'feature'),
    press('line-open', { ...its(root, item.key), 'data-step': phases.length === 1 ? phases[0].id : null }, item.title || item.key), phases.map((one) => `${titled(one)} (${stateOf(one)})`).join(', ')))));
}

/** A piece, from near. */
export function near(root, id, back, now) {
  const map = mapOf(root)?.said;
  const one = map?.pieces.find((some) => some.id === id);
  if (!one) return [back, el('p', say('map.gone'))];
  const all = [...map.uses, ...map.hidden_uses];
  const [users, used] = [all.filter((use) => use[1] === id), all.filter((use) => use[0] === id)];
  const [here, total] = [workers(root, id), count('days.commits', work(one))];
  const day = (index) => dateOf(now - (one.days.length - 1 - index) * 86400);
  return [back, el('h2.with-sign', { tabindex: -1 }, sign(one.kind), el('span', one.name)), el('p', dotted(say(`map.${one.kind}`), one.tech, one.files > 0 && count('map.files', one.files))),
    one.path !== null && one.path !== '.' && el('p', el('code', `${one.path}/`)),
    here.length > 0 && part(say('map.working'), here.map(agent)),
    page.talk?.(its(root), { 'data-piece': one.path || id, 'data-what': one.name }),
    changes(root, id),
    part(say('map.users'), users.length ? links(map, users, 0) : el('p', say('map.users.none'))),
    part(say('map.used'), used.length ? links(map, used, 1) : el('p', say('map.used.none'))),
    one.inside.length > 0 && part(say('map.inside'), scale(one.inside.slice(0, FEW).map(([name, n]) => [name, el('code', name), n]), Math.max(...one.inside.map(([, n]) => n))),
      one.inside.length > FEW && el('p', say('more', { n: one.inside.length - FEW }))),
    one.path !== null && [part(say('detail.commit'), one.last ? [el('p.strong', one.last.text), el('p', since(one.last.at, now))] : el('p', say('map.last.none'))),
      part(say('map.days'), bars(one.days, Math.max(1, ...one.days), total, (index) => dotted(day(index), count('days.commits', one.days[index]))), el('p', total))]];
}

/** Without a piece picked: where the work of these days is. */
export function busiest(root) {
  const all = (mapOf(root)?.said?.pieces || []).filter(work).sort((one, other) => work(other) - work(one)).slice(0, FEW);
  return [el('h2', say('map.busiest')), el('p', say('map.busiest.why')), all.length > 0
    ? scale(all.map((one) => [one.id, press('modules-pick', { 'data-id': idOf(one.id) }, one.name), work(one)]), work(all[0])) : el('p', say('map.busiest.none'))];
}

/** Each thing that the map could not read, with its file. */
export const problems = (map) => map.problems.length > 0 && el('div.troubles', map.problems.map(({ file, why, what }) =>
  remark('warn', say(has(`map.why.${why}`) ? `map.why.${why}` : 'map.why.other', { file: file || what || '' }), file && what && [' ', el('code', what)])));

const EXAMPLE = `"map": {
  "names": { "src": "Server", "web": "Page" },
  "kinds": { "src": "app", "web": "ui" },
  "uses": [["web", "src"]]
}`;
/** A project that declares no piece can say them. */
export const nothing = () => [el('p', say('map.none')), el('p', say('map.none.how')), el('pre', { tabindex: 0 }, el('code', EXAMPLE)), copier(EXAMPLE)];
