# 02　Use cases for the DAG experiment notebook

**Option B · Graph-Based Experimenters’ Notebook**　|　Joint design draft 1.8　|　20 December 2026

The individual Researcher is the sole primary actor. Local storage, rendering and validation fall inside the system boundary. Each association represents a goal the researcher can initiate independently. Numbering does not impose an execution order. For example, a researcher can compare nodes directly from the graph.

![UML diagram of the researcher and six use cases](images/02_use_cases.png)

[Problem brief and rules](01_problem_brief.md) · [Class diagram](04_class_diagram.pdf) · PlantUML source at the end of this file

[Sequence diagrams (PDF)](06_sequence_diagrams.pdf) · [Lifecycle](images/05_state_diagram.png)

## Shared conditions

- UC-02 through UC-06 require an open, valid project. Creating a project or saving Project Notes in UC-01 and making changes in UC-02 through UC-04 require write access. Each node shows an ID, title and status label. Color provides a second status cue.
- Each submitted change saves automatically. Failed validation, cancellation and missing targets leave files and ID allocation unchanged. Unknown IDs raise `UnknownEntityError`. Invalid input or selection raises `InvalidInputError` unless specified otherwise. Apply BR-12 to persistence failures and never display success for a failed save.
- Every public command that changes project data receives the current time `now` from the caller (BR-12). Deletion, deferred version restoration and clearing a draft by a parameter change need explicit confirmation; a call without it raises `ConfirmationRequiredError` and changes nothing.
- Each alternate action can be submitted separately. If Start succeeds and Complete fails, the saved in-progress state remains. A successful action may produce a warning.

**Release boundary.** UC-01–06 are core except UC-01 alternatives 3a/3b. Hide version controls in V1.8. BR-14 applies to the later release. Additional rules include BR-13 and BR-15 for planning, BR-16 for notes, BR-17–18 for graph views and BR-19–20 for results.

## Graph and inspector

![E005 differences and notes](images/DAG_workspace.png)

The mockup illustrates E002 and E005 after both have completed. Cards show parameter differences. Only the right inspector shows result differences. Selection preserves zoom and filters. A note icon indicates saved notes.

## UC-01　Manage projects and notes

**Goal and trigger**　The researcher launches the notebook or switches projects to see the relevant experiment graph.  
**Precondition**　The application can start.  
**Rules**　BR-01, BR-03, BR-12, BR-16.

### Main flow

1. The system reads project data, constructs nodes before restoring parent links and lists available projects.
2. The researcher selects an existing project.
3. The system displays its DAG, including isolated nodes. Selecting any node reveals its content and origin.

### Alternatives and exceptions

- **1a　First use.** When no data exists, show an empty list and a creation option. Report a permission failure explicitly so the researcher can distinguish inaccessible files from an empty notebook.
- **1b　Damaged project.** For duplicate IDs, malformed files, missing parents or cycles, identify the project, file and cause. Isolate the affected project without rewriting it; opening or changing it raises `PersistenceError`. Other projects remain available. Show an error with a field or line when available and a suggested next step. An invalid solid source or unit map follows the same path. Never reuse a damaged project ID. Do not offer automatic repair.
- **2a　Create a project.** The researcher enters an ID and name. Validate and save an empty project starting at sequence 1, then open the empty graph. Request correction of a duplicate or invalid ID or blank name.

- **3a　Version history (Deferred, D6).** Open Version History and select an earlier version by date, action and ID. Preview additions, removals and changes to nodes, fields and edges. Show that the entire project will return to that point. Confirm to save a new version and redraw the DAG. All older versions remain available. Cancel to dismiss the preview.
- **3b　Restore failure (Deferred, D6).** Reject missing, foreign, damaged or cyclic snapshots. Apply BR-12 to write errors. Never publish a partial restore.
- **3c　Project Notes (BR-16).** Open the header action, record dataset and preprocessing details, preview and submit. Reopen to see the saved text. Cancel leaves files untouched. No node selection is needed.

**Success**　The display contains only the selected project. Opening existing data does not change files.

## UC-02　Plan an experiment

**Goal and trigger**　The researcher saves an idea for a future run by choosing New or Branch Experiment.  
**Precondition**　Branching requires at least one available parent in any state.  
**Rules**　BR-01–05, BR-12.

### Main flow

1. The researcher selects an existing node as the source, chooses Branch Experiment and optionally adds other nodes as additional parents.
2. The system identifies the source and copies its parameters alone. Results and notes start empty.
3. The researcher enters a new title, optionally changes copied settings or adds notes, and submits the form.
4. The system validates the entries and references, allocates an ID, creates a `PLANNED` node with its solid edge first and dashed edges next, records `copied_from_id` and all parent links, and checks for duplicates.
5. The system saves the node and project sequence, selects the new node in the graph and displays any warnings.

### Alternatives and exceptions

- **1a　Independent plan.** Choose no parent and proceed to step 3 with a blank form and no source. This independent main experiment may have dashed links under UC-04 or serve as a source. Create a new branch when inheritance is required.
- **1b　Ambiguous source.** When branching, reject multiple parents without exactly one designated source, a source outside the parent set, cross-project references or missing nodes. Never merge settings implicitly.
- **3a　Invalid entries.** Request corrections for a blank title, duplicate keys or unsupported values. Retain the form.
- **3b　Parameter suggestions.** When creating or editing (UC-03), typing `lea` suggests an existing `learning_rate`. If that is the only key, entering `LR` shows no suggestions and still permits a new key.
- **4a　Repeated title or settings.** Report each reason and matching ID, then continue to step 5. Two empty parameter maps do not trigger a parameter warning.
- **4b　Branch summary (BR-17).** Copy settings once, apply changes and show differences. Additional parents may carry dashed labels (BR-18). Fresh runs display representative settings.

**Success**　The new node is independently editable. Parent content and status remain intact. Reloading still distinguishes the copy source from other relationships. Each selected parent gains the child exactly once in its derived index.

## UC-03　Record progress and results

**Goal and trigger**　The researcher selects a node to record progress, enter measurements or correct existing data.  
**Precondition**　The node exists. The main flow begins in `PLANNED`.  
**Rules**　BR-02, BR-05–08, BR-12, BR-16, BR-19–20.

### Main flow

1. The researcher reviews the plan and selects Start. The system saves `IN_PROGRESS` and refreshes the graph.
2. The researcher enters notes and measurements. Next to each numeric result show a unit field. Offer units used for that metric in this project, allow a custom label or leave it unspecified. Save both draft maps together.
3. The researcher reviews the full results and units and selects Complete. The system checks the transition and requires at least one finite numeric metric.
4. The system promotes the submitted values and matching units, clears both draft maps, sets execution time on first completion only, saves `COMPLETED` and locks content.

### Alternatives and exceptions

- **1a　Direct completion.** For an experiment already run elsewhere, the researcher enters results on a `PLANNED` node and goes directly to step 3.
- **1b　Edit a plan.** Before first completion, planned and in-progress nodes allow title and parameter changes. Require confirmation before a parameter change clears an existing draft. Cancellation preserves the settings and draft. Apply BR-05.
- **1c　Inspector (BR-16, 17).** Select a node to inspect origin, differences, results and Experiment Notes on the right. Preview or submit when editable. Locked records show read-only text and Reopen. Before switching with pending text, offer submit, discard or stay. With a solid parent, show official result differences under BR-19.
- **2a　Abandon and restart.** Select Abandon while planned or in progress. No reason is required. Preserve drafts and notes and save `ABANDONED`. Reopen returns to `PLANNED`. Start resumes work.
- **2b　No unit.** Do not choose a default. Indicate “Unit unspecified. Differences unavailable.” A valid numeric result still counts. For dimensionless values the user can type `ratio`.
- **2c　Invalid units.** Reject an orphan label, a label on a text result or invalid input under BR-20 with `InvalidInputError`. Preserve the saved draft and identify the field. Clear obsolete unit fields when the user removes a metric from the form.
- **3a　Missing metric.** A lone `comment = "better"` or text `F1 = "0"` raises `MissingResultsError` and leaves the last saved state intact. Numeric `F1 = 0` passes.
- **3b　Invalid action.** Completing an abandoned node directly raises `InvalidStateTransitionError`. Editing completed or abandoned content raises `NodeLockedError` and prompts the researcher to reopen first.
- **4a　Correction.** Reopen returns to `PLANNED` and moves prior results and their units into a draft. The researcher can correct results and notes and resume at step 3. First completion time remains unchanged. Even abandoning and reopening again cannot unlock the title or parameters. Use UC-02 for new settings.

**Success**　The saved node and status survive a reload. Only official results contribute to result thresholds and comparison.

## UC-04　Maintain experiment lineage

**Goal and trigger**　The researcher identifies an incorrect relationship or a redundant record and requests a graph correction.  
**Precondition**　The target exists. Adding a link requires a designated parent P and child C.  
**Rules**　BR-03, BR-04, BR-09, BR-12.

### Main flow

1. The researcher selects P and C, checks the displayed direction P → C and chooses Link.
2. The system checks endpoints, project membership, duplicates and whether C already reaches P (BR-03). Under BR-13 every added link is dashed, including links between independent main experiments and links back to a former source.
3. The system updates C’s parent set and P’s child index, persists C and redraws the graph. C’s parameters and original copy source remain unchanged.

### Alternatives and exceptions

- **1a　Unlink.** Select an existing edge and choose Unlink. Remove only that edge, preserving both nodes and all other relationships. Reject a nonexistent edge. Unlinking a solid edge promotes its child to a main experiment.
- **1b　Delete one node.** Select N in any state. List N and all direct children. Mark those becoming main experiments and those becoming roots. Warn “Deletion cannot be undone in this release.” Explicitly show when there are none. On confirmation remove N’s file and all incident edges, saving affected child files together. Cancellation changes nothing.
- **1c　Label a link (BR-18).** Select a key or type a reason when adding or editing a dashed link. Submit to show the label beside the edge. Cancellation preserves the prior label.
- **2a　Cycle.** P = C or an existing path from C to P raises `CycleDetectedError`. For example, given E001 → E002 → E004, adding E004 → E001 must fail.
- **2b　Other invalid links.** Reject cross-project links, missing endpoints and repeated edges with an explanation. If deletion fails partway through writing, restore or isolate under BR-12.

**Success**　Direct children losing their solid source become main experiments. No dashed link takes its place. Refresh open comparisons immediately.

## UC-05　Find experiments

**Goal and trigger**　The researcher enters a keyword or changes filters to locate matching nodes.  
**Precondition**　An empty project is valid.  
**Rules**　BR-10, BR-12.

### Main flow

1. The researcher enters a keyword and optionally selects statuses and parameter or result ranges. For each result range, select its unit or the explicit Unspecified filter. A missing selection is invalid. Parameter ranges are unchanged.
2. The system validates the ranges, evaluates BR-10 in the active project and sorts by numeric ID.
3. The system refreshes the list live and highlights matches in the DAG. The researcher may inspect a match.

### Alternatives and exceptions

- **1a　Clear filters.** Show every node. A single status or any single filter is also valid.
- **2a　Invalid bounds.** If a lower bound exceeds its upper bound or a bound is nonfinite or nonnumeric, identify the field and retain the last valid list.
- **3a　No matches.** Show zero matches and a clear-filters option. Draft content is keyword-searchable. Draft scores cannot meet official result thresholds.

**Success**　Only the list and highlights change. Graph data and files remain intact.

## UC-06　Compare experiments

**Goal and trigger**　The researcher selects Compare to inspect differences in settings or official metrics.  
**Precondition**　The researcher can select nodes from the graph or list without running UC-05 first.  
**Rules**　BR-11, BR-12, BR-17, BR-19–20.

### Main flow

1. Open Compare in the right inspector. Choose one baseline and one or more other experiments in the project.
2. Validate the selection and put the baseline first. Show status and compare each target directly to that baseline.
3. Show parameter and official result values with their units. Compute differences per target under BR-19. Changing the baseline recomputes the view. Closing it returns to automatic comparison.

### Alternatives and exceptions

- **1a　Invalid selection.** Reject absent baseline, baseline repeated as target, empty or duplicate targets, deleted nodes or cross-project IDs. Clear manual comparison if its baseline disappears.
- **3a　Unfinished run.** Keep the column and parameters, displaying “—” for missing official metrics. If all values match, indicate no differences. Draw no causal conclusions.
- **3b　Mixed units.** Baseline `F1 = 0.32 ratio` with targets `0.41 ratio`, `41 %` and `0.41` without a unit gives `+0.09 ratio`, “— different units” and “— unit missing”. Keep all three columns. Do not guess a conversion.
- **3c　Correction.** To correct a recorded unit, reopen the run in UC-03, resubmit the full result set with the corrected unit, then complete again. Recompute affected comparisons on save.

**Success**　The read-only comparison changes no nodes or files.

## End-to-end acceptance example

The following illustrative inputs and expected results support a classroom demonstration and later tests. All F1 values below use the explicit unit `ratio`. Skip deferred steps during the core demo.

| Action | Expected observation |
|---|---|
| UC-01, 02　Create `svm-lab` with E001 (SOM + SVM), E002 (K-Means + SVM) and E003 (GMM + SVM), all with `kernel=rbf` and C values 1, 10 and 5. | Three independent experiments with no copy source. E002 and E003 stay planned. |
| UC-04　Add a dashed E002 → E003 link labelled C for shared parameter C. | No prior solid edge is required. E003 retains C = 5 and no copy source. |
| UC-02　Branch E004 “SOM + SVM” from E001 with E002 as an additional parent labelled C. | C is 1. Title and parameter warnings both name E001. Creation succeeds. |
| UC-03　Complete E001 directly with F1 = 0.6 and E004 directly with F1 = 0. Leave E002 planned. | Both completions succeed. Zero is a recorded result. |
| UC-05, 06　Query `rbf` with status `COMPLETED`, `C ≥ 1` and `F1 ≥ 0 ratio`, then use E001 as baseline and E002 and E004 as targets. | Matches are E001 and E004. F1 values are 0.6, —, 0. Differences are — and −0.6. |
| UC-04　Attempt E004 → E001, then confirm deletion of E001 and reopen the project. | Reject the cycle with `CycleDetectedError`. The preview lists E004. After reload both dashed edges E002 → E003 and E002 → E004 remain. E004 becomes a main experiment with C = 1 and F1 = 0. Its dashed parent keeps it from being a root. |
| UC-01　*(Deferred)* Preview and restore the version before deletion. | E001 and its solid edge to E004 return. Both dashed edges from E002 remain. The post-deletion version remains selectable. |
| UC-03　Reopen E004, correct F1 to 0.2 ratio and complete again. | Official F1 is 0.2 ratio. The first completion time and parameter lock remain. |
| UC-02, 03　Set E002 to K=3, C=10, Gamma=0.01. Branch E005 “K-Means + SVM” from E002 with K=5 and C=100. | A title warning names E002. The card shows C 10 → 100 and K 3 → 5. The inspector also shows unchanged Gamma. Changing E002 C to 20 updates the card to 20 → 100. E005 stays at 100. |
| UC-01, 03　Record the dataset at project level and tuning motivation in E005. Restart. | Both notes reload separately. E002 contains no E005 notes. |
| UC-03, 06　Complete E002 and E005 with F1 scores 0.32 and 0.41. | Inspector shows +0.09. Choosing E005 as baseline gives −0.09 for E002. No result difference appears on the graph. |
| UC-04　Confirm deletion of E002 and reload. | E005 is a main experiment. C = 100, F1 = 0.41, completion lock and notes remain. The old baseline and automatic differences disappear. |

<details>
<summary>PlantUML source for the use case diagram</summary>

```plantuml
@startuml
skinparam dpi 190
skinparam ArrowColor #476780
skinparam usecaseBackgroundColor #E4F5F2
skinparam usecaseBorderColor #157971
left to right direction
skinparam shadowing false
actor "Researcher" as R
rectangle "Graph-Based Experimenters' Notebook" {
  usecase "UC-01  Manage projects and notes" as U1
  usecase "UC-02  Plan an experiment" as U2
  usecase "UC-03  Record progress and results" as U3
  usecase "UC-04  Maintain experiment lineage" as U4
  usecase "UC-05  Find experiments" as U5
  usecase "UC-06  Compare experiments" as U6
}
R -- U1
R -- U2
R -- U3
R -- U4
R -- U5
R -- U6
@enduml
```

</details>
