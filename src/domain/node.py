from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from math import isfinite
from typing import Any, Optional

from .enums import EdgeKind, NodeStatus
from .exceptions import (
    ConfirmationRequiredError,
    InvalidInputError,
    InvalidStateTransitionError,
    MissingResultsError,
    NodeLockedError,
)
from .models import Entries, Patch, copy_entries, copy_str_map


def _require_aware_datetime(value: datetime, name: str) -> None:
    """Validate timezone-aware datetime inputs. Implements BR-12."""
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise InvalidInputError(f"{name} must be a timezone-aware datetime")


def _normalize_text(value: str, name: str) -> str:
    """Validate and trim text fields. Implements BR-01, BR-02."""
    if not isinstance(value, str):
        raise InvalidInputError(f"{name} must be a string")
    trimmed = value.strip()
    if not trimmed:
        raise InvalidInputError(f"{name} cannot be empty")
    return trimmed


def _normalize_notes(value: str) -> str:
    """Validate notes text. Implements BR-02, BR-16."""
    if not isinstance(value, str):
        raise InvalidInputError("notes must be a string")
    return value


def _validate_key(key: Any) -> str:
    """Validate map keys. Implements BR-02."""
    if not isinstance(key, str):
        raise InvalidInputError("keys must be strings")
    trimmed = key.strip()
    if not trimmed:
        raise InvalidInputError("keys cannot be empty")
    return trimmed


def _validate_param_value(value: Any) -> str | int | float:
    """Validate parameter/result values. Implements BR-02, A10."""
    if isinstance(value, bool):
        raise InvalidInputError("boolean values are not allowed")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not isfinite(value):
            raise InvalidInputError("numeric values must be finite")
        return value
    if isinstance(value, str):
        return value
    raise InvalidInputError("values must be text, int, or finite float")


def validate_entries(entries: Entries | None, name: str) -> Entries:
    """Validate and defensively copy entry maps. Implements BR-02, TC-15/TC-36."""
    if entries is None:
        return {}
    if not isinstance(entries, dict):
        raise InvalidInputError(f"{name} must be a dict")
    out: Entries = {}
    for key, value in entries.items():
        norm_key = _validate_key(key)
        if norm_key in out:
            raise InvalidInputError(f"duplicate key: {norm_key}")
        out[norm_key] = _validate_param_value(value)
    return out


def validate_units(units: dict[str, str] | None, values: Entries, name: str) -> dict[str, str]:
    """Validate unit mapping against value map. Implements BR-20, G1 prep, TC-42."""
    if units is None:
        return {}
    if not isinstance(units, dict):
        raise InvalidInputError(f"{name} must be a dict")
    out: dict[str, str] = {}
    for key, unit in units.items():
        norm_key = _validate_key(key)
        if norm_key in out:
            raise InvalidInputError(f"duplicate unit key: {norm_key}")
        if not isinstance(unit, str):
            raise InvalidInputError("unit labels must be strings")
        trimmed = unit.strip()
        if not trimmed:
            raise InvalidInputError("unit labels cannot be empty")
        if norm_key not in values:
            raise InvalidInputError("unit provided for missing metric")
        if not isinstance(values[norm_key], (int, float)):
            raise InvalidInputError("unit provided for non-numeric metric")
        out[norm_key] = trimmed
    return out


class ExperimentNode:
    """Experiment node aggregate. Implements UC-02/03/04, BR-02/06/07/08/13/16/17, D1/D3/G1/G2/G4."""

    def __init__(
        self,
        node_id: str,
        title: str,
        parameters: Entries,
        notes: str,
        now: datetime,
        copied_from_id: Optional[str] = None,
    ):
        _require_aware_datetime(now, "now")
        self.node_id = _normalize_text(node_id, "node_id")
        self.title = _normalize_text(title, "title")
        self.status: NodeStatus = NodeStatus.PLANNED
        self.notes = _normalize_notes(notes)
        self.parameters = validate_entries(parameters, "parameters")
        self.results: Entries = {}
        self.draft_results: Entries = {}
        self.result_units: dict[str, str] = {}
        self.draft_units: dict[str, str] = {}
        self.parent_ids: list[str] = []
        self.child_ids: list[str] = []
        self.copied_from_id: Optional[str] = None
        if copied_from_id is not None:
            src = _normalize_text(copied_from_id, "copied_from_id")
            self.copied_from_id = src
            self.parent_ids = [src]
        self.link_labels: dict[str, str] = {}
        self.created_at = now
        self.updated_at = now
        self.executed_at: Optional[datetime] = None

    def update_content(self, patch: Patch, now: datetime) -> None:
        """Update mutable content with guards. Implements UC-03, BR-02/05/08/16, D1, G2, G4, TC-18/19/43."""
        _require_aware_datetime(now, "now")
        if not isinstance(patch, Patch):
            raise InvalidInputError("patch must be a Patch")
        if self.is_read_only():
            raise NodeLockedError("node is read-only")

        has_draft = bool(self.draft_results)
        changing_parameters = patch.parameters is not None and patch.parameters != self.parameters
        if changing_parameters and not self.can_edit_parameters():
            raise NodeLockedError("parameters are locked")
        if patch.title is not None and patch.title.strip() != self.title and not self.can_edit_parameters():
            # Title lock follows the same D1 rule after first completion.
            raise NodeLockedError("title is locked")
        if changing_parameters and has_draft and not patch.confirm_clear_draft:
            raise ConfirmationRequiredError("changing parameters would clear draft")

        if patch.draft_units is not None and patch.draft_results is None:
            raise InvalidInputError("draft_units requires draft_results in the same patch")
        if changing_parameters and patch.draft_units is not None and patch.draft_results is None:
            raise InvalidInputError("parameter change cannot supply draft_units without draft_results")

        new_title = self.title
        new_notes = self.notes
        new_parameters = copy_entries(self.parameters)
        new_draft_results = copy_entries(self.draft_results)
        new_draft_units = copy_str_map(self.draft_units)

        if patch.title is not None:
            new_title = _normalize_text(patch.title, "title")
        if patch.notes is not None:
            new_notes = _normalize_notes(patch.notes)
        if patch.parameters is not None:
            new_parameters = validate_entries(patch.parameters, "parameters")
            if changing_parameters and has_draft:
                new_draft_results = {}
                new_draft_units = {}

        if patch.draft_results is not None:
            new_draft_results = validate_entries(patch.draft_results, "draft_results")
            new_draft_units = validate_units(patch.draft_units, new_draft_results, "draft_units")
            # Empty draft payload means no draft and therefore no draft units.
            if not new_draft_results and new_draft_units:
                raise InvalidInputError("draft_units provided for empty draft")
            if not new_draft_results and patch.draft_units is None:
                new_draft_units = {}

        if patch.parameters is not None and changing_parameters and has_draft and patch.draft_results is None:
            # Confirmed parameter change clears any existing draft/units.
            new_draft_results = {}
            new_draft_units = {}

        # Reject patch that only supplies units but no draft payload/new draft.
        if patch.draft_units is not None and patch.draft_results is None:
            # guarded above, keep for clarity
            pass

        if changing_parameters and patch.draft_results is not None and not new_draft_results:
            # parameter change creating no draft is allowed; draft already cleared by change rule
            pass

        changed = (
            new_title != self.title
            or new_notes != self.notes
            or new_parameters != self.parameters
            or new_draft_results != self.draft_results
            or new_draft_units != self.draft_units
        )
        self.title = new_title
        self.notes = new_notes
        self.parameters = new_parameters
        self.draft_results = new_draft_results
        self.draft_units = new_draft_units
        if changed:
            self.updated_at = now

    def start(self, now: datetime) -> None:
        """Start planned work. Implements UC-03, BR-06, TC-13/TC-20."""
        _require_aware_datetime(now, "now")
        if self.status != NodeStatus.PLANNED:
            raise InvalidStateTransitionError("start is only allowed from PLANNED")
        self.status = NodeStatus.IN_PROGRESS
        self.updated_at = now

    def complete(self, metrics: Entries, now: datetime, units: Optional[dict[str, str]] = None) -> None:
        """Complete node with validated metrics. Implements UC-03, G1, BR-07, BR-20, D3, TC-13-16/42."""
        _require_aware_datetime(now, "now")
        if self.status not in {NodeStatus.PLANNED, NodeStatus.IN_PROGRESS}:
            raise InvalidStateTransitionError("complete is only allowed from PLANNED or IN_PROGRESS")
        validated_metrics = validate_entries(metrics, "metrics")
        validated_units = validate_units(units, validated_metrics, "units")
        if not any(isinstance(v, (int, float)) and isfinite(float(v)) for v in validated_metrics.values()):
            raise MissingResultsError("at least one finite numeric metric is required")
        self.results = validated_metrics
        self.result_units = validated_units
        self.draft_results = {}
        self.draft_units = {}
        if self.executed_at is None:
            self.executed_at = now
        self.status = NodeStatus.COMPLETED
        self.updated_at = now

    def abandon(self, now: datetime) -> None:
        """Abandon planned/in-progress work. Implements UC-03, BR-06, TC-20."""
        _require_aware_datetime(now, "now")
        if self.status not in {NodeStatus.PLANNED, NodeStatus.IN_PROGRESS}:
            raise InvalidStateTransitionError("abandon is only allowed from PLANNED or IN_PROGRESS")
        self.status = NodeStatus.ABANDONED
        self.updated_at = now

    def reopen(self, now: datetime) -> None:
        """Reopen completed/abandoned node. Implements UC-03, BR-06/08, D1, TC-18/20/43."""
        _require_aware_datetime(now, "now")
        if self.status == NodeStatus.COMPLETED:
            self.draft_results = copy_entries(self.results)
            self.draft_units = copy_str_map(self.result_units)
            self.results = {}
            self.result_units = {}
            self.status = NodeStatus.PLANNED
            self.updated_at = now
            return
        if self.status == NodeStatus.ABANDONED:
            self.status = NodeStatus.PLANNED
            self.updated_at = now
            return
        raise InvalidStateTransitionError("reopen is only allowed from COMPLETED or ABANDONED")

    def branch_child(self, child_id: str, title: str, overrides: Entries, notes: str, now: datetime) -> "ExperimentNode":
        """Create a branched child copying parameters once. Implements UC-02, BR-04/13."""
        _require_aware_datetime(now, "now")
        child = ExperimentNode(
            node_id=child_id,
            title=title,
            parameters=copy_entries(self.parameters),
            notes=notes,
            now=now,
            copied_from_id=self.node_id,
        )
        override_map = validate_entries(overrides, "overrides")
        child.parameters.update(override_map)
        return child

    def add_parent(self, parent_id: str, label: str) -> None:
        """Add a dashed/structural parent link. Implements UC-04, BR-03/13/18."""
        pid = _normalize_text(parent_id, "parent_id")
        if not isinstance(label, str):
            raise InvalidInputError("label must be a string")
        if pid in self.parent_ids:
            raise InvalidInputError("repeated edge")
        self.parent_ids.append(pid)
        trimmed = label.strip()
        if trimmed:
            self.link_labels[pid] = trimmed

    def remove_parent(self, parent_id: str) -> None:
        """Remove a parent link and label. Implements UC-04, BR-09/13/18."""
        pid = _normalize_text(parent_id, "parent_id")
        if pid not in self.parent_ids:
            raise InvalidInputError("edge does not exist")
        self.parent_ids = [p for p in self.parent_ids if p != pid]
        self.link_labels.pop(pid, None)
        if self.copied_from_id == pid:
            self.copied_from_id = None

    def set_label(self, parent_id: str, label: str) -> None:
        """Set dashed-link label. Implements UC-04, BR-18."""
        pid = _normalize_text(parent_id, "parent_id")
        if pid not in self.parent_ids:
            raise InvalidInputError("edge does not exist")
        if pid == self.copied_from_id:
            raise InvalidInputError("solid edge cannot have a label")
        if not isinstance(label, str):
            raise InvalidInputError("label must be a string")
        trimmed = label.strip()
        if not trimmed:
            raise InvalidInputError("label cannot be empty")
        self.link_labels[pid] = trimmed

    def add_child(self, child_id: str) -> None:
        """Record child adjacency. Implements BR-03, graph rebuild."""
        cid = _normalize_text(child_id, "child_id")
        if cid not in self.child_ids:
            self.child_ids.append(cid)

    def remove_child(self, child_id: str) -> None:
        """Remove child adjacency. Implements BR-09."""
        cid = _normalize_text(child_id, "child_id")
        self.child_ids = [c for c in self.child_ids if c != cid]

    def can_edit_parameters(self) -> bool:
        """Whether parameters/title can be edited. Implements D1, BR-08."""
        return not self.is_read_only() and self.executed_at is None

    def is_read_only(self) -> bool:
        """Whether content is read-only. Implements G2, BR-08."""
        return self.status in {NodeStatus.COMPLETED, NodeStatus.ABANDONED}

    def is_main(self) -> bool:
        """Whether node is a main experiment. Implements BR-13, D5."""
        return self.copied_from_id is None

    def edge_kind(self, parent_id: str) -> EdgeKind:
        """Classify incoming edge. Implements BR-13, BR-18."""
        pid = _normalize_text(parent_id, "parent_id")
        if pid not in self.parent_ids:
            raise InvalidInputError("edge does not exist")
        return EdgeKind.SOLID if pid == self.copied_from_id else EdgeKind.DASHED

    def to_record(self) -> dict[str, object]:
        """Serialize node to a persisted record. Implements BR-12, section 5."""
        return {
            "node_id": self.node_id,
            "title": self.title,
            "status": self.status.value,
            "notes": self.notes,
            "parameters": copy_entries(self.parameters),
            "results": copy_entries(self.results),
            "draft_results": copy_entries(self.draft_results),
            "result_units": copy_str_map(self.result_units),
            "draft_units": copy_str_map(self.draft_units),
            "parent_ids": list(self.parent_ids),
            "copied_from_id": self.copied_from_id,
            "link_labels": copy_str_map(self.link_labels),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "executed_at": self.executed_at,
        }

    @staticmethod
    def from_record(record: dict[str, object]) -> "ExperimentNode":
        """Load node from persisted record. Implements BR-12, section 5, TC-36."""
        if not isinstance(record, dict):
            raise InvalidInputError("record must be a dict")
        required = {
            "node_id", "title", "status", "notes", "parameters", "results", "draft_results",
            "result_units", "draft_units", "parent_ids", "copied_from_id", "link_labels",
            "created_at", "updated_at", "executed_at",
        }
        missing = required - set(record.keys())
        if missing:
            raise InvalidInputError(f"missing record fields: {sorted(missing)}")

        node_id = _normalize_text(record["node_id"], "node_id")  # type: ignore[arg-type]
        title = _normalize_text(record["title"], "title")  # type: ignore[arg-type]
        notes = _normalize_notes(record["notes"])  # type: ignore[arg-type]
        parameters = validate_entries(record["parameters"], "parameters")  # type: ignore[arg-type]
        results = validate_entries(record["results"], "results")  # type: ignore[arg-type]
        draft_results = validate_entries(record["draft_results"], "draft_results")  # type: ignore[arg-type]

        raw_result_units = record["result_units"]
        raw_draft_units = record["draft_units"]
        result_units = validate_units(raw_result_units, results, "result_units")  # type: ignore[arg-type]
        draft_units = validate_units(raw_draft_units, draft_results, "draft_units")  # type: ignore[arg-type]

        status_raw = record["status"]
        if not isinstance(status_raw, str):
            raise InvalidInputError("status must be a string")
        try:
            status = NodeStatus(status_raw)
        except ValueError as e:
            raise InvalidInputError("invalid status") from e

        parent_ids_raw = record["parent_ids"]
        if not isinstance(parent_ids_raw, list) or not all(isinstance(p, str) for p in parent_ids_raw):
            raise InvalidInputError("parent_ids must be a list of strings")
        parent_ids: list[str] = []
        for p in parent_ids_raw:
            pid = _normalize_text(p, "parent_id")
            if pid in parent_ids:
                raise InvalidInputError("duplicate parent_id")
            parent_ids.append(pid)

        copied_from_id_raw = record["copied_from_id"]
        copied_from_id = None
        if copied_from_id_raw is not None:
            copied_from_id = _normalize_text(copied_from_id_raw, "copied_from_id")  # type: ignore[arg-type]
            if copied_from_id not in parent_ids:
                raise InvalidInputError("copied_from_id must be present in parent_ids")

        link_labels_raw = record["link_labels"]
        if not isinstance(link_labels_raw, dict):
            raise InvalidInputError("link_labels must be a dict")
        link_labels: dict[str, str] = {}
        for k, v in link_labels_raw.items():
            pid = _normalize_text(k, "link label key")
            if not isinstance(v, str):
                raise InvalidInputError("link label must be a string")
            label = v.strip()
            if not label:
                raise InvalidInputError("link label cannot be empty")
            if pid not in parent_ids:
                raise InvalidInputError("label references unknown parent")
            if copied_from_id is not None and pid == copied_from_id:
                raise InvalidInputError("solid edge cannot have a label")
            if pid in link_labels:
                raise InvalidInputError("duplicate link label key")
            link_labels[pid] = label

        created_at = record["created_at"]
        updated_at = record["updated_at"]
        executed_at = record["executed_at"]
        _require_aware_datetime(created_at, "created_at")  # type: ignore[arg-type]
        _require_aware_datetime(updated_at, "updated_at")  # type: ignore[arg-type]
        if executed_at is not None:
            _require_aware_datetime(executed_at, "executed_at")  # type: ignore[arg-type]

        node = ExperimentNode.__new__(ExperimentNode)
        node.node_id = node_id
        node.title = title
        node.status = status
        node.notes = notes
        node.parameters = parameters
        node.results = results
        node.draft_results = draft_results
        node.result_units = result_units
        node.draft_units = draft_units
        node.parent_ids = parent_ids
        node.child_ids = []
        node.copied_from_id = copied_from_id
        node.link_labels = link_labels
        node.created_at = created_at  # type: ignore[assignment]
        node.updated_at = updated_at  # type: ignore[assignment]
        node.executed_at = executed_at  # type: ignore[assignment]

        # Status/content consistency checks from BR-07/BR-08/section 5.
        if node.status != NodeStatus.COMPLETED and node.results:
            raise InvalidInputError("only COMPLETED nodes may have official results")
        if node.status != NodeStatus.COMPLETED and node.result_units:
            raise InvalidInputError("only COMPLETED nodes may have official result units")
        if node.status == NodeStatus.COMPLETED:
            if not node.results:
                raise InvalidInputError("completed node must have results")
            if node.draft_results or node.draft_units:
                raise InvalidInputError("completed node cannot have drafts")
            if not any(isinstance(v, (int, float)) and isfinite(float(v)) for v in node.results.values()):
                raise InvalidInputError("completed node must contain a finite numeric metric")
        if node.executed_at is not None and not node.is_read_only() and node.status != NodeStatus.PLANNED:
            # executed_at means it was completed before; lock is represented by executed_at.
            pass
        return node
