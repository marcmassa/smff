# FEAT-018: which tests defend each requirement (T13)

From `./.agents/bootstrap.sh trace --feature-id FEAT-018`, which lists every test by its name. The number is how many tests of the file name
the requirement.

| R | Tests, in `tests/` |
|---|---|
| R1 | `test_panel_add.py` (1), `test_panel_adding.py` (3), `test_panel_look.py` (3), `test_panel_traps.py` (1) |
| R2 | `test_panel_add.py` (1), `test_panel_adding.py` (1), `test_panel_look.py` (1), `test_panel_search.py` (1) |
| R3 | `test_panel_add.py` (5), `test_panel_adding.py` (1) |
| R4 | `test_panel_add.py` (1) |
| R5 | `test_panel_look.py` (3), `test_panel_traps.py` (1) |
| R6 | `test_panel_add.py` (1), `test_panel_adding.py` (2), `test_panel_search.py` (2) |
| R7 | `test_panel_adding.py` (1), `test_panel_search.py` (3), `test_panel_traps.py` (1) |
| R8 | `test_panel_search.py` (2) |
| R9 | `test_panel_adding.py` (1), `test_panel_search.py` (3), `test_panel_traps.py` (1) |
| R10 | `test_panel_add.py` (5), `test_panel_adding.py` (1), `test_panel_search.py` (1), `test_panel_traps.py` (1) |
| R11 | `test_panel_adding.py` (2), `test_panel_look.py` (1), `test_panel_search.py` (4), `test_panel_traps.py` (1) |
| R12 | `test_panel_add.py` (2), `test_panel_adding.py` (2), `test_panel_list.py` (3) |
| R13 | `test_panel_add.py` (2), `test_panel_adding.py` (1), `test_panel_list.py` (1) |
| R14 | `test_panel_add.py` (1), `test_panel_adding.py` (2), `test_panel_look.py` (4), `test_panel_texts.py` (1), `test_panel_traps.py` (6) |
| R15 | `test_panel_add.py` (5), `test_panel_adding.py` (1) |
| R16 | `test_panel_add.py` (1) |
| R17 | `test_panel_add.py` (1), `test_panel_adding.py` (2), `test_panel_list.py` (1) |
| R18 | `test_panel_adding.py` (2), `test_panel_look.py` (1) |
| R19 | `test_panel_adding.py` (1), `test_panel_look.py` (1), `test_panel_texts.py` (1) |
| R20 | `test_panel_adding.py` (1), `test_panel_look.py` (1), `test_panel_traps.py` (1) |
| R21 | `test_panel_add.py` (3), `test_panel_adding.py` (2), `test_panel_list.py` (4), `test_panel_traps.py` (4) |
| R22 | `test_panel_add.py` (1), `test_panel_adding.py` (1), `test_panel_list.py` (5), `test_panel_traps.py` (2) |
| R23 | `test_panel_add.py` (1), `test_panel_list.py` (3) |
| R24 | `test_panel_look.py` (1), `test_panel_search.py` (1), `test_panel_texts.py` (1), `test_panel_traps.py` (1) |
| R25 | `test_panel_page.py`, `test_panel_texts.py` (by hand: the size of the module) and the count of lines of the core in `test_modules.sh` |
| R26 | `test_panel_adding.py` (1) |
