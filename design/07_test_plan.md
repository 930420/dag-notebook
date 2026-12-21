# 07　Acceptance and state machine test plan (`pytest`)

**Option B · Graph-Based Experimenters’ Notebook**　|　Joint design draft 1.8　|　20 December 2026

Every row maps to a use case, rule or guard in [01_problem_brief.md](01_problem_brief.md), [02_use_cases.md](02_use_cases.md) and [05_state_diagram.puml](05_state_diagram.puml). Core scope covers 46 domain and 9 infrastructure rows. The three historical IDs reserved in the deferred appendix are excluded from V1.8 execution. These are specifications for future pytest tests. Test rows are independent. Test actions use shorthand with the active project, node ID and supplied clock implicit unless stated. Use fresh copies of the named setup only, never the output of a previous test. Compare fractional results with pytest.approx.

## Common fixtures

`tests/` imports only from `src/domain/` plus the fakes below. No domain test touches the real file system or the system clock.

* `InMemoryNotebookRepository` keeps detached saved graphs (and revisions only in deferred mode) in memory, counts `save` calls and raises `PersistenceError` once when `fail_next_save = True`.
* Times: `T0 = 2026-12-15T10:00+08:00`, `T1 = T0 + 1 h`, `T2 = T0 + 2 h`. Use consecutive later hours T3, T4 and T5 as needed.
* Project `svm-lab` named “SVM Lab”.
* `E001` “SOM + SVM” `{kernel: "rbf", C: 1}`; `E002` “K-Means + SVM” `{kernel: "rbf", C: 10}`; `E003` “GMM + SVM” `{kernel: "rbf", C: 5}`, all created independently at `T0`.
* Status steps written as `start(T)`, `complete(metrics, T)`, `abandon(T)`, `reopen(T)` mean `change_status("svm-lab", id, StatusAction.START / COMPLETE / ABANDON / REOPEN, metrics, T)`. Pass None for non-completion metrics. Optional units follow T on completion.
* `E004` = `branch_node(source_id=E001, parent_ids={E001, E002}, labels={E002: "C"}, title="SOM + SVM", overrides={}, notes="", now=T0)`. This is the E004 fixture. It includes E001–E003. Its only edges are E001 → E004 (solid) and E002 → E004 (dashed).

## Domain acceptance tests (`tests/`)

| Test ID | UML Source | Setup (Given) | Action (When) | Expected Outcome (Then) |
|---|---|---|---|---|
| **TC-01** | UC-01 2a, BR-01 | Empty service | `create_project("svm-lab", "SVM Lab", T0)` | Graph has no nodes and `next_seq == 1`; `save` called once with `now == T0` |
| **TC-02** | UC-01 2a, BR-01 | `svm-lab` exists | `create_project` with `"SVM Lab"`, `"svm-lab"`, and `("p2", "  ")` | Each raises `InvalidInputError`; one project; no further `save` |
| **TC-03** | UC-01 main, 1b, §5 | Repository holds `svm-lab` (valid) and `bad` where `E002.parent_ids == ["E009"]` | `restore()` | `svm-lab` opens with rebuilt `child_ids`; `report.diagnostics` has one `LoadDiagnostic` naming `bad`, `E002.md` and the missing parent; `open_project("bad")` and `create_node("bad", ...)` raise `PersistenceError`; no `save` for `bad` |
| **TC-04** | UC-01 1b, BR-03 | Project `loop` with `E001.parent_ids == ["E002"]` and `E002.parent_ids == ["E001"]` | `restore()` | `loop` is isolated and the report mentions the cycle; other projects remain available |
| **TC-05** | UC-01 1a | Empty repository | `restore()` | No projects and no diagnostics |
| **TC-06** | UC-02 1a, BR-02 | `svm-lab` | `create_node(..., "SOM + SVM", {kernel: "rbf", C: 1}, "", T0)` | Receipt ID `E001`; `PLANNED`; `results == draft_results == {}`; `copied_from_id is None`; `parent_ids == []`; `created_at == updated_at == T0`; `executed_at is None`; no warnings |
| **TC-07** | UC-02 3a, BR-02 | `svm-lab` | `create_node` with title `"  "`; parameters `{"": 1}`, `{"use_bn": True}`, `{"lr": nan}`, `{"lr": inf}`, `{"layers": [1, 2]}`, `{"x": None}` | Each raises `InvalidInputError`; no node; `next_seq == 1`; no `save` |
| **TC-08** | UC-02 main, BR-04, BR-05, BR-13 | E001–E003 | Create `E004` (fixture) | `E004.parameters == E001.parameters` but is a separate object; `copied_from_id == "E001"`; `parent_ids == ["E001", "E002"]`; `link_labels == {"E002": "C"}`; empty results and notes; warnings contain TITLE and PARAMETERS, each naming `E001`; both parents keep their content, status and timestamps, and each child_ids index gains E004 exactly once |
| **TC-09** | UC-02 1b | E001–E003 | Branch with `source=E001, parents={E002}`; then with `parents={E001, E999}` | First raises `InvalidInputError` (source outside parents); second raises `UnknownEntityError`; no node created; `next_seq` unchanged |
| **TC-10** | BR-04 | E001 | Branch from E001 with `overrides={C: 100}` | Child `C == 100`; `E001.C == 1`; later `update_node` on E001 (still planned) changes only E001 |
| **TC-11** | UC-02 4a, BR-05 | `X` with `{}`, `Y` with `{a: 1, b: 2}` | Create `Z` with `{}`, then `W` with `{b: 2, a: 1}` | `Z` gets no PARAMETERS warning; `W` gets PARAMETERS naming `Y` |
| **TC-12** | UC-02 3b, BR-15 | Only key in project is `learning_rate` | `suggest_keys("lea")`, `("LEA")`, `("LR")`, `("")` | `["learning_rate"]`, `["learning_rate"]`, `[]`, `[]` |
| **TC-13** | UC-03 main, §4 | E001 `PLANNED` | `start(T0)`; `update_node` with `draft_results={F1: 0.6}`; `complete(metrics={F1: 0.6}, T1)` | `IN_PROGRESS`, then `COMPLETED`; `results == {F1: 0.6}`; `draft_results == {}`; `executed_at == T1` |
| **TC-14** | UC-03 1a, Q11 | E002 `PLANNED` | `complete({F1: 0.32}, T1)` | `COMPLETED` directly |
| **TC-15** | UC-03 3a, G1, BR-07 | E001 `IN_PROGRESS` | `complete` with `{comment: "better"}`, `{F1: "0"}`, `{}`; then `{F1: True}`; then `{F1: 0}` | First three raise `MissingResultsError`; `{F1: True}` raises `InvalidInputError`; state unchanged and no `save` for all four; `{F1: 0}` succeeds |
| **TC-16** | UC-03 3b, §4 | Nodes in each state | `start` on IN_PROGRESS, COMPLETED, ABANDONED; `complete` on COMPLETED, ABANDONED; `abandon` on COMPLETED, ABANDONED; `reopen` on PLANNED, IN_PROGRESS | Each raises `InvalidStateTransitionError`; status, `updated_at` and `executed_at` unchanged |
| **TC-17** | G2, BR-08 | One `COMPLETED` and one `ABANDONED` node | `update_node` with new notes on each | Both raise `NodeLockedError`; content unchanged |
| **TC-18** | UC-03 4a, D1, BR-08 | E004 completed with `{F1: 0}` at `T1` | `reopen(T2)`; patch `draft_results={F1: 0.2}`; patch parameters; patch title; `complete({F1: 0.2}, T2)`; `reopen(T3)`, `abandon(T4)`, `reopen(T5)`, patch parameters | After reopen: `PLANNED`, `results == {}`, `draft_results == {F1: 0}`, `executed_at == T1`. Draft patch succeeds. Parameter and title patches raise `NodeLockedError`. After completion `results == {F1: 0.2}` and `executed_at == T1`. Final edit raises `NodeLockedError`, status is PLANNED, draft F1 is 0.2 and executed_at is still T1 |
| **TC-19** | G4, §4 edit guard | E003 `PLANNED` with `draft_results={F1: 0.1}` | Patch `parameters={C: 6}` without confirmation; then with `confirm_clear_draft=True` | First raises `ConfirmationRequiredError` and changes nothing; second sets `C == 6` and clears the draft |
| **TC-20** | UC-03 2a, Q13, Q18 | E003 `IN_PROGRESS` with a draft | `abandon(T1)`; `reopen(T2)`; `start(T2)` | `ABANDONED` keeps draft and notes; then `PLANNED`, then `IN_PROGRESS`; no reason needed |
| **TC-21** | UC-04 main, BR-13, BR-18 | E001–E003 | `add_link(E002, E003, "C", T0)` | `E003.parent_ids == ["E002"]`; `E003.link_labels == {"E002": "C"}`; `E003.copied_from_id is None`; `E003.C == 5`; `"E003" in E002.child_ids` |
| **TC-22** | UC-04 2a, G3, BR-03 | E004 fixture with both incoming edges | `add_link(E004, E001)`; `add_link(E002, E002)`; `add_link(E002, E004)` again | First two raise `CycleDetectedError`; third raises `InvalidInputError`; edges unchanged; no `save` |
| **TC-23** | UC-04 1a, BR-09, BR-13 | E004 from fixture | `remove_link(E001, E004, T1)`; then `add_link(E001, E004, "", T1)` | After unlink `copied_from_id is None` and `parent_ids == ["E002"]`; after relink `parent_ids == ["E002", "E001"]` and `copied_from_id` **stays** `None` (dashed); parameters unchanged; `remove_link` on a missing edge raises `InvalidInputError` |
| **TC-24** | UC-04 1b, D4, BR-09 | E004 fixture plus dashed E002 → E003 added here, E001 completed `{F1: 0.6}` and E004 completed `{F1: 0}` | `preview_delete(E001)`; `delete_node(E001, confirmed=False, T1)`; `delete_node(E001, confirmed=True, T1)`; then create a node | `DeleteImpact(target_id="E001", children=["E004"], promoted=["E004"], new_roots=[])` (E004 keeps dashed parent E002). Unconfirmed call raises `ConfirmationRequiredError` and changes nothing. After deletion E001 is gone; E004 has `copied_from_id is None`, `parent_ids == ["E002"]`, `C == 1`, `results == {F1: 0}`, unchanged `executed_at` and lock; E002 → E003 remains. The new node gets `E005` |
| **TC-25** | UC-04 2b | `svm-lab` and `other` | `add_link(E001, E999)`; add a link naming a node that exists only in `other` | Both raise `UnknownEntityError` |
| **TC-26** | UC-04 1c, BR-18 | E004 fixture | `set_link_label(E002, E004, "Related: C", T1)`; `set_link_label(E001, E004, "x", T1)`; `remove_link(E002, E004, T1)` | First updates the label; second raises `InvalidInputError` (solid edges carry no label); after removal `"E002" not in E004.link_labels` |
| **TC-27** | UC-05 main, BR-10 | E004 fixture, explicit unit ratio for all F1 values. E001 `{F1: 0.6}` and E004 `{F1: 0}` complete; E003 has `draft_results={F1: 0.9}` | `SearchQuery(text="rbf", statuses={COMPLETED}, parameter_ranges={C: (1, None)}, result_ranges={F1: (0, None)}, result_units={F1: "ratio"})`; `SearchQuery(text="0.9")`; `SearchQuery(result_ranges={F1: (0.5, None)}, result_units={F1: "ratio"})`; `SearchQuery()` | `["E001", "E004"]`; `["E003"]` (drafts are keyword-searchable); `["E001"]` (drafts fail thresholds); every node in numeric ID order |
| **TC-28** | UC-05 2a, BR-10 | — | `SearchQuery(parameter_ranges={C: (10, 1)})`, `{C: (nan, None)}`, `{C: ("a", None)}` then `validate()` | Each raises `InvalidInputError` |
| **TC-29** | UC-06 main, BR-11, BR-19 | E004 fixture. Complete E001 with F1=0.6 ratio and E004 with F1=0 ratio. E002 remains planned | `compare(base=E001, targets=[E002, E004])` | `columns == ["E001", "E002", "E004"]`; F1 row `cells == [0.6, None, 0]`, `deltas == [None, -0.6]`; C row `differs == [True, False]` (E002 C = 10, E004 C = 1) |
| **TC-30** | UC-06 1a, BR-11 | E004 fixture | `compare(E001, [])`, `(E001, [E001])`, `(E001, [E002, E002])`, `(E999, [E002])` | First three raise `InvalidInputError`; last raises `UnknownEntityError` |
| **TC-31** | BR-11 | Parameter maps `A {x: 1}`, `B {x: "1"}`, `C {}` and `D {x: 0}` | `compare(A, [B, C, D])` | Row `x`: `cells == [1, "1", None, 0]` and `differs == [True, True, True]` (text “1” ≠ 1, missing ≠ 0) |
| **TC-32** | BR-17, D10 | E004 fixture. Replace E002 parameters with `{K: 3, C: 10, Gamma: 0.01}`; E005 branched from E002 with `{K: 5, C: 100}` | `changes(E002, E005)`; set E002 `C = 20`; `changes` again | First returns `ParameterChange`s `(C, CHANGED, 10, 100)`, `(K, CHANGED, 3, 5)`, `(Gamma, UNCHANGED, 0.01, 0.01)`; then `C` becomes `(C, CHANGED, 20, 100)`; `E005.parameters["C"]` stays 100 |
| **TC-33** | BR-16 | `svm-lab` | `set_project_notes("Dataset: SECOM", T1)`; branch from E001; `SearchQuery(text="SECOM")` | Project notes saved; no node changed; branched child has empty notes; search returns `[]` |
| **TC-34** | BR-12 | `svm-lab` with E001; `fail_next_save = True` | `create_node(..., "x", {}, "", T1)`; then the same call again | First raises `PersistenceError`; published graph still has one node and `next_seq == 2`; second call succeeds with `E002` |
| **TC-35** | BR-12 | Acceptance data | `search`, `compare`, `preview_delete`, `inspect`, `graph_summary`, `open_project` | `save` count unchanged |
| **TC-36** | §5, BR-02, BR-06 | Records with `status: "DONE"`, `parameters: {C: true}`, `copied_from_id: "E002"` while `parent_ids == []` | `ExperimentNode.from_record(record)` for each | Each raises `InvalidInputError`; a valid `to_record()` output round-trips with all persisted fields equal. Verify child_ids only after graph.rebuild_links() |

## Core regression tests added in V1.8

| Test ID | Source | Setup | Action | Expected |
|---|---|---|---|---|
| **TC-39** | UC-03, BR-20 | Same project F1 saved as ratio twice and % once, recall as points. Another project uses F1 in basis points | Ask for F1 with empty prefix, `RA` and `x`, then enter a custom unit | [“%”, “ratio”], [“ratio”], [] respectively. Custom label accepted. No automatic selection or cross-project suggestions |
| **TC-40** | UC-06, BR-19 | Completed F1 baseline 0.32 ratio. Targets 0.41 ratio, 41 %, 0 ratio, 0.32 with no unit | Compare all four and reverse the first pair | Deltas [+0.09, None, −0.32, None]. Reasons [None, unit_mismatch, None, missing_unit]. Preserve raw cells and units. Reversal gives −0.09 |
| **TC-41** | BR-07, BR-19 | Complete two runs with F1=0 and F1=1 without units | Compare, then compare 32 % with 41 % on a separate pair | First gives missing_unit, no delta. Second gives +9 percentage points. Zero remains numeric |
| **TC-42** | BR-20, G1 | A planned node with an existing draft | Complete with units for a missing key, text result, empty label or numeric label. Try `" ms "` and `"MS"` on separate valid numeric runs | Invalid mappings raise InvalidInputError before saving. Draft remains. Valid labels store ms and MS and do not match |
| **TC-43** | UC-03 4a, G4 | Completed F1=0.41 ratio | Reopen. Edit notes only. Correct to 41 % and complete. Separately change a never-completed plan’s parameters with a saved draft and confirmation | Reopen moves the value and unit to drafts. Note edit preserves both. Correction replaces both official maps and clears drafts. Confirmed parameter change clears both draft maps |
| **TC-44** | BR-08, BR-12 | Create and complete a run from caller-owned maps | Modify inputs and nested collections in inspect, open_project, restore and change_status outputs. Create two empty queries | Mutations are blocked or detached. Subsequent reads and saved data unchanged. Query collections independent |
| **TC-45** | BR-10 | F1 values 0.8 ratio, 80 %, 0.9 unspecified, draft 0.95 ratio | Apply F1 ≥ 0.5 with ratio, then %, then None. Omit selector entirely | Each valid filter finds just its matching official record. Missing selector raises InvalidInputError |
| **TC-46** | BR-12, D6 | Core fake. Empty service | Create project, create two nodes, link, label, unlink, edit project notes and delete a node with confirmation | Every save gets caller time, returns None and creates no revision. Link operations preserve node content timestamps. Startup reload preserves the deletion |
| **TC-47** | UC-06, BR-19 | Completed baseline F1=0.6 ratio. Compare a draft, a completed run with only recall and a completed run with textual F1 plus numeric recall | Compare all three targets | F1 reasons are unfinished, missing_value and non_numeric. No deltas. Text remains visible, draft hidden |
| **TC-48** | UC-01, BR-12 | Bad project with source outside its parents and one healthy project | Load. Attempt to recreate the bad project ID, then save notes in the healthy project | PersistenceError for blocked ID, no writes to damaged data. Healthy project saves normally |

## Guard mutation table

Commenting out any guard must fail at least one test (instructor audit).

| Guard removed | Failing tests |
|---|---|
| G1 finite numeric metric | TC-15 |
| G2 read-only content | TC-17, TC-18 |
| D1 parameter and title lock after first completion | TC-18 |
| G3 cycle check | TC-22, TC-04 |
| G4 draft-clear confirmation | TC-19 |
| Transition table | TC-16 |
| Delete confirmation | TC-24 |
| Matching explicit units | TC-40, TC-41, TC-42 |
| Result threshold unit selection | TC-45 |

## Infrastructure tests (`tests_infrastructure/`, `tmp_path`)

| Test ID | Subject | Action | Expected |
|---|---|---|---|
| **TI-01** | Round trip | Save the acceptance project, then load it with a new repository | `nodes/E004.md` matches the §5 example layout; `yaml.safe_load` parses the frontmatter; body equals notes; types and timezone-aware timestamps survive; `child_ids` rebuilt |
| **TI-02** | Duplicate YAML key | Write a node file with `C` twice | `load_all` isolates the project and the report names the file and the duplicate key |
| **TI-03** | Filename/ID mismatch | Rename `E002.md` to `E007.md` | Project isolated with a diagnostic |
| **TI-04** | Rollback | Make the second file replacement fail during `save` | `PersistenceError`; every original file is restored |
| **TI-05** | Missing root | `load_all` on an empty `tmp_path` | Empty report |
| **TI-07** | Core storage | Save a project with completed and draft metrics with custom units. Restart. Read a valid older file without either unit map | Both maps round-trip. No history directory created. Old metric unit stays unspecified and file bytes remain unchanged on read |
| **TI-08** | Corruption | Independently inject a source outside parents, unit on text, repeated unit key, cycle and a missing parent into different fixtures | Named project, file and cause in each diagnostic. Damaged bytes unchanged. A second valid project remains usable |
| **TI-09** | Failed rollback | Inject a failed replacement and failed rollback, then restart with an incomplete transaction marker | Error has requires_isolation=True, no success, affected project blocked against writes, remaining projects usable |
| **TI-10** | Core deletion | Delete E002 with solid child E005 and another dashed parent E003 → E005. Reload | E005 keeps results, units, parameters and E003 link, becomes main and has no automatic baseline. No history or undo |

## Manual checks in NiceGUI

1. Open the notebook with one invalid project. Read the file, cause and next step in the error message. Open a valid project. Verify that no history control appears.
2. Enter F1 in the inspector, choose a suggested unit, try custom text, then leave it blank. Inspect the three-target example in UC-06. The dash includes a reason and no difference appears on the DAG.
3. Preview a deletion with both solid and dashed children. Verify the warning about no undo. Cancel first, then confirm on disposable data and reload.

## Appendix • Deferred D6 acceptance scenarios

These reserved V1.7 identifiers document future behavior only. Do not generate tests or snapshots for this appendix during the core build.

| Reserved ID | Rule | Setup | Action | Expected |
|---|---|---|---|---|
| **TC-37** *Deferred* | BR-14 | Empty repository with D6 enabled | Create a project and two nodes. Reject a fourth command | Three revisions with supplied times and no fourth version |
| **TC-38** *Deferred* | UC-01 3a/3b, BR-14 | D6 enabled. Rebuild E004 fixture, add dashed E002 → E003 locally. Record version V, delete E001, then create E005 | Preview V, cancel, then confirm V | Preview adds E001 and its solid edge, removes E005. Cancel changes nothing. Restore returns both dashed edges and the solid edge. New revision records restored_from=V, earlier versions remain and next_seq is 6 |
| **TI-06** *Deferred* | Snapshots | D6 enabled | Save twice | `history/<version_id>/` holds both snapshots with `_revision.md`; `load_version` returns the first |
