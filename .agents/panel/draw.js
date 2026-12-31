// What every view draws with. Elements are made with createElement and texts with textContent, so what comes from a
// project is only ever text.
import { clock } from './text.js';

const ring = (x, y, r) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0-${2 * r} 0`;
// Each icon is one line of 24 by 24.
const ICONS = {
  idea: 'M9.5 17.5h5M10.5 20.5h3M12 3.5a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.3 1.1 2.1v1.1h5v-1.1c0-.800.4-1.5 1.1-2.1A6 6 0 0 0 12 3.5z',
  doc: 'M7 3.5h6.5L18 8v11a1.5 1.5 0 0 1-1.5 1.5H7A1.5 1.5 0 0 1 5.5 19V5A1.5 1.5 0 0 1 7 3.5zM13.5 3.5V8H18M8.5 12.5H15M8.5 16H13',
  person: `${ring(12, 8, 3.8)}M4.8 20c.6-4 3.5-6 7.2-6s6.6 2 7.2 6`,
  flag: 'M6 20.5V4M6 5h11.5L15 9l2.5 4H6',
  build: 'M12 3.5l7.5 4.2v8.6L12 20.5l-7.5-4.2V7.7zM4.7 7.9L12 12l7.3-4.1M12 12v8.3',
  eye: `M2.8 12S6 5.8 12 5.8 21.2 12 21.2 12 18 18.2 12 18.2 2.8 12 2.8 12z${ring(12, 12, 2.8)}`,
  shield: 'M12 3.2l7 2.6v5.4c0 4.6-2.9 7.8-7 9.6-4.1-1.8-7-5-7-9.6V5.8zM8.9 11.9l2.2 2.2 4-4.3',
  branch: `${ring(7, 5.5, 2.2)}${ring(7, 18.5, 2.2)}${ring(17, 8.5, 2.2)}M7 7.7v8.6M17 10.7c0 3.4-4 3.3-7.5 4.8`,
  stop: `${ring(12, 12, 8.5)}M9.7 9v6M14.3 9v6`,
  check: 'M5 12.5l4.5 4.5L19 7.5',
  plus: 'M12 5v14M5 12h14',
  cross: 'M6.5 6.5l11 11M17.5 6.5l-11 11',
  down: 'M12 4.5v14M6 12.5l6 6 6-6',
  unknown: `${ring(12, 12, 8.5)}M9.7 9.8a2.3 2.3 0 1 1 3.5 2c-.8.5-1.2.9-1.2 1.7M12 16.3v.1`,
  open: 'M9 5.5l6.5 6.5L9 18.5',
  warn: 'M12 4.2l8.7 15.3H3.3zM12 10v4.5M12 17v.1',
  work: 'M12 3.5v4M12 16.5v4M3.5 12h4M16.5 12h4M6 6l2.6 2.6M15.4 15.4L18 18M18 6l-2.6 2.6M8.6 15.4L6 18',
  origin: `${ring(12, 12, 3)}${ring(12, 12, 8.5)}`,
  tray: 'M4 13.5h4.5l1.5 2.5h4l1.5-2.5H20M4 13.5l2.8-8h10.4l2.8 8v5H4z',
  mail: 'M3.5 6h17v12h-17zM3.5 7l8.5 6.5L20.5 7',
  ask: 'M4 5h16v11.5h-8.5L7.5 20v-3.5H4zM8.5 9.2h7M8.5 12.3h4.5',
  back: 'M15 5.5L8.5 12l6.5 6.5',
  play: 'M8 5.5l10.5 6.5L8 18.5z',
  pause: 'M9 6v12M15 6v12',
  feature: 'M12 4l8 8-8 8-8-8z',
  edit: 'M5 19l.8-3.8L16 5l3 3L8.8 18.2zM14 7l3 3',
  fix: 'M14.5 9.5L5 19M20 7.5a4.5 4.5 0 0 1-6.3 4.1 4.5 4.5 0 0 1 4.8-7.4L15.8 7l1.2 1.2z',
  chart: 'M5 20v-7M12 20V4.5M19 20v-10',
  gauge: 'M4 17.5a8 8 0 1 1 16 0M12 17.5l3.5-6',
  fleet: 'M4 4h6.5v6.5H4zM13.5 4H20v6.5h-6.5zM4 13.5h6.5V20H4zM13.5 13.5H20V20h-6.5z',
  panel: 'M3.5 5h17v14h-17zM3.5 9.5h17M9.5 9.5V19',
  dots: 'M6 12v.1M12 12v.1M18 12v.1',
  task: 'M5 6.5h14v11H5zM8.5 10.5l2 1.8-2 1.8M13 14.5h3',
  team: `${ring(9, 8.5, 3.2)}M3 19c.5-3.4 2.8-5 6-5s5.5 1.6 6 5M15 5.5a3.2 3.2 0 0 1 0 6M17.5 14.5c2 .7 3.2 2.2 3.5 4.5`,
  moon: 'M19.5 14.2A8 8 0 0 1 9.8 4.5a8 8 0 1 0 9.7 9.7z',
  sun: `${ring(12, 12, 4)}M12 2.8v2M12 19.2v2M2.8 12h2M19.2 12h2M5.5 5.5l1.4 1.4M17.1 17.1l1.4 1.4M5.5 18.5l1.4-1.4M17.1 6.9l1.4-1.4`,
};

/** What can be a child: a node, or a string, which is a text. Null and false are nothing. */
const nodes = (children) => children.flat(Infinity).filter((one) => one !== null && one !== undefined && one !== false)
  .map((one) => (one instanceof Node ? one : document.createTextNode(one)));

/** `look` holds variables of the style, which the policy of the page lets a script set, and not a text. */
function filled(node, { look, ...given }, children) {
  for (const [name, value] of Object.entries(look || {})) node.style.setProperty(name, value);
  for (const [name, value] of Object.entries(given)) {
    if (/^(on|style$)/i.test(name)) throw new Error(`${name} is not an attribute that this page writes`);
    const state = name.startsWith('aria-'); // which says also what is not so
    if (value !== null && value !== undefined && (state || value !== false)) node.setAttribute(name, value === true && !state ? '' : value);
  }
  node.append(...nodes(children));
  return node;
}

/** Makes elements with `create`: a tag with its classes, `div.group.open`; its attributes, if any, but those null or false; and its
 * children, where a string is a text. */
const maker = (create) => (name, ...children) => {
  const [tag, ...classes] = name.split('.');
  const given = children[0]?.constructor === Object ? children.shift() : {};
  return filled(create(tag), classes.length ? { class: classes.join(' '), ...given } : given, children);
};
export const el = maker((tag) => document.createElement(tag));
const shape = maker((tag) => document.createElementNS('http://www.w3.org/2000/svg', tag));
/** A drawing says nothing by itself, unless it is given a name. */
export const svg = (name, given, ...children) => shape(name, name.startsWith('svg') ? { 'aria-hidden': given.role ? null : 'true', ...given } : given, ...children);

/** What is folded until the person opens it. */
export const fold = (key, title, ...inside) => el('details', { 'data-key': key }, el('summary', icon('open'), title), inside);

export const its = (root, feature) => ({ 'data-root': root, 'data-feature': feature });
export const press = (act, given, ...children) => el('button', { type: 'button', 'data-do': act, ...given }, children);
/** One of several that are chosen: it has a mark while it is `on`. */
export const chip = (act, on, given, ...children) => press(act, { class: 'chip', 'aria-pressed': on, ...given }, on && icon('check'), children);
/** A sentence with an icon before it. */
export const remark = (mark, ...said) => el('p.remark', icon(mark), el('span', said));

/** A clock that runs from a moment. */
export const ticking = (from, now) => el('time', { 'data-since': from }, clock(now - from));
/** What is known of something, by its names. What has no value is not there. */
export const facts = (rows, kind = '') => el(`dl.facts${kind}`, rows.map(([name, said]) => said && el('div', { 'data-key': name }, el('dt', name), el('dd', said))));
/** One of a list of what happened. */
export const happened = (key, mark, what, ...more) => el('li', { 'data-key': key }, mark, el('div', el('b', what), el('small', more)));
export const part = (name, ...said) => el('section', { 'data-key': name }, el('h3', name), said);

/** A table: the words of its heads, and its rows of cells. */
export const table = (heads, rows) => el('table', el('thead', el('tr', heads.map((one) => el('th', { scope: 'col' }, one)))),
  el('tbody', rows.map((row) => el('tr', row.map((one) => el('td', one))))));

export const sum = (all, work) => all.reduce((before, one) => before + work(one), 0);

/** An icon goes with a word that says the same, so it is hidden from who listens to the page. */
export const icon = (name, kind) =>
  svg('svg', { class: kind ? `icon ${kind}` : 'icon', viewBox: '0 0 24 24' }, svg('path', { d: ICONS[name] }));

/** What there is of these, in one line. */
export const dotted = (...all) => all.filter(Boolean).join(' · ');

/** Our own text, with what is between ** in bold. */
export const rich = (text) => text.split('**').map((part, index) => (index % 2 ? el('b', part) : part));

/** A bar for each number, on the scale of `most`. `label(index)` is what each bar says on hover, and `name` the whole. */
export function bars(numbers, most, name, label) {
  const height = 28;
  return svg('svg.bars', { viewBox: `0 0 ${numbers.length * 8 - 2} ${height}`, role: 'img', 'aria-label': name },
    numbers.map((number, index) => {
      const tall = number ? Math.max(3, Math.round((number / most) * height)) : 1;
      return svg('g', svg('title', label(index)),
        svg('rect.air', { x: index * 8 - 1, y: 0, width: 8, height }),
        svg('rect', { class: number ? 'full' : 'none', x: index * 8, y: height - tall, width: 6, height: tall, rx: number ? 1.5 : 0 }));
    }));
}

const keyOf = (node) => (node && node.nodeType === 1 ? node.getAttribute('data-key') : null);

function renewed(there, fresh) {
  if (fresh.dataset?.kept) return; // it stands for the one that is there
  if (there.nodeType !== 1) {
    if (there.data !== fresh.data) there.data = fresh.data;
    return;
  }
  for (const { name } of [...there.attributes]) {
    // Whether a list of files is open belongs to the person, and not to the data.
    if (!fresh.hasAttribute(name) && !(name === 'open' && there.localName === 'details')) there.removeAttribute(name);
  }
  for (const { name, value } of fresh.attributes) {
    if (there.getAttribute(name) === value) continue;
    if (name === 'style') there.style.cssText = value;
    else there.setAttribute(name, value);
  }
  if (there.localName === 'input' && there.value !== fresh.value) there.value = fresh.value;
  renew(there, [...fresh.childNodes]);
}

/** Makes the children of `there` be as `children`, and touches only what is another: the focus, the scroll and the selection stay.
 * One with `data-key` is the same when its key is. */
export function renew(there, children) {
  const fresh = nodes(children);
  const wanted = new Set(fresh.map(keyOf));
  const keyed = new Map();
  for (const child of [...there.children]) {
    const key = keyOf(child);
    if (key !== null && !wanted.has(key)) child.remove();
    else if (key !== null) keyed.set(key, child);
  }
  let at = there.firstChild;
  for (const want of fresh) {
    const key = keyOf(want);
    const have = key !== null ? keyed.get(key) : keyOf(at) === null ? at : null;
    if (have && have.nodeName === want.nodeName) {
      if (have === at) at = at.nextSibling;
      else {
        const held = have.contains(document.activeElement) && document.activeElement;
        (there.isConnected && there.moveBefore || there.insertBefore).call(there, have, at); // the second one takes its focus and its movement away
        if (held) focus(held);
      }
      renewed(have, want);
    } else {
      there.insertBefore(want, at);
    }
  }
  while (at) {
    const next = at.nextSibling;
    at.remove();
    at = next;
  }
}

/** Gives it the focus, and leaves the page where it is. */
export const focus = (node) => node?.focus({ preventScroll: true });
/** Whether nothing has the focus. */
export const adrift = () => document.activeElement === document.body;
export const byId = (id) => document.getElementById(id);
export const seek = (what) => document.querySelector(what);
export const heed = (kind, work, how) => document.addEventListener(kind, work, how);
export const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
/** Once it is drawn, what was asked for comes to sight and, when nothing has the focus or with `take`, gets it. */
export const sight = (what, take) => queueMicrotask(() => {
  const node = seek(what);
  if (innerWidth < 1392) node?.scrollIntoView({ block: 'center', behavior: take || still() ? 'auto' : 'smooth' });
  if (take || adrift()) focus(node);
});
export const enter = (view) => { location.hash = `${location.hash.split('/')[0]}/${view}`; };

/** One that left goes out where it was. The next drawing takes it away, wherever it is. */
function leave({ node, home, ground, x, y, wide, high }) {
  if (!home.isConnected || !ground.isConnected) return;
  for (const one of [node, ...node.querySelectorAll('[data-fly], [data-id], [id]')]) ['data-fly', 'data-id', 'id'].forEach((name) => one.removeAttribute(name));
  node.dataset.key = `gone ${node.dataset.key}`;
  node.inert = true;
  Object.assign(node.style, { position: 'absolute', left: 0, top: 0, margin: 0, width: `${wide}px`, height: `${high}px`, translate: '0 0', transition: 'none' });
  home.append(node);
  const [mine, there] = [node.getBoundingClientRect(), ground.getBoundingClientRect()];
  node.style.translate = `${there.left + x - mine.left}px ${there.top + y - mine.top}px`;
  node.animate([{ opacity: 1, scale: 1 }, { opacity: 0, scale: 0.9 }], { duration: 220, easing: 'ease-in', fill: 'forwards' }).finished.then(() => node.remove(), () => node.remove());
}

/** Draws with `work`; what has `data-fly` goes with a short spring from where it was, inside its `data-ground`, and the focus with it. */
export function flying(work) {
  const all = () => [...document.querySelectorAll('[data-ground] [data-fly]')].map((node) => {
    const ground = node.closest('[data-ground]');
    const [mine, its] = [node.getBoundingClientRect(), ground.getBoundingClientRect()];
    return { node, id: node.dataset.fly, x: mine.left - its.left, y: mine.top - its.top, wide: mine.width, high: mine.height, ground, home: node.parentNode };
  });
  const before = new Map(all().map((one) => [one.id, one]));
  const [held, key] = ['fly', 'key'].map((name) => document.activeElement?.closest(`[data-${name}]`)?.dataset[name]);
  const wide = innerWidth;
  work();
  if (!before.size || flying.wide !== wide) {
    flying.wide = wide;
    return;
  }
  for (const { node } of before.values()) node.getAnimations().forEach((one) => one instanceof CSSTransition || one.cancel());
  const after = all();
  const there = new Set(after.map((one) => one.id));
  if (!still()) for (const was of before.values()) if (!there.has(was.id) && !was.node.isConnected) leave(was);
  for (const { node, id, x, y } of after) {
    const was = before.get(id);
    if (held === id && adrift()) {
      const its = [...node.querySelectorAll('button')];
      focus(its.find((one) => one.dataset.id === key) || node.querySelector('.aim') || its[0] || node);
    }
    if (still()) continue;
    if (!was) node.animate([{ opacity: 0, scale: 0.8 }, { opacity: 1, scale: 1 }], { duration: 260, easing: 'ease-out' });
    else if (Math.hypot(was.x - x, was.y - y) > 1) {
      node.animate([{ translate: `${was.x - x}px ${was.y - y}px`, zIndex: 3 }, { translate: '0 0', zIndex: 3 }], { duration: 700, easing: getComputedStyle(node).getPropertyValue('--spring') });
    }
  }
}
