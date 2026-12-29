// The time of a view, played, moved by hand and by keyboard, and the projects that it shows: what the line and the agents share.
import { adrift, chip, el, focus, icon, press, still } from './draw.js';
import { learn, say } from './text.js';

const [WHOLE, STEP, STEPS] = [45, 900, 50]; // seconds that all of it takes; without movement, milliseconds of a step, and steps
const KEYS = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, PageDown: -10, PageUp: 10, Home: -Infinity, End: Infinity };

/** What app.js gives to the views: `get` asks the server and gives null when it cannot, `draw` draws it all again and `ask` asks for the data now. */
export const page = {};

/** The views of other modules, by name: {draw, ask, stop, acts}, as those of app.js, which runs after their files. */
export const plugged = {};
export function plug(name, view, words) {
  learn(words);
  plugged[name] = view;
}

/** What a view without its data says. */
export const waiting = () => say(page.stopped?.() ? 'read.failed' : 'live.reading');

/** The time that is `step` of them after `at` in a list, or null past the last. */
export function stepped(times, at, step) {
  if (Math.abs(step) === Infinity) return step > 0 ? null : times[0] ?? null;
  const next = step > 0 ? times.findIndex((one) => one > at) : times.findLastIndex((one) => one < at);
  if (next < 0) return step > 0 ? null : times[0] ?? null;
  return times[Math.max(0, next + step - Math.sign(step))] ?? null;
}

/** The time of a view, its chosen projects and what is picked. `shown()`: {first, end, live, events (sorted times), at (when it opens, if
 * that is not now), x and t (from a time to its place from 0 to 1, and back)}. `skip` can move on a time without anything to see. */
export function clockwork(view, shown, skip = (to) => to) {
  let frame = null;
  let timer = null;
  const it = { at: null, playing: false, picked: null, chosen: new Set(), stop, go }; // `at` null is now
  function stop() {
    it.playing = false;
    cancelAnimationFrame(frame);
    clearTimeout(timer);
  }
  function go(to) {
    const { first, end, live } = shown();
    const last = to === null || to >= end;
    if (last) stop();
    it.at = last ? (live ? null : end) : Math.max(first, to);
  }
  function start() {
    const { first, end, events, x, t } = shown();
    const passed = () => events.findLastIndex((one) => one <= it.at);
    if (it.at === null || it.at >= end) it.at = first;
    it.playing = true;
    let [last, before, waited] = [performance.now(), null, 0];
    const step = () => {
      go(stepped(events, it.at, Math.ceil(events.length / STEPS) || 1));
      if (it.playing) timer = setTimeout(step, STEP);
      page.draw();
    };
    const move = (now) => {
      const seconds = Math.min(0.1, (now - last) / 1000);
      last = now;
      waited += seconds;
      go(skip(t(x(it.at) + seconds / WHOLE)));
      if (it.playing) frame = requestAnimationFrame(move);
      // Only the mark moves until something happens.
      if (it.playing && passed() === before && waited < 0.3) document.getElementById(`${view}-head`)?.style.setProperty('--x', x(it.at));
      else {
        [before, waited] = [passed(), 0];
        page.draw();
      }
    };
    if (still()) timer = setTimeout(step, STEP / 3);
    else frame = requestAnimationFrame(move);
  }
  it.acts = {
    [`${view}-choose`]: ({ root }) => {
      if (!root) it.chosen.clear();
      else if (!it.chosen.delete(root)) it.chosen.add(root);
    },
    [`${view}-pick`]: ({ id }) => {
      it.picked = it.picked === id ? null : id;
      queueMicrotask(() => { // once it is drawn: what was asked for comes to sight, and the focus back
        const node = document.querySelector(it.picked ? '.aside h2' : `[data-ground] [data-id="${CSS.escape(id)}"]`);
        if (innerWidth < 1392) node?.scrollIntoView({ block: 'center', behavior: still() ? 'auto' : 'smooth' });
        if (adrift()) focus(node);
      });
    },
    [`${view}-play`]: () => (it.playing ? stop() : start()),
    [`${view}-now`]: () => go(null),
    [`${view}-slide`]: ({ to, step }) => {
      stop();
      go(step ? stepped(shown().events, it.at ?? shown().at ?? Infinity, step) : to >= 1 ? null : shown().t(to));
    },
  };
  it.has = (project) => !it.chosen.size || it.chosen.has(project.root);
  it.pick = (id, given, ...children) => press(`${view}-pick`, { 'data-id': id, 'aria-pressed': it.picked === id, ...given }, children);
  it.back = (words) => it.pick(it.picked, { class: 'back', 'aria-pressed': null }, icon('back'), say(words));
  /** One button for each project, with the number that `badge` gives, and one for all of them. */
  it.chips = (projects, badge) => projects.length > 1 && el('div.chips', { role: 'group', 'aria-label': say('choose') }, [null, ...projects].map((one) => {
    const on = one ? it.chosen.has(one.root) : !it.chosen.size;
    return chip(`${view}-choose`, on, { 'data-key': one?.root || '', 'data-root': one?.root }, one ? one.name : say('all'),
      one && badge?.(one) > 0 && el('b', el('i.dot'), badge(one), el('span.heard', ' ', say('choose.now'))));
  }));
  it.bar = (label, value, at, drawing, live = it.at === null) => el('section', { class: `player ${view}`, 'aria-label': label },
    press(`${view}-play`, { class: 'play', 'aria-label': say(it.playing ? 'play.pause' : 'play.play') }, icon(it.playing ? 'pause' : 'play')),
    el('div.strip', drawing, el('i', { id: `${view}-head`, class: 'at', look: { '--x': at } }),
      el('input', { type: 'range', min: 0, max: 1000, step: 'any', value: Math.round(at * 1e5) / 100, 'data-slide': `${view}-slide`, 'aria-label': label, 'aria-valuetext': value })),
    chip(`${view}-now`, live, {}, say('now')));
  return it;
}

/** Listens to every bar: `acts[name]({ to })` when it is moved, `acts[name]({ step })` for a key, which goes from event to event. */
export function slides(acts) {
  const tell = (event, said) => {
    const name = event.target.dataset?.slide;
    if (!name || !said) return;
    event.preventDefault();
    acts[name](said);
    page.draw();
  };
  document.addEventListener('input', (event) => tell(event, { to: event.target.value / 1000 }));
  document.addEventListener('keydown', (event) => tell(event, KEYS[event.key] && !event.metaKey && !event.altKey && !event.ctrlKey && { step: KEYS[event.key] }));
}
