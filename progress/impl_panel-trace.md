# FEAT-013: which tests defend each requirement (T26)

From `./.agents/bootstrap.sh trace --feature-id FEAT-013`, which lists every test by its name. The number is how many
tests of the file name the requirement.

| R | Tests, in `tests/` |
|---|---|
| R1 | `test_panel_page.py` (3), `test_panel_server.py` (4) |
| R2 | `test_panel_list.py` (2) |
| R3 | `test_panel_list.py` (5), `test_panel_server.py` (1) |
| R4 | `test_panel_documents.py` (1), `test_panel_framework.py` (1), `test_panel_history.py` (1), `test_panel_safe.py` (8), `test_panel_server.py` (2) |
| R5 | `test_panel_history.py` (7), `test_panel_read.py` (12), `test_panel_server.py` (1) |
| R6 | `test_panel_model.py` (4) |
| R7 | `test_panel_framework.py` (4), `test_panel_server.py` (1) |
| R8 | `test_panel_model.py` (7), `test_panel_now.py` (9), `test_panel_server.py` (1) |
| R9 | `test_panel_measures.py` (2), `test_panel_model.py` (3), `test_panel_now.py` (1), `test_panel_sums.py` (1), `test_panel_swarm.py` (1) |
| R10 | `test_activity.py` (5), `test_activity_file.py` (6) |
| R11 | `test_activity.py` (1), `test_activity_format.py` (5), `test_panel_history.py` (3) |
| R12 | `test_activity.py` (1), `test_activity_reports.py` (2) |
| R13 | `test_agent_events.py` (19) |
| R14 | `test_panel_now.py` (2), `test_panel_server.py` (1), `test_panel_swarm.py` (9), `test_panel_team.py` (4) |
| R15 | `test_panel_history.py` (2), `test_panel_model.py` (1), `test_panel_read.py` (3) |
| R16 | `test_panel_measures.py` (9), `test_panel_server.py` (1), `test_panel_sums.py` (6) |
| R17 | `test_activity_reports.py` (6), `test_activity_reports_check.py` (5), `test_activity_reports_safe.py` (10), `test_panel_measures.py` (5), `test_panel_sums.py` (5) |
| R18 | `test_panel_server.py` (1), `test_panel_sums.py` (5) |
| R19 | `test_panel_page.py` (3), `test_panel_server.py` (4) |
| R20 | `test_panel_now.py` (2), `test_panel_page.py` (8), `test_panel_team.py` (1) |
| R21 | `test_panel_texts.py` (6) |
| R22 | `test_panel_documents.py` (8), `test_reports.py` (15) |
| R23 | `test_panel_documents.py` (5), `test_panel_markdown.py` (9) |
| R24 | `test_panel_server.py` (1), `test_panel_swarm.py` (2), `test_panel_team.py` (1) |
| R25 | `test_agent_turns.py` (15), `test_panel_swarm.py` (4), `test_panel_team.py` (1) |
