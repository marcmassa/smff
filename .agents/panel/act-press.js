// When a press on the confirmation of act.js is a yes: once it has been drawn, still and without a press for a while.
const STILL = 1000; // milliseconds
let ripe = Infinity; // since when a press is a yes
let [held, wait, draws] = [false, null, null]; // whether something is pressed; the wait that counts; what draws a confirmation

export const counts = () => performance.now() >= ripe;
export const waits = () => ripe === Infinity;

/** Begins the wait again; without `draw`, there is no confirmation. */
export function hold(draw) {
  const mine = {};
  [wait, ripe, draws] = [mine, Infinity, draw];
  if (!draw) return;
  requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(() => {
    if (wait !== mine || held) return;
    ripe = performance.now();
    draw();
  }, STILL)));
}

function moved() {
  if (!draws) return;
  hold(draws);
  draws();
}

/** Any press. One of a double press, or made too soon, begins the wait again. The end of a key with Cmd on macOS, or of a press for
 * a menu, is never told. */
function felt({ type, key, metaKey, detail, timeStamp }) {
  if (key && !['Enter', ' '].includes(key) && !(key === 'Meta' && type === 'keyup')) return;
  held = type === 'pointerdown' || (type === 'keydown' && !metaKey);
  if (timeStamp < ripe || detail > 1) moved();
}

export function listen() {
  for (const kind of ['pointerdown', 'pointerup', 'pointercancel', 'contextmenu', 'keydown', 'keyup', 'click']) addEventListener(kind, felt, true);
  addEventListener('blur', felt);
  addEventListener('resize', moved);
}
