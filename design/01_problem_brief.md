# 01　Problem brief for the DAG experiment notebook

**Option B · Graph-Based Experimenters’ Notebook**　|　Joint design draft 1.8　|　20 December 2026

A researcher often changes one hyperparameter and runs a new experiment. A chronological log makes it hard to tell which settings came from which run, which ideas remain untested and which runs differ in just one parameter. This notebook lets one researcher plan experiments, enter results manually and trace their relationships in a directed acyclic graph (DAG).

**Acceptance scenario.** Create E001 (SOM + SVM), E002 (K-Means + SVM) and E003 (GMM + SVM) independently in one project. Each starts its own experiment line with manually entered parameters. Sharing SVM parameter C implies no inheritance. Only E004, a variant of E001, copies its settings.

**Main experiment and root.** A main experiment has no incoming solid edge, whether created independently or promoted after its source was removed. A DAG root has no incoming edge of either kind. E005 can become a main experiment while retaining dashed links.

## 1　Evidence and interview summary

The sources are Option B of *Final Capstone Briefs (Student Handout)* and the interview record *系統分析問答*, summarized in [00_interview.md](00_interview.md). Q01–Q23 follow the questions in order. Q24 denotes the final supplementary statement. The table separates responses from design interpretations. **D** identifies a joint design decision and **A** a provisional assumption. The interview record gives no interviewee name, date or duration.

| Interview | Response summary | Design interpretation | Use cases |
|---|---|---|---|
| Q02, Q03, Q14 | One person records AI programming experiments manually. | The researcher is the only external actor. The notebook does not run training jobs. | UC-01–06 |
| Q04, Q06, Q24 | Record names, custom hyperparameters, manual entries, graph links and notes. Parameters include text and numbers. | Use typed entries for parameters and results. See A1 for graph links. | UC-02, 03 |
| Q05, Q07, Q10 | One tree per project. Isolated experiments and multiple consistent parents are allowed. | Each project owns one DAG. It may have several roots and disconnected components. A strict tree cannot represent multiple parents. | UC-01, 02, 04 |
| Q01, Q08 | Links are editable. Sub-branches survive deletion. | Distinguish unlinking from deleting a node. Both preserve descendants. | UC-04 |
| Q09, Q12 | Parameters appear editable. Warn about repeated names or settings. | Q09 received “Yes” to an either/or question. The brief and D1 define edit rights. Duplicates can be saved. | UC-02, 03 |
| Q11, Q13, Q18 | A plan can go straight to completion and back. Abandoned work can restart without a mandatory reason. | Four states and permitted operations appear in section 4. | UC-03 |
| Q15, Q16 | Completion requires results. Return to planning to correct a completed result or note. | D3 specifies the threshold. D1 protects historical settings. | UC-03 |
| Q17, Q22, Q23 | Autosave records in Markdown only. Keeping the files is sufficient. | One file per node. Restore the notebook’s own files on startup. Arbitrary external imports are out of scope. | UC-01–04 |
| Q19, Q20, Q21 | Search across fields, compare selected nodes and leave contradictions to the researcher. | Show differences and missing values without judging experiments. | UC-05, 06 |

## 2　Scope and joint decisions

The release supports creating and opening projects, inspecting a status-coded DAG, planning and branching experiments, editing content and status, managing links, deleting one node, searching and comparing. Each submitted change saves automatically.

Accounts, collaboration, training, automatic log import, cross-project links and scientific judgments are out of scope. Generative AI may assist future development. Option B’s core operations and tests run offline without a model service or API key.

| Decision | Behavior | Rationale |
|---|---|---|
| D1　Corrections | After first completion, reopening permits corrections to results and notes only. New parameters require a branch. | Keep scores associated with the settings that produced them. |
| D2　Multiple parents | Copy parameters from one designated source. All additional parents contribute links only. | Two parents with different `learning_rate` values cannot overwrite one another through selection order. |
| D3　Completion | Require at least one named finite numeric metric. Zero counts. Additional text is allowed. | A measured zero differs from a missing result. |
| D4　Deletion | For any status, list affected direct children and request confirmation. Remove only the target and its incident edges. | Preserve later experiments and all unrelated links. |
| D5　Link types | Solid edges show direct inheritance. Dashed edges indicate parameters the researcher considers shared or related. Both belong to one DAG. | Distinguish copy sources from related work. |
| D6　Version history (deferred) | V1.8 saves one working copy. No history browser, snapshot creation or undo. | Deliver the core workflow first. A confirmed deletion cannot be undone in the app. |
| D7　Parameter suggestions | Suggest only existing parameter names in the active project. Show nothing if none match. | Reduce inconsistent spelling while allowing custom names. |
| D8　Two note scopes | Project Notes hold shared context. Open the right inspector for Experiment Notes. | Record shared procedures once. |
| D9　Graph summaries | Show changes from the source on nodes and reasons on dashed links. | Read differences without opening every record. |
| D10　Live comparison | Copy once at creation, then compare against the latest saved solid source. A child becomes a main experiment if the source is deleted. | Comparison never synchronizes settings. |
| D11　Choose a baseline | Select one baseline and one or more comparison runs in the right inspector. Show result differences there only. | Compare independently of lineage. |
| D12　Metric units | Suggest units previously entered for this metric in this project or accept a custom unit. Subtract only with the same explicit unit. | F1 recorded as 0.41 on a ratio scale cannot be subtracted directly from 41 percent. |

**Decision status.** The team narrowed Q16 under D1. Q04, Q19 and Q21 inform notes, comparison and interpretation. Line styles, the correction lock, the minimum numeric result, unit checks and release priorities are design decisions. No follow-up approval by the interviewee is claimed. D6 is outside core acceptance. The deferred specification remains for a later release.

## 3　Business rules and invariants

| ID | Verifiable rule |
|---|---|
| BR-01　Identity | Project IDs are locally unique, match `[a-z0-9_-]+` and must be valid platform directory names. Trimmed project names and titles cannot be empty. Each project assigns E001, E002 and so on without reusing deleted IDs. The identity is `(project_id, node_id)`. |
| BR-02　Content | Parameters and results have separate maps. Keys are trimmed, nonblank, case-sensitive and unique per map. Values are text, integers or finite floats. Reject booleans, nulls, nonfinite numbers and containers. Booleans are rejected because Python treats `True` as the integer 1, which would let a flag pass the numeric completion guard (BR-07). Record flags as text, for example `use_bn: "true"`. Notes are Markdown. New nodes start `PLANNED` with no official or draft results. |
| BR-03　Graph | An edge points from parent P to child C. Both must exist in the same project. If P = C or C already reaches P, raise `CycleDetectedError`. Reject duplicate edges. Each node has zero or more parents and children. Links impose no scheduling or parent-completion constraint. |
| BR-04　Branching | A fresh node can stand alone. A branch must name one selected parent as its source. Copy its parameters once, then apply explicit overrides. Give the child a new ID and title and only the notes entered for the child (empty by default). Copy no results, execution time or locks. The parent list starts with the source followed by additional parents in numeric ID order. Later links append. Additional parents contribute no settings or units. Editing edges never recopies data. |
| BR-05　Duplicates | On creation, branching or a title/parameter change, compare other nodes in the project. Trim, collapse whitespace and case-fold titles. Compare entire nonempty parameter maps ignoring key order. Report reasons and matching IDs for either match, including an unchanged copy of the source. Allow the save. |
| BR-06　Lifecycle | Only section 4 transitions are valid. Raise `InvalidStateTransitionError` otherwise. Every accepted content or status change updates `updated_at`. |
| BR-07　Completion | `complete` validates the full submitted result set. At least one value must be a finite number. `F1: 0` passes. Text `"0"` alone, empty results or notes alone raise `MissingResultsError`. Invalid field types raise `InvalidInputError` first. |
| BR-08　Locks | `COMPLETED` and `ABANDONED` content is read-only. Reopening a completed node permits result and note corrections only. Preserve `executed_at` permanently after first completion. Once `executed_at` is set, the title and parameters stay locked, even after abandoning and reopening again. Reject locked edits with `NodeLockedError`. |
| BR-09　Removal | Preview every direct child, marking solid children becoming main experiments and nodes becoming roots. Require confirmation to delete, with a warning that V1.8 has no undo. Deleting a source or unlinking a solid edge clears the affected child’s `copied_from_id` and automatic comparison. Preserve its ID, settings, notes, state, results, locks, other links and descendants. Removing a dashed edge alone never changes lineage roles. Never substitute a source. Cancel leaves everything intact. |
| BR-10　Search | Search only the open project. Match case-insensitive substrings in IDs, titles, notes, status, parameter keys and values, and official or draft result keys and values. Combine selected statuses with OR and other filters with AND. Numeric ranges are inclusive and may be one-sided. Result thresholds use official results only. For each threshold select one exact unit or “Unspecified” (missing units only). SearchQuery.result_units contains exactly the range keys with a unit string or None for unspecified. No cross-unit numeric ranges. Missing and textual values fail numeric filters. Reject reversed bounds. Empty queries return all nodes in ascending numeric ID order. |
| BR-11　Manual comparison | Select one baseline and at least one other distinct run in the same project. No link is required. Put the baseline first and keep the remaining columns in selection order. Use separate unions of parameter and official result keys. Compare every column against the baseline. Compare numbers by value and strings exactly. Text “1” differs from number 1. Missing “—” differs from zero. Different recorded units also count as a difference. Changing the baseline affects only the view. |
| BR-12　Persistence | Each submitted change is one unit of work. Public service commands that change project data receive a timezone-aware `now` and pass it to persistence and any timestamp-writing methods. Link-only edits do not change node content timestamps. Internal helpers and loading need no clock. The domain and repository never read the system clock. Report success only after all affected files have been written. Cancellation, validation failures, search and comparison never write files. Section 5 specifies failure and recovery behavior. |
| BR-13　Edges | Create independent main experiments in the same project first. They need no incoming solid edge. Only branching from a main experiment or descendant copies settings. Each variant has at most one incoming solid edge. An active parent equal to `copied_from_id` denotes a solid edge. All other edges are dashed. **Only branching creates a solid edge.** Adding a link later always creates a dashed edge, even toward a former source, because a cleared `copied_from_id` is not remembered. Independent experiments can have dashed links for parameters the researcher considers shared or related, without matching values, copying or synchronization. Apply BR-03 to all edges together; acyclicity alone guarantees a top-down drawing, so the notebook has no manual levels. Removing a source preserves unrelated links. |
| BR-14　History (deferred, D6) | Core writes only the working copy. Later, each successful change will create one immutable version. Browse by time and action, preview and confirm a whole-project restore as a new version. Preserve old versions and both counters. Reads, cancellation and failures create no version. |
| BR-15　Suggestions | UC-02 and UC-03 gather distinct parameter keys only from current nodes in the active project. Match a nonempty prefix case-insensitively. Keep original spelling and fill only upon selection. Hide the list for no matches. Never invent aliases or rename automatically. Allow new keys under BR-02. |
| BR-16　Notes | Store `project_notes` in the body of `_project.md`. Store `notes` in each node file under BR-08. Both support Markdown editing, preview, autosave on submission and, only in the deferred release, version recovery. Project edits never mutate nodes. Branching copies neither note. BR-10 node searches match Experiment Notes only, avoiding project-wide false positives. |
| BR-17　Live parameter differences | Compare the latest saved solid source and child using BR-11. Show the count and first two added, removed or changed settings on the graph, from source to child. Label identical settings explicitly. Show full details in the inspector. Refresh after either endpoint commits. In the later release also refresh after a version restore. Never overwrite child settings. Without a solid parent show the main experiment summary with up to three representative parameters. A card may display a raw score with its unit, never a result difference. |
| BR-18　Link labels | Solid edges point from source to variant. Each dashed edge displays a researcher-selected key or reason such as “Related: C”. The child’s `link_labels` maps dashed parent IDs to labels only. Only `parent_ids` defines edges. Show “Related, unspecified” if blank. Remove a label with its edge. Labels imply neither equal values nor causation. |
| BR-19　Result differences | Only the right inspector shows result differences. Default to the current solid parent as baseline or choose one manually (BR-11). Compute target minus baseline for each completed pair with the same metric key, finite numeric values and identical explicit units. A positive sign means higher, with no judgment about quality. Show raw official values, units and a reason for each unavailable difference. |
| BR-20　Unit entry | For a numeric result, suggest distinct saved official and draft units for the exact metric key in this project. An empty prefix lists all candidates, otherwise filter by case-insensitive prefix. Sort by spelling, hide empty lists and never auto-select. Accept custom text. Trim outer spaces, preserve case and reject blank stored labels. An empty form field omits the mapping. No aliases, scaling or conversions. |

### How to read a comparison

A missing unit does not block completion. Use an explicit label such as `ratio` for a dimensionless score. For each target use the first applicable reason in this order. An unfinished node has no official score (`unfinished`), an absent metric gives `missing_value`, text gives `non_numeric`, an absent unit gives `missing_unit` and distinct units give `unit_mismatch`. Render the reason with “—”. Parameter rows are compared for equality only. No result difference is drawn on the DAG.

| Baseline F1 | Target F1 | Shown difference | Why |
|---|---|---|---|
| 0.32 ratio | 0.41 ratio | +0.09 ratio | Same scale |
| 32 % | 41 % | +9 percentage points | Values stored on the percent scale |
| 0.32 ratio | 41 % | — | Different units |
| 0.32 unspecified | 0 unspecified | — | Neither unit is known |
| 0.32 ratio | 0 ratio | −0.32 ratio | Zero is a valid result |

The comparator supplies an optional display unit for each computed difference (`%` becomes `percentage points`, other units retain their spelling). The UI formats numbers only after subtraction. No relative percentage change is computed.

## 4　Experiment lifecycle

| From | Action | To | Guard and effect |
|---|---|---|---|
| PLANNED | start | IN_PROGRESS | Record that the researcher has started work. The notebook launches no training job. |
| PLANNED or IN_PROGRESS | complete | COMPLETED | Apply BR-07, replace `results` and `result_units` together and clear both draft maps. Set `executed_at` on first completion only. |
| PLANNED or IN_PROGRESS | abandon | ABANDONED | Keep drafts and notes. The reason is optional. |
| COMPLETED | reopen | PLANNED | Move results and units into the two draft maps, clear both official maps and retain the first completion time and parameter lock. |
| ABANDONED | reopen | PLANNED | Retain drafts. BR-08 still applies to a previously completed node. |

Any other action raises `InvalidStateTransitionError`. The diagram is [05_state_diagram.puml](05_state_diagram.puml).

**Edit guard.** A planned or in-progress node can hold drafts. Title and parameter editing is available before first completion. Changing parameters with an existing draft requires confirmation to clear that draft; without it the domain raises `ConfirmationRequiredError` and changes nothing. Cancelling preserves both. Only a `COMPLETED` node has official results, so a reopened correction cannot pass a threshold on an old score. Clearing a draft removes its units. A patch with draft values replaces the full draft and supplies its matching units (omission means none). A unit-only correction resubmits the draft with its units. Reject units without a draft payload or a new nonempty draft in the same patch as a parameter change. Unrelated edits preserve both maps. Abandon retains drafts and their units. Completion supplies the full values and units independently of any old draft.

## 5　Storage and recovery

**Core working copy.** On submission save the current project, with temporary rollback data only for the write in progress. A successful write creates no user-accessible revision. Restart reads the current files. Deletion and replacement of a value have no in-app undo. Do not show history controls.

**Unit storage.** `result_units` and `draft_units` are maps from metric keys to nonempty strings for numeric entries in the corresponding results map only. Each new file writes both maps, including empty maps. Their absence in an older file means unspecified units. Explicit null, orphan keys, nonstrings and labels on textual results are errors. Reject repeated keys after trimming. No unit is inferred on load.

- YAML frontmatter in `data/projects/<project_id>/_project.md` stores `project_id`, `name` and `next_seq`. Each node has its own `nodes/<node_id>.md` file. Use UTF-8, safe PyYAML reading and writing, and timezone-aware ISO 8601 timestamps. `yaml.safe_load` silently keeps the last of two duplicate keys, so the adapter reads with `UniqueKeySafeLoader`, a `yaml.SafeLoader` subclass whose `construct_mapping` raises on a repeated key. Preserve the Markdown body as notes.
- Store edges only in child `parent_ids` and rebuild `child_ids` on load. A non-null `copied_from_id` denotes the active solid parent and must occur in the parent set. Main experiments use null. Reject inconsistent sources in every file. Never silently detach, repair or rewrite on load. Derived `child_ids` are rebuilt only after validating all references.
- `NotebookService` validates changes on a project copy. The repository stages affected files and backs up originals before replacing or removing them. Publish the copy only on success. Creation includes the sequence and new file. Deletion includes the target and every direct child file. On write failure, restore backups, retain the previous view and report `PersistenceError`. If rollback fails, raise `PersistenceError` with `requires_isolation=True`. The service blocks access to that project and reports the failure. Retain an incomplete transaction marker so restart also blocks access until external recovery. Individual file replacements alone do not guarantee cross-file atomicity during power loss.
- Read all nodes before validating edges. Check filename/ID agreement, sequence, types, state, parents and cycles. Isolate an invalid project, report the file and cause, and prevent write-back: opening or changing it raises `PersistenceError`. Other projects remain available. A missing initial directory yields an empty list. Permission errors must be reported. Reserve isolated IDs against recreation. Report project, file, field or location when known, cause and a next step. Example: “svm-lab / nodes/E004.md / copied_from_id: E001 is absent from parent_ids. Original files kept. Check the file or a trusted external copy, then reopen.” Do not attempt automatic repair.

**Later release only (D6).** Store project snapshots in `history/<version_id>/` with `_revision.md` recording ID, time, operation and `restored_from`. Exclude history from working data. Commit the snapshot and working copy together. Preview a validated same-project snapshot and confirm before restoring. Revalidate, preserve the greater of the current and saved `next_seq`, and never recopy settings. Forward `restored_from=version_id` through commit and save. Failed or cancelled operations publish nothing.

**Example node.** This illustrative record assumes E001 and E002 exist and E004 copied E001’s settings. The metric is test data.

```markdown
---
node_id: E004
title: "SOM + SVM"
status: COMPLETED
created_at: "2026-12-15T10:00:00+08:00"
updated_at: "2026-12-15T10:30:00+08:00"
executed_at: "2026-12-15T10:30:00+08:00"
parent_ids: [E001, E002]
copied_from_id: E001
link_labels: {E002: "C"}
parameters: {C: 1.0, kernel: rbf}
results: {F1: 0, comment: "No positives predicted"}
result_units: {F1: "ratio"}
draft_results: {}
draft_units: {}
---
Keep the zero score for comparison.
```

## 6　Implementation handoff and open assumptions

Five domain classes divide the work. `ExperimentGraph` owns membership, IDs, links and duplicate checks. `ExperimentNode` owns content, state and one-time parameter copying. `SearchQuery` validates filters, `GraphSearchEngine` locates matches and `NodeComparator` builds the difference table. Enumerations (`NodeStatus`, `StatusAction`, `WarningReason`, `EdgeKind`, `ChangeKind`) and frozen data classes (`Patch`, `Receipt`, `ComparisonTable`, `DeleteImpact`, `GraphSummary`, `NodeDetails`, `LoadReport` and others) carry values between layers; every field is listed in the class diagram. The application controller `NotebookService` coordinates operations through the `NotebookRepository` interface implemented by `MarkdownNotebookRepository`. NiceGUI collects input and displays results. Its `ui.mermaid` graph uses both color and text to identify status.

Use Python 3.11+, PyYAML, pytest and NiceGUI. Pass `now` in from the caller for each public project change, including links, labels, deletion and project notes. Responsibilities are listed in [03_crc_cards.md](03_crc_cards.md), signatures in [04_class_diagram.puml](04_class_diagram.puml) ([visual PDF](04_class_diagram.pdf)), the lifecycle in [05_state_diagram.puml](05_state_diagram.puml), interactions in [06_sequence_diagrams.puml](06_sequence_diagrams.puml) and tests in [07_test_plan.md](07_test_plan.md). [AGENTS.md](../AGENTS.md) is the contract for code generation.

| Assumption | Current interpretation | Open question for a later release |
|---|---|---|
| A1 | Q04 graph links represent parent–child relationships. External charts can be linked in notes. | Is a separate chart attachment field needed? |
| A2 | A title alone can establish a plan. A never-completed node permits parameter edits while planned or in progress. | Should starting require a parameter or lock settings immediately? |
| A3 | Completed nodes allow graph edits. Abandoned nodes must reopen before content edits. | Should links to completed runs be restricted? |
| A4 | Reopening uses drafts and keeps first completion time. Thresholds and comparison use official results only. | Should numeric comparison include drafts? |
| A5 | Core has no history. The deferred design covers whole projects. | What retention limit and recovery granularity would be useful later? |
| A6 | Mermaid lays the DAG out top-down automatically. There are no manual levels; only BR-03 restricts links. | Is manual placement of nodes needed? |
| A7 | Show the first two changes sorted by key. Dashed labels are optional. | Should researchers pin priority fields? |
| A8 | Solid unlinking follows source removal. Manual baseline selection lasts for this comparison. Use signed differences. | Should metrics support per-key higher/lower preferences? |
| A9 | The group adopted D1–D12 with D6 deferred. | Revisit after stakeholder feedback. |
| A10 | Record boolean flags as text. A boolean is never a numeric result. | Is a separate flag type needed later? |
