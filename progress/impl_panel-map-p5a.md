# FEAT-027, phase 5, T10: Architecture
Tests, in `tests/bun/rs-page-map.test.js` (real Chrome; `/map`, `/modules`, `/agents` and the state of the framework are given in the page):
- R8 -> "the small map of a project grows into the large one…"; R1, R2, R3 -> "a piece lights what it uses…" (also less movement, and a name with HTML)
- R2, R4 -> "a project that declares nothing says so…"; R5 -> "a module is put or taken with its button or a drag…" (also folded moments, icons, 360 and 1920 px)

**The size does not fit when joined.** This part leaves the folder in 363,915 of 368,305 bytes (+28,395; 335,520 before). T11 was at +14,074 when this
was written, so both together are about 378,000: some 9,700 over R10. Nothing dead was found to take out. The five moments are about 9 KB, but R5 keeps them.

For T11 and T12
- To open a piece from another view: `press('map-open', { 'data-root': root, 'data-id': <id of the piece> }, …)`. Without `data-id`, the whole map.
- `map.js` reads of `/agents?day=<today>`: `working`, `pieces[].id`, `given`, `type`, `id`, `feature`. It asks for it with each `/data`, only in Architecture.
- Files: `map.js` (answers kept, places, large and small map), `piece.js` (beside it, problems, the setting to copy), `text-map.js`, `map.css`; `modules.js` is the view.
- `visit` of `rs-page.js` also gives `ask`, the protocol of the browser (size of the window, a drag).
- Still to run once joined: these cases with the real `/map` and `/agents`, and both themes by a test (they were looked at by eye).

Decisions
- One project at a time. So that R9 of FEAT-014 keeps "or of the ones they chose", what is beside a module also offers to put it in, or take it from, all that can.
- A module in the list of the project whose files are all missing is among those that it has, "in part", with Complete.
- Small maps: three requests at a time, only when the last commit or the day changes; one that failed, again after 60 s. The large one is asked for with each `/data`.
- Going towards a link of the bar (pointer or focus) asks once for the data of that view, so that it does not enter with "Reading". Without a pointer it can still.
- What leaves a list (`flying`) fades where it was, for .22 s, out of reach of the keyboard; the next drawing takes it away.
- Where the columns do not fit (112 px a piece), each one becomes rows. A column of more than 8 pieces is parted in two while there is room.
- The areas, their table and their words are gone. No browser test spoke of them, so none was changed or deleted.
- `app.js`, `projects.js`, `style.css` and `index.html` were touched too: the first three are of phase 4.
