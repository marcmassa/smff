# FEAT-027, phase 4 — The movement (T8, T9)
Tests, in `tests/bun/rs-page-move.test.js` (real Chrome; the animations are paused, so no test depends on the speed of the machine):
- R8 side, 450 ms, mark of the bar; R9 nothing at rest -> "a view comes from its side in at most 450 ms…"
- R8 data in the middle, focus and position, what waits moves from where it was -> "data that comes in the middle waits…"
- R8 a press or a key in the middle -> "a press or a key in the middle ends the movement…"; R9 -> "with less movement, or in a browser without it…"
- R8 the map that grows, only its contract, with maps made by the test -> "the map of a project is one thing in both views…"
For phase 5, the map that grows (`move.js`):
- Put `data-grow="<root of the project>"` on the small map in Projects and on the large one in Architecture. Nothing else names them: no CSS.
- `grow(root)`, exported by `move.js`: call it in the act of the small map BEFORE `location.hash` changes to `#secret/modules`. The way back
  needs no call while Architecture has one `data-grow`. It works only between `projects` and `modules` (`MAPS`).
- The large map has to be in the first draw of Architecture. If it waits for `/map`, there is nothing to grow into: keep the answer that
  Projects already has, and draw from it.
- During a movement `:root[data-moves=on]` turns off the CSS transitions inside `#view`, and `draw` waits. An animation of
  `map.css` that starts when the map appears has to end within .45s, or start only without `data-moves`.
- After a change of view `page.draw()` draws one frame later: what looks for an element of the new view must not do it at once.

Decisions:
- The bar is not captured: the movement is clipped below it, so its links get their presses. What is captured gets none (Chrome gives the
  press to `html`), so `listen` ends the movement and gives the click to what is under the pointer.
- With a sheet open, or the page hidden, the change is immediate: the movement would be drawn over the sheet.
- A view that asks for its own data enters with "Reading" the first time and is filled at the end, up to .4s later: the spec has data wait.
- `flying` is not used when the view changes. `create` lost its focus (it looks for its title in the next frame): `paint` gives it (no test).
- What leaves the list of what waits goes at once, and the others glide. A ghost of it needs `flying` (`draw.js`, of phase 5).
- No list of files needed `move.js`: `rs/panel/build.rs` embeds the folder.
- `test_rs_page.sh` calls bun twice: `rs-page.js` opens one Chrome in each process. Less movement is given to the page by its `matchMedia`.
