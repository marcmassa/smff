// The movement from a view to another, with what the browser has for it: the old one leaves by the side where it is, and the new one comes
// from its own. Without that, or when the system asks for less movement, the change is immediate. style.css says how long it takes.
import { byId, focus, heed, seek, still } from './draw.js';

const MAPS = ['projects', 'modules']; // the views with the map of a project: the small one of each, and the large one
const root = document.documentElement;

let now = null; // the movement that goes on: {to, paint, late}
let caught = false; // the press that ended one: what was over the page got it
let wanted = null; // the project whose map grows

/** The map of a project, `data-grow` with its folder, is the same thing in both views: call it before the address changes. */
export function grow(project) {
  wanted = project;
}

const maps = () => [...document.querySelectorAll('#view [data-grow]')];
const map = (project) => maps().find((one) => one.dataset.grow === project);
function name(node) {
  for (const one of maps()) one.style.viewTransitionName = one === node ? 'map' : '';
}

/** From where the map grows: the one that was asked for, or the only one that there is. */
function growing(from, to) {
  const all = maps();
  const project = wanted ?? (all.length === 1 ? all[0].dataset.grow : null);
  wanted = null;
  return from !== to && MAPS.includes(from) && MAPS.includes(to) ? project : null;
}

function over(one) {
  if (now !== one) return;
  now = null;
  name(null);
  delete root.dataset.moves;
  one.late?.();
}

/** Ends the movement: the new view is there, whole. */
export function stop() {
  const one = now;
  if (!one) return;
  one.shift.skipTransition();
  one.paint();
  over(one);
}

/** Whether what came has to wait, because the page moves to that same view: `draw` draws it at the end. A movement to another view ends. */
export function waits(to, draw) {
  if (!now) return false;
  if (now.to !== to) {
    now.late = null;
    stop();
    return false;
  }
  now.late = draw;
  return true;
}

/** Goes from a view to another; `side` is 1 when the new one is to the right, and -1 to the left. `paint` puts it there. */
export function move(from, to, side, paint) {
  const project = growing(from, to);
  if (still() || document.hidden || !document.startViewTransition || seek('dialog[open]')) {
    root.dataset.moves = 'at-once';
    paint();
    void root.offsetHeight; // what appears is there before its own movement is allowed again
    delete root.dataset.moves;
    return;
  }
  const view = byId('view');
  const top = view.getBoundingClientRect().top;
  let done = false;
  const one = { to, late: null, paint() {
    if (done) return;
    done = true;
    name(null);
    paint();
    if (project) name(map(project));
    root.style.setProperty('--up', `${top - view.getBoundingClientRect().top}px`); // the old one leaves from where it was seen
  } };
  root.dataset.moves = 'on';
  root.style.setProperty('--side', side);
  root.style.setProperty('--under', `${byId('bar').offsetHeight}px`); // the bar stays above, and gets its presses
  if (project) name(map(project));
  now = one;
  one.shift = document.startViewTransition(() => one.paint());
  one.shift.ready.catch(() => {}); // it was ended before it began
  one.shift.finished.finally(() => over(one));
}

let bar = null; // the links that are watched: a scrollbar that appears leaves them less room
const watch = new ResizeObserver(() => mark(bar, false));
/** The mark of the bar, which goes to the link of the view. */
export function mark(nav, glide = true) {
  const [here, link] = [nav?.querySelector('.here'), nav?.querySelector('[aria-current]')];
  if (!here || !link) return;
  if (bar !== nav) watch.observe(bar = nav);
  const place = [link.offsetLeft, link.offsetTop, link.offsetWidth, link.offsetHeight].map((one) => `${one}px`);
  if (here.dataset.at === place.join()) return;
  const first = !here.dataset.at || !glide;
  here.dataset.at = place.join();
  if (first) here.style.transition = 'none';
  ['--x', '--y', '--w', '--h'].forEach((one, index) => here.style.setProperty(one, place[index]));
  if (!first) return;
  void here.offsetWidth;
  here.style.transition = '';
}

/** A press or a key ends the movement and is obeyed. What moves gets no press, so the page did: it goes to what is there now. */
export function listen() {
  heed('pointerdown', () => {
    caught = Boolean(now);
    stop();
  }, true);
  heed('keydown', stop, true);
  heed('click', (event) => {
    const lost = caught && event.isTrusted && [root, document.body].includes(event.target);
    if (event.isTrusted) caught = false;
    stop();
    if (!lost) return;
    const what = document.elementFromPoint(event.clientX, event.clientY)?.closest('a, button, input, textarea, select, summary');
    focus(what);
    what?.click();
  }, true);
}
