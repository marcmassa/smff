// What the page knows of the actions, from the panel and since its last answer, and the names of the projects that they are about.
import { like, live, nameless, plain, plans } from './act-parts.js';
import { el, remark } from './draw.js';
import { say } from './text.js';

export let page = null; // { tell, draw, ask, last } of app.js
export const join = (given) => { page = given; };
export const ends = new Map(); // code -> how it is
/** The actions that other files add: `confirming` and `settled` say what goes before and after, `sure` the first sentence, `how` and `next` how it
 * ended and where to go; `then` leaves the sheet once all is done; `first` goes above all, `back` is where a no goes, and `apart` takes no turn of its project. */
export const others = {};
export const sent = new Map(); // code -> what was sent; `fresh` until the panel lists it

/** What was asked for: by the last answer about the projects, and by what is known since then. */
function asked() {
  const list = page?.last()?.actions || [];
  for (const { id } of list) if (sent.has(id)) sent.get(id).fresh = false;
  return [...list, ...[...sent.values()].filter((one) => one.fresh)].map((one) => (ends.has(one.id) && !live(ends.get(one.id)) ? ends.get(one.id) : one));
}
export const doing = (root) => asked().find((one) => one.project === root && live(one) && !others[one.action]?.apart);
export const lasting = () => asked().filter((one) => !plans(one) || live(one));
/** What is known of a code before the server says how it goes. */
export const known = (id) => ({ id, state: 'waiting', ...sent.get(id), ...asked().find((one) => one.id === id) });
/** What runs in a project, or waits there. */
export const going = (runs) => runs && remark('work', nameless(runs.action), ': ', say(`act.${runs.state}`));

export const theirs = () => page?.last()?.projects || [];
export const called = new Map(); // folder that is not in the list, or leaves it -> its name
export const nameOf = (root) => theirs().find((one) => one.root === root)?.name || called.get(root) || plain(root);
/** The folder of a project whose name can be taken for another. */
export const twin = (root, name = nameOf(root)) => (/[^ -~]/.test(name) || theirs().some((one) => one.root !== root && like(one.name) === like(name))) && plain(root);
export const named = (root) => [nameOf(root), twin(root) && el('small.where', twin(root))];
export const listed = (which) => which.slice(0, 4).map(nameOf).join(', ') + (which.length > 4 ? ` ${say('more', { n: which.length - 4 })}` : '');

/** An address of the server about a project. */
export const way = (path, root, more) => `${path}?${new URLSearchParams({ project: root, ...more })}`;
