# CRC Cards (Class-Responsibility-Collaborator)

**Option B · Graph-Based Experimenters’ Notebook**　|　Joint design draft 1.8　|　20 December 2026

Signatures follow [04_class_diagram.puml](04_class_diagram.puml). Rules (BR-xx) and decisions (Dx) refer to [01_problem_brief.md](01_problem_brief.md).

The five core domain classes are `ExperimentNode`, `ExperimentGraph`, `SearchQuery`, `GraphSearchEngine` and `NodeComparator`. `NotebookService` is the application facade, `NotebookRepository` is the persistence port, and the data classes in section 2 only carry values between them. Public service results and input collections are deeply detached from published state, including nested fields of frozen records. Only public project changes and timestamp writers require an explicit clock input.

## 1. Classes

### Class: `NotebookService` (Application Facade / Controller)
| Knows | Does | Collaborators |
| :--- | :--- | :--- |
| `graphs` (`dict[str, ExperimentGraph]`)<br>`isolated` (`dict[str, list[LoadDiagnostic]]`)<br>`repository: NotebookRepository`<br>`search_engine: GraphSearchEngine`<br>`comparator: NodeComparator` | `restore()` at start-up; keeps damaged projects in `isolated` (`UC-01`)<br>`create_project`, `open_project`, `get_projects`, `set_project_notes` (`UC-01`)<br>Orchestrates `create_node`, `branch_node` and returns a `Receipt` (`UC-02`)<br>Orchestrates `update_node` and `change_status` (`UC-03`)<br>Orchestrates `add_link`, `remove_link`, `set_link_label`, `preview_delete`, `delete_node` (`UC-04`)<br>Orchestrates `search` (`UC-05`) and `compare` (`UC-06`)<br>Builds read models `graph_summary` and `inspect` (BR-17–19)<br>Forwards `suggest_units` and `suggest_keys` to the active graph<br>Lists, previews and restores versions *(Deferred, D6)*<br>Rejects unconfirmed deletion or restoration (`ConfirmationRequiredError`)<br>Applies every change to `graph.copy()` and publishes it only after `commit()` succeeds (BR-12)<br>Contains **no** business rules | `ExperimentGraph`<br>`ExperimentNode`<br>`GraphSearchEngine`<br>`NodeComparator`<br>`SearchQuery`<br>`NotebookRepository` |

### Class: `ExperimentGraph` (Entity / Aggregate Root — one project)
| Knows | Does | Collaborators |
| :--- | :--- | :--- |
| `project_id: str`<br>`name: str`<br>`project_notes: str`<br>`next_seq: int`<br>`nodes` (`dict[str, ExperimentNode]`) | Validates `project_id` and `name` in its constructor (BR-01)<br>Allocates `E001`, `E002` … and never reuses an ID (BR-01)<br>`create_node`: independent main experiment (`UC-02` 1a)<br>`branch_child`: checks that the source is among the parents and that all parents exist, asks the source node to branch, then adds dashed parents and labels (BR-04, BR-13, `UC-02` 1b)<br>`add_link` / `remove_link` / `set_link_label`: checks endpoints, repeats and cycles, then updates both nodes (BR-03, BR-18)<br>`preview_delete` returns a `DeleteImpact`; `delete_node` removes the node and its edges and promotes solid children (D4, BR-09)<br>`find_duplicates` (BR-05), `suggest_keys` (BR-15), `suggest_units` for one metric (BR-20), `source_of` (BR-17), `edges`<br>`insert_node` + `rebuild_links` validate data after loading (§5)<br>`copy` returns an independent deep copy | `ExperimentNode`<br>`DuplicateWarning`<br>`DeleteImpact`<br>`EdgeView` |

### Class: `ExperimentNode` (Stateful Entity)
| Knows | Does | Collaborators |
| :--- | :--- | :--- |
| `node_id: str`<br>`title: str`<br>`status: NodeStatus`<br>`notes: str`<br>`parameters`, `results`, `draft_results` (`Entries`)<br>`result_units`, `draft_units` (`dict[str, str]`)<br>`parent_ids: list[str]`<br>`child_ids: list[str]`<br>`copied_from_id: Optional[str]`<br>`link_labels: dict[str, str]`<br>`created_at`, `updated_at: datetime`<br>`executed_at: Optional[datetime]` | Validates title and entries in its constructor (BR-02)<br>Enforces the state machine: `start`, `complete`, `abandon`, `reopen` (BR-06, `05_state_diagram`)<br>Validates unit mappings, replaces or moves them with the corresponding results and clears obsolete draft units (BR-20)<br>Guards completion with a finite numeric metric (G1, BR-07)<br>Rejects edits while read-only and parameter/title edits after first completion (G2, D1, BR-08)<br>Requires `confirm_clear_draft` before a parameter change clears a draft (G4)<br>`branch_child`: copies its parameters once, applies overrides, sets `copied_from_id` (BR-04)<br>Keeps its own links: `add_parent` (always dashed), `remove_parent` (clears the source when it was the source, BR-09), `set_label`, `add_child`, `remove_child`<br>Reports `can_edit_parameters`, `is_read_only`, `is_main`, `edge_kind`<br>Converts to and from a plain record for the repository (`to_record`, `from_record`) | `NodeStatus`<br>`Patch`<br>`EdgeKind` |

### Class: `SearchQuery` (Value Object)
| Knows | Does | Collaborators |
| :--- | :--- | :--- |
| `text: str`<br>`statuses: set[NodeStatus]`<br>`parameter_ranges: dict[str, Bounds]`<br>`result_ranges: dict[str, Bounds]`<br>`result_units: dict[str, Optional[str]]` | Fresh containers per query. One unit selector per result range, None for unspecified. `validate()`: every bound is finite and numeric and lower ≤ upper, else `InvalidInputError` (BR-10, `UC-05` 2a) | `NodeStatus` |

### Class: `GraphSearchEngine` (Domain Service)
| Knows | Does | Collaborators |
| :--- | :--- | :--- |
| (stateless) | `search(nodes, query)`: keyword match on IDs, titles, Experiment Notes, status, parameters, official and draft results; statuses combined with OR, other filters with AND; result thresholds use official results with the selected unit only; returns IDs in numeric order (BR-10) | `SearchQuery`<br>`ExperimentNode` |

### Class: `NodeComparator` (Domain Service)
| Knows | Does | Collaborators |
| :--- | :--- | :--- |
| (stateless) | `compare(base, targets)`: baseline-first `ComparisonTable`, separate parameter and official-result key unions, strict typed equality, signed `deltas` for same-key official numbers in identical explicit units. Provides per-target reasons and difference units (BR-11, BR-19)<br>`changes(base, node)`: `ParameterChange` list from source to child (BR-17)<br>`diff_projects(before, after)`: `ProjectDiff` *(Deferred, D6)* | `ExperimentNode`<br>`ExperimentGraph`<br>`ComparisonTable`<br>`ParameterChange`<br>`ProjectDiff` |

### Interface: `NotebookRepository` (Port — implemented by `MarkdownNotebookRepository` in `src/infrastructure/`)
| Knows | Does | Collaborators |
| :--- | :--- | :--- |
| — | `load_all()` returns a `LoadReport`: valid graphs plus one `LoadDiagnostic` per damaged file (§5)<br>`save(graph, action, now, restored_from=None)` writes the whole candidate as one unit of work with backup and rollback; raises `PersistenceError`; returns `None` in core. The deferred mode returns a `Revision` and records the restore source forwarded by `commit`<br>`versions` / `load_version` *(Deferred, D6)*<br>Adapter: YAML frontmatter via `UniqueKeySafeLoader` and `yaml.safe_dump`, Markdown body = notes, only `parent_ids` stored | `ExperimentGraph`<br>`ExperimentNode`<br>`LoadReport`<br>`Revision` |

## 2. Data classes and enumerations

| Name | Used by | Purpose |
| :--- | :--- | :--- |
| `Patch` | `update_node` | Omitted draft payload preserves drafts unless G4 clears them. A submitted draft replaces both values and units. `confirm_clear_draft` controls G4. |
| `DuplicateWarning`, `Receipt` | `create_node`, `branch_node`, `update_node` | Saved node ID plus TITLE / PARAMETERS warnings (BR-05) |
| `ParameterChange` | `changes`, `NodeCard`, `NodeDetails` | One added, removed, changed or unchanged setting (BR-17) |
| `ComparisonRow`, `ComparisonTable` | `compare`, `NodeDetails` | Baseline-first columns; one cell and unit per column, one status per column in ComparisonTable, per-target `differs`, `deltas`, `delta_units` and `reasons`; `None` cell = “—” (BR-11, BR-19) |
| `DeleteImpact` | `preview_delete` | Direct children, promoted solid children, new roots (D4) |
| `EdgeView`, `NodeCard`, `GraphSummary` | `graph_summary` | Graph cards include representative parameters, changes and an optional raw result with its unit. No deltas (BR-17, BR-18) |
| `NodeDetails` | `inspect` | What the right inspector shows (BR-16, BR-19) |
| `LoadDiagnostic`, `LoadReport` | `restore`, `load_all` | Isolated projects with file and cause (§5) |
| `Revision`, `ProjectDiff` | version history | *(Deferred, D6)* |
| `NodeStatus`, `StatusAction`, `WarningReason`, `EdgeKind`, `ChangeKind` | — | Enumerations |
