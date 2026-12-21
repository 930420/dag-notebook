from __future__ import annotations

from datetime import datetime
from typing import Optional

from .comparator import NodeComparator
from .enums import NodeStatus, StatusAction
from .exceptions import (
    ConfirmationRequiredError,
    InvalidInputError,
    PersistenceError,
    UnknownEntityError,
)
from .graph import ExperimentGraph
from .models import (
    ComparisonTable,
    DeleteImpact,
    GraphSummary,
    LoadReport,
    NodeCard,
    NodeDetails,
    Patch,
    Receipt,
    copy_entries,
    copy_str_map,
)
from .node import ExperimentNode, _require_aware_datetime, _normalize_text
from .repository import NotebookRepository
from .search import GraphSearchEngine, SearchQuery


class NotebookService:
    """Application service. Implements UC-01/02/03/04/05/06, BR-05/09/12, D6 boundary."""

    def __init__(self, repository: NotebookRepository, search_engine: GraphSearchEngine, comparator: NodeComparator):
        self._graphs: dict[str, ExperimentGraph] = {}
        self._isolated: dict[str, list] = {}
        self._repository = repository
        self._search_engine = search_engine
        self._comparator = comparator

    def restore(self) -> LoadReport:
        """Load all projects on startup. Implements UC-01, section 5."""
        report = self._repository.load_all()
        self._graphs = {}
        self._isolated = {}
        for graph in report.graphs:
            self._graphs[graph.project_id] = graph.copy()
        for diag in report.diagnostics:
            self._isolated.setdefault(diag.project_id, []).append(diag)
        # return detached report
        graphs = [g.copy() for g in self._graphs.values()]
        graphs.sort(key=lambda g: g.project_id)
        return LoadReport(graphs=graphs, diagnostics=list(report.diagnostics))

    def _ensure_not_isolated(self, project_id: str) -> None:
        if project_id in self._isolated:
            raise PersistenceError(f"project is isolated: {project_id}", requires_isolation=True)

    def _get_graph(self, project_id: str) -> ExperimentGraph:
        pid = _normalize_text(project_id, "project_id")
        self._ensure_not_isolated(pid)
        graph = self._graphs.get(pid)
        if graph is None:
            raise UnknownEntityError(f"unknown project: {pid}")
        return graph

    def _clone_graph(self, project_id: str) -> ExperimentGraph:
        return self._get_graph(project_id).copy()

    def create_project(self, project_id: str, name: str, now: datetime) -> ExperimentGraph:
        """Create a new project. Implements UC-01, BR-01/12, TC-02/TC-48."""
        _require_aware_datetime(now, "now")
        pid = _normalize_text(project_id, "project_id")
        if pid in self._isolated:
            raise PersistenceError(f"project id is reserved: {pid}")
        if pid in self._graphs:
            raise InvalidInputError(f"project already exists: {pid}")
        candidate = ExperimentGraph(pid, name)
        self._commit(pid, candidate, "create_project", now, publish_if_new=True)
        return candidate.copy()

    def open_project(self, project_id: str) -> ExperimentGraph:
        """Open a project by id. Implements UC-01, section 5."""
        return self._get_graph(project_id).copy()

    def get_projects(self) -> list[ExperimentGraph]:
        """List loaded projects. Implements UC-01."""
        return [self._graphs[k].copy() for k in sorted(self._graphs.keys())]

    def set_project_notes(self, project_id: str, text: str, now: datetime) -> None:
        """Set project notes. Implements UC-01, BR-16."""
        _require_aware_datetime(now, "now")
        candidate = self._clone_graph(project_id)
        candidate.set_project_notes(text)
        self._commit(project_id, candidate, "set_project_notes", now)

    def create_node(self, project_id: str, title: str, parameters: dict, notes: str, now: datetime) -> Receipt:
        """Create node. Implements UC-02, BR-01/02/04/05."""
        _require_aware_datetime(now, "now")
        candidate = self._clone_graph(project_id)
        node = candidate.create_node(title, parameters, notes, now)
        warnings = candidate.find_duplicates(node.node_id)
        self._commit(project_id, candidate, "create_node", now)
        return Receipt(node_id=node.node_id, warnings=warnings)

    def branch_node(
        self,
        project_id: str,
        source_id: str,
        parent_ids: set[str],
        labels: dict[str, str],
        title: str,
        overrides: dict,
        notes: str,
        now: datetime,
    ) -> Receipt:
        """Branch node. Implements UC-02, BR-04/05/13/18."""
        _require_aware_datetime(now, "now")
        candidate = self._clone_graph(project_id)
        node = candidate.branch_child(source_id, parent_ids, labels, title, overrides, notes, now)
        warnings = candidate.find_duplicates(node.node_id)
        self._commit(project_id, candidate, "branch_node", now)
        return Receipt(node_id=node.node_id, warnings=warnings)

    def update_node(self, project_id: str, node_id: str, patch: Patch, now: datetime) -> Receipt:
        """Update node content. Implements UC-03, BR-05/08/16, G2/G4."""
        _require_aware_datetime(now, "now")
        candidate = self._clone_graph(project_id)
        node = candidate.get_node(node_id)
        node.update_content(patch, now)
        warnings = candidate.find_duplicates(node.node_id)
        self._commit(project_id, candidate, "update_node", now)
        return Receipt(node_id=node.node_id, warnings=warnings)

    def change_status(
        self,
        project_id: str,
        node_id: str,
        action: StatusAction,
        metrics: Optional[dict],
        now: datetime,
        units: Optional[dict[str, str]] = None,
    ) -> ExperimentNode:
        """Apply a status action. Implements UC-03, BR-06/07/20."""
        _require_aware_datetime(now, "now")
        if not isinstance(action, StatusAction):
            raise InvalidInputError("action must be a StatusAction")
        candidate = self._clone_graph(project_id)
        node = candidate.get_node(node_id)
        if action == StatusAction.START:
            if metrics is not None or units is not None:
                raise InvalidInputError("START does not accept metrics or units")
            node.start(now)
        elif action == StatusAction.COMPLETE:
            if metrics is None:
                raise InvalidInputError("COMPLETE requires metrics")
            node.complete(metrics, now, units=units)
        elif action == StatusAction.ABANDON:
            if metrics is not None or units is not None:
                raise InvalidInputError("ABANDON does not accept metrics or units")
            node.abandon(now)
        elif action == StatusAction.REOPEN:
            if metrics is not None or units is not None:
                raise InvalidInputError("REOPEN does not accept metrics or units")
            node.reopen(now)
        else:
            raise InvalidInputError("unknown action")
        self._commit(project_id, candidate, action.value.lower(), now)
        return ExperimentNode.from_record(node.to_record())

    def add_link(self, project_id: str, parent_id: str, child_id: str, label: str, now: datetime) -> None:
        """Add dashed link. Implements UC-04, G3, BR-03/13/18."""
        _require_aware_datetime(now, "now")
        candidate = self._clone_graph(project_id)
        candidate.add_link(parent_id, child_id, label)
        self._commit(project_id, candidate, "add_link", now)

    def remove_link(self, project_id: str, parent_id: str, child_id: str, now: datetime) -> None:
        """Remove link. Implements UC-04, BR-09/18."""
        _require_aware_datetime(now, "now")
        candidate = self._clone_graph(project_id)
        candidate.remove_link(parent_id, child_id)
        self._commit(project_id, candidate, "remove_link", now)

    def set_link_label(self, project_id: str, parent_id: str, child_id: str, label: str, now: datetime) -> None:
        """Set dashed link label. Implements UC-04, BR-18."""
        _require_aware_datetime(now, "now")
        candidate = self._clone_graph(project_id)
        candidate.set_link_label(parent_id, child_id, label)
        self._commit(project_id, candidate, "set_link_label", now)

    def preview_delete(self, project_id: str, node_id: str) -> DeleteImpact:
        """Preview delete impact. Implements UC-04, BR-09, D4."""
        graph = self._get_graph(project_id)
        return graph.preview_delete(node_id)

    def delete_node(self, project_id: str, node_id: str, confirmed: bool, now: datetime) -> None:
        """Delete node after confirmation. Implements UC-04, BR-09, D4."""
        _require_aware_datetime(now, "now")
        if not confirmed:
            raise ConfirmationRequiredError("delete requires confirmation")
        candidate = self._clone_graph(project_id)
        candidate.delete_node(node_id)
        self._commit(project_id, candidate, "delete_node", now)

    def suggest_keys(self, project_id: str, prefix: str) -> list[str]:
        """Suggest parameter keys. Implements UC-02/03, BR-15."""
        return self._get_graph(project_id).suggest_keys(prefix)

    def suggest_units(self, project_id: str, metric: str, prefix: str) -> list[str]:
        """Suggest units. Implements UC-03, BR-20."""
        return self._get_graph(project_id).suggest_units(metric, prefix)

    def search(self, project_id: str, query: SearchQuery) -> list[str]:
        """Search nodes. Implements UC-05, BR-10."""
        graph = self._get_graph(project_id)
        return self._search_engine.search(graph.all_nodes(), query)

    def compare(self, project_id: str, base_id: str, target_ids: list[str]) -> ComparisonTable:
        """Compare baseline and targets. Implements UC-06, BR-11/19."""
        graph = self._get_graph(project_id)
        base = graph.get_node(base_id)
        targets = [graph.get_node(tid) for tid in target_ids]
        return self._comparator.compare(base, targets)

    def graph_summary(self, project_id: str) -> GraphSummary:
        """Build graph summary. Implements UC-01/06, BR-17."""
        graph = self._get_graph(project_id)
        cards = []
        for node in graph.all_nodes():
            source = graph.source_of(node.node_id)
            changes = self._comparator.changes(source, node) if source is not None else []
            visible_changes = [c for c in changes if c.kind.name != "UNCHANGED"]
            top = visible_changes[:2]
            score_key = None
            score_value = None
            score_unit = None
            for k in sorted(node.results.keys()):
                v = node.results[k]
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    score_key = k
                    score_value = float(v)
                    score_unit = node.result_units.get(k)
                    break
            cards.append(NodeCard(
                node_id=node.node_id,
                title=node.title,
                status=node.status,
                is_main=node.is_main(),
                source_id=node.copied_from_id,
                change_count=len(visible_changes),
                top_changes=top,
                has_notes=bool(node.notes),
                summary_parameters=copy_entries(node.parameters),
                score_key=score_key,
                score_value=score_value,
                score_unit=score_unit,
            ))
        edges = graph.edges()
        return GraphSummary(project_id=graph.project_id, name=graph.name, cards=cards, edges=edges)

    def inspect(self, project_id: str, node_id: str) -> NodeDetails:
        """Inspect node details as detached copy. Implements UC-03/06, BR-17/19, TC-44."""
        graph = self._get_graph(project_id)
        node = graph.get_node(node_id)
        source = graph.source_of(node_id)
        changes = self._comparator.changes(source, node) if source is not None else []
        result_table = None
        if source is not None:
            result_table = self._comparator.compare(source, [node])
        # Decision 2: node must be deep detached copy.
        detached = ExperimentNode.from_record(node.to_record())
        return NodeDetails(node=detached, source_id=node.copied_from_id, changes=changes, result_table=result_table)

    def _commit(
        self,
        project_id: str,
        candidate: ExperimentGraph,
        action: str,
        now: datetime,
        restored_from: Optional[int] = None,
        publish_if_new: bool = False,
    ) -> None:
        """Persist candidate then publish. Implements BR-12, section 5."""
        pid = _normalize_text(project_id, "project_id")
        if pid in self._isolated:
            raise PersistenceError(f"project is isolated: {pid}", requires_isolation=True)
        if not publish_if_new and pid not in self._graphs:
            raise UnknownEntityError(f"unknown project: {pid}")
        try:
            result = self._repository.save(candidate, action, now, restored_from=restored_from)
        except PersistenceError as e:
            if getattr(e, "requires_isolation", False):
                self._graphs.pop(pid, None)
                self._isolated.setdefault(pid, []).append(e)  # marker; report source of truth remains repo/load
            raise
        # Core saves only working copy.
        if result is not None:
            # Should not happen in core, but keep safe.
            pass
        self._graphs[pid] = candidate.copy()

