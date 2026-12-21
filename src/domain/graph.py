from __future__ import annotations

from datetime import datetime
import re
from typing import Optional

from .enums import EdgeKind, WarningReason
from .exceptions import CycleDetectedError, InvalidInputError, UnknownEntityError
from .models import DeleteImpact, DuplicateWarning, EdgeView, Entries, copy_entries, copy_str_map
from .node import ExperimentNode, _normalize_text, _require_aware_datetime, validate_entries


_ID_RE = re.compile(r"E(\d{3,})$")


def _normalize_title_for_compare(title: str) -> str:
    return " ".join(title.strip().lower().split())


class ExperimentGraph:
    """Project graph aggregate. Implements UC-01/02/04/05/06, BR-01/03/04/05/09/13/15/16."""

    def __init__(self, project_id: str, name: str, next_seq: int = 1, project_notes: str = ""):
        pid = _normalize_text(project_id, "project_id")
        if not re.fullmatch(r"[a-z0-9_-]+", pid):
            raise InvalidInputError("project_id has invalid format")
        if not isinstance(next_seq, int) or next_seq < 1:
            raise InvalidInputError("next_seq must be >= 1")
        if not isinstance(project_notes, str):
            raise InvalidInputError("project_notes must be a string")
        self.project_id = pid
        self.name = _normalize_text(name, "name")
        self.project_notes = project_notes
        self.next_seq = next_seq
        self._nodes: dict[str, ExperimentNode] = {}

    def set_project_notes(self, text: str) -> None:
        """Set project notes. Implements UC-01, BR-16."""
        if not isinstance(text, str):
            raise InvalidInputError("project_notes must be a string")
        self.project_notes = text

    def _alloc_id(self) -> str:
        node_id = f"E{self.next_seq:03d}"
        self.next_seq += 1
        return node_id

    def create_node(self, title: str, parameters: Entries, notes: str, now: datetime) -> ExperimentNode:
        """Create a new planned node. Implements UC-02, BR-01/02/04."""
        node = ExperimentNode(self._alloc_id(), title, parameters, notes, now)
        self._nodes[node.node_id] = node
        return node

    def branch_child(
        self,
        source_id: str,
        parent_ids: set[str],
        labels: dict[str, str],
        title: str,
        overrides: Entries,
        notes: str,
        now: datetime,
    ) -> ExperimentNode:
        """Branch a child from source with optional extra dashed parents. Implements UC-02, BR-04/13/18."""
        if not isinstance(parent_ids, set) or not all(isinstance(p, str) for p in parent_ids):
            raise InvalidInputError("parent_ids must be a set of strings")
        if not isinstance(labels, dict) or not any(isinstance(k, str) and isinstance(v, str) for k, v in labels.items()) and not all(isinstance(k, str) and isinstance(v, str) for k, v in labels.items()):
            # allow empty dict; reject bad types
            if not (isinstance(labels, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in labels.items())):
                raise InvalidInputError("labels must be a dict[str, str]")
        source_key = _normalize_text(source_id, "source_id")
        if source_key not in parent_ids:
            raise InvalidInputError("source_id must be included in parent_ids")
        source = self.get_node(source_key)
        for pid in parent_ids:
            self.get_node(pid)
        child_id = self._alloc_id()
        # branch_child validates title/overrides/notes via node constructors.
        child = source.branch_child(child_id, title, overrides, notes, now)
        source.add_child(child.node_id)
        # Additional parents in numeric ID order, excluding source.
        for pid in sorted((p for p in parent_ids if p != source_key), key=self._node_sort_key):
            parent = self.get_node(pid)
            label = labels.get(pid, "")
            parent.add_child(child.node_id)
            child.add_parent(pid, label)
        self._nodes[child.node_id] = child
        return child

    def insert_node(self, node: ExperimentNode) -> None:
        """Insert loaded node without rewiring. Implements section 5 loading."""
        if not isinstance(node, ExperimentNode):
            raise InvalidInputError("node must be an ExperimentNode")
        if node.node_id in self._nodes:
            raise InvalidInputError("duplicate node_id")
        self._nodes[node.node_id] = node

    def get_node(self, node_id: str) -> ExperimentNode:
        """Get node by id. Implements UC-03/04/06."""
        nid = _normalize_text(node_id, "node_id")
        node = self._nodes.get(nid)
        if node is None:
            raise UnknownEntityError(f"unknown node: {nid}")
        return node

    @staticmethod
    def _node_sort_key(node_id: str) -> tuple[int, str]:
        m = _ID_RE.fullmatch(node_id)
        if m:
            return (int(m.group(1)), node_id)
        return (10**9, node_id)

    def all_nodes(self) -> list[ExperimentNode]:
        """Return nodes in ascending numeric ID order. Implements BR-10, UC-01."""
        return [self._nodes[nid] for nid in sorted(self._nodes.keys(), key=self._node_sort_key)]

    def edges(self) -> list[EdgeView]:
        """Return edge views. Implements UC-04/06, BR-13/18."""
        out: list[EdgeView] = []
        for child in self.all_nodes():
            for pid in child.parent_ids:
                kind = child.edge_kind(pid)
                label = "" if kind == EdgeKind.SOLID else child.link_labels.get(pid, "")
                out.append(EdgeView(parent_id=pid, child_id=child.node_id, kind=kind, label=label))
        return out

    def source_of(self, node_id: str) -> Optional[ExperimentNode]:
        """Return active solid source if present. Implements BR-17, D10."""
        node = self.get_node(node_id)
        if node.copied_from_id is None:
            return None
        if node.copied_from_id not in self._nodes:
            return None
        return self._nodes[node.copied_from_id]

    def add_link(self, parent_id: str, child_id: str, label: str) -> None:
        """Add dashed link after cycle/validation checks. Implements UC-04, G3, BR-03/13/18."""
        parent = self.get_node(parent_id)
        child = self.get_node(child_id)
        if parent.node_id in child.parent_ids:
            raise InvalidInputError("repeated edge")
        if self._would_create_cycle(parent.node_id, child.node_id):
            raise CycleDetectedError("link would create a cycle")
        parent.add_child(child.node_id)
        child.add_parent(parent.node_id, label)

    def remove_link(self, parent_id: str, child_id: str) -> None:
        """Remove an existing link. Implements UC-04, BR-09/18."""
        parent = self.get_node(parent_id)
        child = self.get_node(child_id)
        if parent.node_id not in child.parent_ids:
            raise InvalidInputError("edge does not exist")
        child.remove_parent(parent.node_id)
        parent.remove_child(child.node_id)

    def set_link_label(self, parent_id: str, child_id: str, label: str) -> None:
        """Set label on an existing dashed link. Implements UC-04, BR-18."""
        self.get_node(parent_id)
        child = self.get_node(child_id)
        child.set_label(parent_id, label)

    def preview_delete(self, node_id: str) -> DeleteImpact:
        """Preview deletion impact. Implements UC-04, D4, BR-09."""
        node = self.get_node(node_id)
        children = list(node.child_ids)
        promoted: list[str] = []
        new_roots: list[str] = []
        for cid in children:
            child = self.get_node(cid)
            if child.copied_from_id == node.node_id:
                promoted.append(cid)
            remaining = [p for p in child.parent_ids if p != node.node_id]
            if not remaining:
                new_roots.append(cid)
        return DeleteImpact(target_id=node.node_id, children=children, promoted=promoted, new_roots=new_roots)

    def delete_node(self, node_id: str) -> None:
        """Delete node and rewire direct relations. Implements UC-04, D4, BR-09."""
        node = self.get_node(node_id)
        for cid in list(node.child_ids):
            child = self.get_node(cid)
            child.remove_parent(node.node_id)
        for pid in list(node.parent_ids):
            if pid in self._nodes:
                parent = self._nodes[pid]
                parent.remove_child(node.node_id)
        del self._nodes[node.node_id]

    def find_duplicates(self, node_id: str) -> list[DuplicateWarning]:
        """Find duplicate title/parameters. Implements UC-02, BR-05."""
        node = self.get_node(node_id)
        title_key = _normalize_title_for_compare(node.title)
        params = copy_entries(node.parameters)
        title_matches: list[str] = []
        param_matches: list[str] = []
        for other in self.all_nodes():
            if other.node_id == node.node_id:
                continue
            if _normalize_title_for_compare(other.title) == title_key:
                title_matches.append(other.node_id)
            if other.parameters and other.parameters == params and params:
                param_matches.append(other.node_id)
            elif not params and not other.parameters:
                # empty maps: do not treat as parameter duplicate unless spec says; BR-05 compares nonempty? says "Compare entire nonempty parameter maps..."
                pass
        warnings: list[DuplicateWarning] = []
        if title_matches:
            warnings.append(DuplicateWarning(reason=WarningReason.TITLE, matching_ids=title_matches))
        if param_matches:
            warnings.append(DuplicateWarning(reason=WarningReason.PARAMETERS, matching_ids=param_matches))
        return warnings

    def suggest_keys(self, prefix: str) -> list[str]:
        """Suggest parameter keys by case-insensitive prefix. Implements UC-02/03, BR-15."""
        if not isinstance(prefix, str):
            raise InvalidInputError("prefix must be a string")
        p = prefix.strip()
        if not p:
            return []
        seen: dict[str, str] = {}
        p_low = p.lower()
        for node in self.all_nodes():
            for key in node.parameters.keys():
                if key.lower().startswith(p_low) and key.lower() not in seen:
                    seen[key.lower()] = key
        return sorted(seen.values(), key=lambda s: s.lower())

    def suggest_units(self, metric: str, prefix: str) -> list[str]:
        """Suggest units for metric key in this project. Implements UC-03, BR-20."""
        metric_key = _normalize_text(metric, "metric")
        if not isinstance(prefix, str):
            raise InvalidInputError("prefix must be a string")
        p = prefix.strip()
        units: set[str] = set()
        for node in self.all_nodes():
            for src_map, src_values in ((node.result_units, node.results), (node.draft_units, node.draft_results)):
                unit = src_map.get(metric_key)
                if unit is None:
                    continue
                value = src_values.get(metric_key)
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    continue
                units.add(unit)
        out = sorted(units)
        if p:
            p_low = p.lower()
            out = [u for u in out if u.lower().startswith(p_low)]
        return out

    def rebuild_links(self) -> list[str]:
        """Validate parent refs/cycles and rebuild child_ids. Implements section 5 loading."""
        problems: list[str] = []
        for node in self._nodes.values():
            node.child_ids = []
        # validate references
        for node in self.all_nodes():
            for pid in node.parent_ids:
                if pid not in self._nodes:
                    problems.append(f"missing parent {pid} for {node.node_id}")
            if node.copied_from_id is not None and node.copied_from_id not in node.parent_ids:
                problems.append(f"copied_from_id missing from parent_ids for {node.node_id}")
            for pid in node.link_labels.keys():
                if pid not in node.parent_ids:
                    problems.append(f"label references unknown parent {pid} for {node.node_id}")
                if node.copied_from_id == pid:
                    problems.append(f"solid edge has label for {node.node_id}")
        if problems:
            return problems
        # cycle detection
        visited: set[str] = set()
        stack: set[str] = set()

        def dfs(nid: str) -> bool:
            visited.add(nid)
            stack.add(nid)
            node = self._nodes[nid]
            for cid in [c.node_id for c in self.all_nodes() if nid in self._nodes[c.node_id].parent_ids]:
                if cid not in visited:
                    if dfs(cid):
                        return True
                elif cid in stack:
                    return True
            stack.remove(nid)
            return False

        # build child links first for traversal
        for node in self.all_nodes():
            for pid in node.parent_ids:
                parent = self._nodes.get(pid)
                if parent is not None and node.node_id not in parent.child_ids:
                    parent.child_ids.append(node.node_id)
        # detect cycles
        for nid in list(self._nodes.keys()):
            if nid not in visited:
                # DFS over child edges
                pass
        # simpler cycle check
        visited.clear()
        stack.clear()

        def dfs2(nid: str) -> bool:
            visited.add(nid)
            stack.add(nid)
            for child_id in self._nodes[nid].child_ids:
                if child_id not in visited:
                    if dfs2(child_id):
                        return True
                elif child_id in stack:
                    return True
            stack.remove(nid)
            return False

        for nid in sorted(self._nodes.keys(), key=self._node_sort_key):
            if nid not in visited and dfs2(nid):
                problems.append("cycle detected")
                break
        return problems

    def copy(self) -> "ExperimentGraph":
        """Deep-copy graph for service transactions. Implements BR-12, TC-44."""
        clone = ExperimentGraph(self.project_id, self.name, self.next_seq, self.project_notes)
        for node in self.all_nodes():
            clone.insert_node(ExperimentNode.from_record(node.to_record()))
        problems = clone.rebuild_links()
        if problems:
            raise InvalidInputError("cannot copy invalid graph: " + "; ".join(problems))
        return clone

    def _would_create_cycle(self, parent_id: str, child_id: str) -> bool:
        """Check whether adding parent->child creates cycle. Implements G3, BR-03."""
        if parent_id == child_id:
            return True
        # DFS from child down child_ids to see if reaches parent
        stack = [child_id]
        seen: set[str] = set()
        while stack:
            cur = stack.pop()
            if cur == parent_id:
                return True
            if cur in seen:
                continue
            seen.add(cur)
            node = self._nodes.get(cur)
            if node is None:
                continue
            stack.extend(node.child_ids)
        return False
