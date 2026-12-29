// A piece of a drawing that the mouse or a pen carries to a place that takes it. A finger scrolls: it presses the piece, whose button does the
// same. The view draws it.
import { page } from './play.js';

const [FAR, NEAR] = [6, 24]; // pixels that a press moves before it carries; and up to which it is still in its place
let from = null; // what was pressed: { id, to, x, y }
let ended = false; // the click that comes after a carry is no press
export let carried = null; // { id, to (the places that take it), over (the one below the pointer, or null; its own place is none), x, y }

export function leave() {
  [from, carried] = [null, null];
}

/** Listens to the whole page. `drop(place, id)` is told of a piece that a place took, or, with null, of one that none can take. */
export function listen(drop) {
  const quit = () => {
    ended ||= Boolean(carried);
    const was = carried;
    leave();
    if (was) page.draw();
    return was;
  };
  addEventListener('pointerdown', ({ target, button, pointerType, clientX: x, clientY: y }) => {
    const piece = button === 0 && pointerType !== 'touch' && target.closest?.('[data-carry]');
    [ended, from] = [false, piece ? { id: piece.dataset.carry, to: (piece.dataset.to || '').split(' ').filter(Boolean), x, y } : null];
  }, true);
  addEventListener('pointermove', ({ buttons, clientX: x, clientY: y }) => {
    if (!from) return;
    if (!(buttons & 1)) { // it was let go outside the window
      quit();
      return;
    }
    const [far, below] = [Math.hypot(x - from.x, y - from.y), document.elementFromPoint(x, y)];
    if (!carried && far < FAR) return;
    const [place, home] = [below?.closest('[data-drop]')?.dataset.drop, far < NEAR || below?.closest('[data-carry]')?.dataset.carry === from.id];
    const [before, over] = [carried, !home && from.to.includes(place) ? place : null];
    carried = { ...from, over, x, y };
    if (!before || before.over !== over) page.draw();
    else for (const [name, at] of [['--x', x], ['--y', y]]) document.querySelector('.ghost')?.style.setProperty(name, `${at}px`);
  }, true);
  addEventListener('pointerup', () => {
    const was = quit();
    if (was && (was.over || !was.to.length)) drop(was.over, was.id);
  }, true);
  addEventListener('click', (event) => {
    if (!ended || !event.detail) return; // a key has none
    ended = false;
    event.stopPropagation();
    event.preventDefault();
  }, true);
  addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && quit()) event.stopPropagation();
  }, true);
  addEventListener('pointercancel', quit, true);
  addEventListener('blur', quit);
}
