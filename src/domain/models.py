from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from .enums import ChangeKind, EdgeKind, NodeStatus, WarningReason

ParamValue = str | int | float
Entries = dict[str, ParamValue]
Bounds = tuple[Optional[float], Optional[float]]


def _copy_value(value: ParamValue) -> ParamValue:
    """Copy a scalar domain value. Implements BR-02, BR-12."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise TypeError("invalid domain value")
    return value


def copy_entries(entries: Entries | None) -> Entries:
    """Defensively copy parameter/result maps. Implements BR-02, BR-12, TC-44."""
    if entries is None:
        return {}
    if not isinstance(entries, dict):
        raise TypeError("entries must be a dict")
    return {k: _copy_value(v) for k, v in entries.items()}


def copy_str_map(mapping: dict[str, str] | None) -> dict[str, str]:
    """Defensively copy string maps. Implements BR-20, TC-44."""
    if mapping is None:
        return {}
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    out: dict[str, str] = {}
    for k, v in mapping.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise TypeError("mapping keys and values must be strings")
        out[k] = v
    return out


def copy_optional_str_map(mapping: dict[str, Optional[str]] | None) -> dict[str, Optional[str]]:
    """Defensively copy optional-string maps. Implements BR-10."""
    if mapping is None:
        return {}
    if not isinstance(mapping, dict):
        raise TypeError("mapping must be a dict")
    out: dict[str, Optional[str]] = {}
    for k, v in mapping.items():
        if not isinstance(k, str) or (v is not None and not isinstance(v, str)):
            raise TypeError("result_units keys must be strings and values strings or None")
        out[k] = v
    return out


def copy_str_list(values: list[str] | None) -> list[str]:
    """Copy string lists. Implements BR-05, BR-12."""
    if values is None:
        return []
    if not isinstance(values, list):
        raise TypeError("values must be a list")
    out: list[str] = []
    for v in values:
        if not isinstance(v, str):
            raise TypeError("list values must be strings")
        out.append(v)
    return out


@dataclass(frozen=True)
class Patch:
    """Node content patch. Implements UC-03, BR-08, G4, TC-19/TC-42/TC-43."""

    title: Optional[str] = None
    parameters: Optional[Entries] = None
    draft_results: Optional[Entries] = None
    draft_units: Optional[dict[str, str]] = None
    notes: Optional[str] = None
    confirm_clear_draft: bool = False

    def __post_init__(self) -> None:
        if self.title is not None and not isinstance(self.title, str):
            raise TypeError("title must be a string")
        if self.notes is not None and not isinstance(self.notes, str):
            raise TypeError("notes must be a string")
        if not isinstance(self.confirm_clear_draft, bool):
            raise TypeError("confirm_clear_draft must be bool")
        if self.parameters is not None:
            object.__setattr__(self, "parameters", copy_entries(self.parameters))
        if self.draft_results is not None:
            object.__setattr__(self, "draft_results", copy_entries(self.draft_results))
        if self.draft_units is not None:
            object.__setattr__(self, "draft_units", copy_str_map(self.draft_units))


@dataclass(frozen=True)
class DuplicateWarning:
    """Duplicate title/parameter warning. Implements UC-02, BR-05."""

    reason: WarningReason
    matching_ids: list[str]

    def __post_init__(self) -> None:
        object.__setattr__(self, "matching_ids", copy_str_list(self.matching_ids))


@dataclass(frozen=True)
class Receipt:
    """Command receipt with warnings. Implements UC-02, BR-05."""

    node_id: str
    warnings: list[DuplicateWarning]

    def __post_init__(self) -> None:
        if not isinstance(self.node_id, str):
            raise TypeError("node_id must be a string")
        if not isinstance(self.warnings, list) or not all(isinstance(w, DuplicateWarning) for w in self.warnings):
            raise TypeError("warnings must contain DuplicateWarning values")
        object.__setattr__(self, "warnings", list(self.warnings))


@dataclass(frozen=True)
class ParameterChange:
    """One compared field change. Implements BR-11, BR-17."""

    key: str
    kind: ChangeKind
    before: Optional[ParamValue]
    after: Optional[ParamValue]


@dataclass(frozen=True)
class ComparisonRow:
    """Comparison row. Implements BR-11, BR-19, BR-20."""

    section: str
    key: str
    cells: list[Optional[ParamValue]]
    units: list[Optional[str]]
    differs: list[bool]
    deltas: list[Optional[float]]
    delta_units: list[Optional[str]]
    reasons: list[Optional[str]]

    def __post_init__(self) -> None:
        object.__setattr__(self, "cells", list(self.cells))
        object.__setattr__(self, "units", list(self.units))
        object.__setattr__(self, "differs", list(self.differs))
        object.__setattr__(self, "deltas", list(self.deltas))
        object.__setattr__(self, "delta_units", list(self.delta_units))
        object.__setattr__(self, "reasons", list(self.reasons))


@dataclass(frozen=True)
class ComparisonTable:
    """Comparison table. Implements UC-06, BR-11, BR-19."""

    columns: list[str]
    statuses: list[NodeStatus]
    rows: list[ComparisonRow]

    def __post_init__(self) -> None:
        object.__setattr__(self, "columns", copy_str_list(self.columns))
        if not isinstance(self.statuses, list) or not all(isinstance(s, NodeStatus) for s in self.statuses):
            raise TypeError("statuses must contain NodeStatus values")
        object.__setattr__(self, "statuses", list(self.statuses))
        if not isinstance(self.rows, list) or not all(isinstance(r, ComparisonRow) for r in self.rows):
            raise TypeError("rows must contain ComparisonRow values")
        object.__setattr__(self, "rows", list(self.rows))


@dataclass(frozen=True)
class DeleteImpact:
    """Deletion preview impact. Implements UC-04, BR-09, D4."""

    target_id: str
    children: list[str]
    promoted: list[str]
    new_roots: list[str]

    def __post_init__(self) -> None:
        object.__setattr__(self, "children", copy_str_list(self.children))
        object.__setattr__(self, "promoted", copy_str_list(self.promoted))
        object.__setattr__(self, "new_roots", copy_str_list(self.new_roots))


@dataclass(frozen=True)
class EdgeView:
    """Edge projection for UI/summary. Implements UC-02/04, BR-13, BR-18."""

    parent_id: str
    child_id: str
    kind: EdgeKind
    label: str


@dataclass(frozen=True)
class NodeCard:
    """Graph card projection. Implements UC-06 display, BR-17."""

    node_id: str
    title: str
    status: NodeStatus
    is_main: bool
    source_id: Optional[str]
    change_count: int
    top_changes: list[ParameterChange]
    has_notes: bool
    summary_parameters: Entries
    score_key: Optional[str]
    score_value: Optional[float]
    score_unit: Optional[str]

    def __post_init__(self) -> None:
        if not isinstance(self.top_changes, list) or not all(isinstance(c, ParameterChange) for c in self.top_changes):
            raise TypeError("top_changes must contain ParameterChange values")
        object.__setattr__(self, "top_changes", list(self.top_changes))
        object.__setattr__(self, "summary_parameters", copy_entries(self.summary_parameters))


@dataclass(frozen=True)
class GraphSummary:
    """Project graph projection. Implements UC-01/04/06."""

    project_id: str
    name: str
    cards: list[NodeCard]
    edges: list[EdgeView]

    def __post_init__(self) -> None:
        if not isinstance(self.cards, list) or not all(isinstance(c, NodeCard) for c in self.cards):
            raise TypeError("cards must contain NodeCard values")
        if not isinstance(self.edges, list) or not all(isinstance(e, EdgeView) for e in self.edges):
            raise TypeError("edges must contain EdgeView values")
        object.__setattr__(self, "cards", list(self.cards))
        object.__setattr__(self, "edges", list(self.edges))


@dataclass(frozen=True)
class NodeDetails:
    """Inspector projection. Implements UC-03, BR-17, BR-19."""

    node: "object"
    source_id: Optional[str]
    changes: list[ParameterChange]
    result_table: Optional[ComparisonTable]

    def __post_init__(self) -> None:
        if not isinstance(self.changes, list) or not all(isinstance(c, ParameterChange) for c in self.changes):
            raise TypeError("changes must contain ParameterChange values")
        object.__setattr__(self, "changes", list(self.changes))
        if self.result_table is not None and not isinstance(self.result_table, ComparisonTable):
            raise TypeError("result_table must be ComparisonTable or None")


@dataclass(frozen=True)
class LoadDiagnostic:
    """Damaged-project diagnostic. Implements UC-01 1b, section 5."""

    project_id: str
    file: str
    cause: str


@dataclass(frozen=True)
class LoadReport:
    """Repository load report. Implements UC-01, section 5."""

    graphs: list["object"]
    diagnostics: list[LoadDiagnostic]

    def __post_init__(self) -> None:
        object.__setattr__(self, "graphs", list(self.graphs))
        if not isinstance(self.diagnostics, list) or not all(isinstance(d, LoadDiagnostic) for d in self.diagnostics):
            raise TypeError("diagnostics must contain LoadDiagnostic values")
        object.__setattr__(self, "diagnostics", list(self.diagnostics))


@dataclass(frozen=True)
class Revision:
    """Deferred D6 revision record type declaration. Implements D6 boundary (deferred)."""

    version_id: int
    created_at: datetime
    action: str
    restored_from: Optional[int] = None


@dataclass(frozen=True)
class ProjectDiff:
    """Deferred D6 diff type declaration. Implements D6 boundary (deferred)."""

    added_nodes: list[str]
    removed_nodes: list[str]
    changed_fields: dict[str, list[str]]
    added_edges: list[tuple[str, str]]
    removed_edges: list[tuple[str, str]]

    def __post_init__(self) -> None:
        object.__setattr__(self, "added_nodes", copy_str_list(self.added_nodes))
        object.__setattr__(self, "removed_nodes", copy_str_list(self.removed_nodes))
        changed: dict[str, list[str]] = {}
        if not isinstance(self.changed_fields, dict):
            raise TypeError("changed_fields must be a dict")
        for k, v in self.changed_fields.items():
            if not isinstance(k, str):
                raise TypeError("changed_fields keys must be strings")
            changed[k] = copy_str_list(v)
        object.__setattr__(self, "changed_fields", changed)
        for name in ("added_edges", "removed_edges"):
            edges = getattr(self, name)
            if not isinstance(edges, list):
                raise TypeError(f"{name} must be a list")
            norm: list[tuple[str, str]] = []
            for edge in edges:
                if not (isinstance(edge, tuple) and len(edge) == 2 and isinstance(edge[0], str) and isinstance(edge[1], str)):
                    raise TypeError("edges must be tuples of (str, str)")
                norm.append((edge[0], edge[1]))
            object.__setattr__(self, name, norm)
