import pytest
from datetime import datetime, timezone

from src.domain import (
    NotebookService,
    GraphSearchEngine,
    NodeComparator,
    ExperimentGraph,
    ExperimentNode,
    SearchQuery,
    Patch,
    NodeStatus,
    StatusAction,
    InvalidInputError,
    UnknownEntityError,
    ConfirmationRequiredError,
    PersistenceError,
    LoadReport,
    LoadDiagnostic,
)


class InMemoryNotebookRepository:
    """In-memory fake repository for core V1.8 tests. Implements BR-12 boundary (no D6 methods)."""

    def __init__(self, graphs=None, diagnostics=None):
        self.saved_graphs = {}
        self.save_calls = []
        self.fail_next_save = False
        self.fail_with_isolation = False
        self._graphs = {g.project_id: g.copy() for g in (graphs or [])}
        self._diagnostics = list(diagnostics or [])

    def load_all(self) -> LoadReport:
        return LoadReport(graphs=[g.copy() for g in self._graphs.values()], diagnostics=list(self._diagnostics))

    def save(self, graph: ExperimentGraph, action: str, now: datetime, restored_from=None):
        if self.fail_next_save:
            self.fail_next_save = False
            raise PersistenceError("simulated save failure", requires_isolation=self.fail_with_isolation)
        # store detached copy
        self._graphs[graph.project_id] = graph.copy()
        self.save_calls.append({
            "project_id": graph.project_id,
            "action": action,
            "now": now,
            "restored_from": restored_from,
            "graph": graph.copy(),
        })
        return None


def make_service(graphs=None, diagnostics=None):
    repo = InMemoryNotebookRepository(graphs=graphs, diagnostics=diagnostics)
    svc = NotebookService(repo, GraphSearchEngine(), NodeComparator())
    return svc, repo


def test_restore_and_open_project_tc03(t0):
    """Verifies TC-03/UC-01 main, 1b/section 5: valid project loads, damaged isolated."""
    g = ExperimentGraph("svm-lab", "SVM Lab")
    e1 = g.create_node("n1", {}, "", t0)
    e2 = g.create_node("n2", {}, "", t0)
    # simulate bad project as diagnostic from repository (missing parent)
    bad = LoadDiagnostic(project_id="bad", file="E002.md", cause="missing parent E009")
    svc, repo = make_service(graphs=[g], diagnostics=[bad])
    report = svc.restore()
    assert [p.project_id for p in report.graphs] == ["svm-lab"]
    opened = svc.open_project("svm-lab")
    assert opened.get_node("E001").child_ids == []
    assert opened.get_node("E002").child_ids == []
    assert len(report.diagnostics) == 1
    d = report.diagnostics[0]
    assert d.project_id == "bad"
    assert d.file == "E002.md"
    assert "E009" in d.cause or "missing" in d.cause.lower()
    with pytest.raises(PersistenceError):
        svc.open_project("bad")
    with pytest.raises(PersistenceError):
        svc.create_node("bad", "x", {}, "", t0)
    assert all(c["project_id"] != "bad" for c in repo.save_calls)


def test_create_project_reserves_isolated_id_tc48(t0):
    """Verifies TC-48/decision 3/BR-12: isolated IDs cannot be recreated."""
    bad = LoadDiagnostic(project_id="bad", file="nodes/E001.md", cause="source outside parents")
    svc, repo = make_service(graphs=[], diagnostics=[bad])
    svc.restore()
    with pytest.raises(PersistenceError):
        svc.create_project("bad", "Bad", t0)
    assert repo.save_calls == []
    # healthy project still works
    svc.create_project("ok", "OK", t0)
    svc.set_project_notes("ok", "note", t0)
    assert svc.open_project("ok").project_notes == "note"


def test_create_project_rejects_existing_tc02(t0):
    """Verifies TC-02/UC-01 2a/BR-01: duplicate/blank names rejected; no extra save."""
    svc, repo = make_service()
    svc.restore()
    svc.create_project("svm-lab", "SVM Lab", t0)
    with pytest.raises(InvalidInputError):
        svc.create_project("svm-lab", "SVM Lab", t0)  # duplicate
    with pytest.raises(InvalidInputError):
        svc.create_project("svm-lab", "svm-lab", t0)
    with pytest.raises(InvalidInputError):
        svc.create_project("p2", "  ", t0)
    assert [c["project_id"] for c in repo.save_calls] == ["svm-lab"]
    assert len(svc.get_projects()) == 1


def test_create_branch_update_return_receipts_and_warnings(t0):
    """Verifies TC-08/TC-11/UC-02/BR-05: service returns receipts with duplicate warnings."""
    svc, _ = make_service()
    svc.restore()
    svc.create_project("p", "P", t0)
    r1 = svc.create_node("p", "SOM + SVM", {"C": 1}, "", t0)
    assert r1.node_id == "E001"
    assert r1.warnings == []
    r2 = svc.create_node("p", "SOM + SVM", {"C": 2}, "", t0)
    assert any(w.reason.name == "TITLE" for w in r2.warnings)
    r3 = svc.branch_node("p", "E001", {"E001"}, {}, "child", {}, "", t0)
    assert r3.node_id == "E003"
    # update title to duplicate
    r4 = svc.update_node("p", "E003", Patch(title="SOM + SVM"), t0)
    assert any(w.reason.name == "TITLE" for w in r4.warnings)


def test_change_status_mapping_and_guards(t0, t1):
    """Verifies TC-13/TC-14/TC-16/UC-03/BR-06/BR-07: status action mapping and arg validation."""
    svc, _ = make_service()
    svc.restore()
    svc.create_project("p", "P", t0)
    svc.create_node("p", "n", {}, "", t0)
    n = svc.change_status("p", "E001", StatusAction.START, None, t0)
    assert n.status == NodeStatus.IN_PROGRESS
    with pytest.raises(InvalidInputError):
        svc.change_status("p", "E001", StatusAction.START, {"F1": 1}, t0)
    with pytest.raises(InvalidInputError):
        svc.change_status("p", "E001", StatusAction.COMPLETE, None, t1)
    n2 = svc.change_status("p", "E001", StatusAction.COMPLETE, {"F1": 0.1}, t1, units={"F1": "ratio"})
    assert n2.status == NodeStatus.COMPLETED
    assert n2.result_units == {"F1": "ratio"}
    n3 = svc.change_status("p", "E001", StatusAction.REOPEN, None, t1)
    assert n3.status == NodeStatus.PLANNED
    n4 = svc.change_status("p", "E001", StatusAction.ABANDON, None, t1)
    assert n4.status == NodeStatus.ABANDONED


def test_delete_requires_confirmation_and_preview(t0, t1):
    """Verifies TC-24/UC-04/D4/BR-09: delete needs confirmation; preview available."""
    svc, _ = make_service()
    svc.restore()
    svc.create_project("p", "P", t0)
    svc.create_node("p", "a", {}, "", t0)
    svc.create_node("p", "b", {}, "", t0)
    svc.branch_node("p", "E001", {"E001"}, {}, "c", {}, "", t0)
    impact = svc.preview_delete("p", "E001")
    assert impact.children == ["E003"]
    assert impact.promoted == ["E003"]
    with pytest.raises(ConfirmationRequiredError):
        svc.delete_node("p", "E001", confirmed=False, now=t1)
    assert svc.open_project("p").get_node("E001").node_id == "E001"
    svc.delete_node("p", "E001", confirmed=True, now=t1)
    with pytest.raises(UnknownEntityError):
        svc.open_project("p").get_node("E001")


def test_search_compare_suggest_delegate(t0, t1):
    """Verifies TC-12/TC-27/TC-29/UC-05/UC-06/BR-15/BR-20: service delegates search/compare/suggest."""
    svc, _ = make_service()
    svc.restore()
    svc.create_project("p", "P", t0)
    svc.create_node("p", "n1", {"learning_rate": 0.1, "C": 1}, "", t0)
    svc.create_node("p", "n2", {"C": 10}, "", t0)
    assert svc.suggest_keys("p", "lea") == ["learning_rate"]
    svc.change_status("p", "E001", StatusAction.COMPLETE, {"F1": 0.6}, t1, units={"F1": "ratio"})
    svc.change_status("p", "E002", StatusAction.COMPLETE, {"F1": 0.8}, t1, units={"F1": "ratio"})
    assert svc.suggest_units("p", "F1", "") == ["ratio"]
    ids = svc.search("p", SearchQuery(text="n1"))
    assert ids == ["E001"]
    table = svc.compare("p", "E001", ["E002"])
    assert table.columns == ["E001", "E002"]


def test_inspect_and_graph_summary_are_detached_tc44(t0, t1):
    """Verifies TC-44/decision 2: returned nodes/details/summaries are detached."""
    svc, _ = make_service()
    svc.restore()
    svc.create_project("p", "P", t0)
    svc.create_node("p", "n1", {"C": 1, "nested": "x"}, "", t0)
    svc.change_status("p", "E001", StatusAction.COMPLETE, {"F1": 1.0}, t1, units={"F1": "ratio"})

    details = svc.inspect("p", "E001")
    details.node.title = "MUTATED"
    details.node.parameters["C"] = 999
    details.node.results["F1"] = 999
    details.node.result_units["F1"] = "pct"
    # mutate nested structures in returned changes/table should not affect service? table is frozen dataclass

    details2 = svc.inspect("p", "E001")
    assert details2.node.title == "n1"
    assert details2.node.parameters["C"] == 1
    assert details2.node.results["F1"] == 1.0
    assert details2.node.result_units["F1"] == "ratio"

    summary = svc.graph_summary("p")
    summary.cards[0].summary_parameters["C"] = 123
    summary2 = svc.graph_summary("p")
    assert summary2.cards[0].summary_parameters["C"] == 1

    opened = svc.open_project("p")
    opened.get_node("E001").parameters["C"] = 77
    assert svc.open_project("p").get_node("E001").parameters["C"] == 1


def test_service_returns_detached_node_from_change_status_tc44(t0, t1):
    """Verifies TC-44/decision 2: change_status returns detached node copy."""
    svc, _ = make_service()
    svc.restore()
    svc.create_project("p", "P", t0)
    svc.create_node("p", "n1", {"C": 1}, "", t0)
    node = svc.change_status("p", "E001", StatusAction.START, None, t0)
    node.title = "hacked"
    node.parameters["C"] = 99
    assert svc.open_project("p").get_node("E001").title == "n1"
    assert svc.open_project("p").get_node("E001").parameters["C"] == 1


def test_failed_save_does_not_publish_candidate(t0, t1):
    """Verifies TC-34/BR-12: failed save leaves old graph published."""
    svc, repo = make_service()
    svc.restore()
    svc.create_project("p", "P", t0)
    svc.create_node("p", "n1", {}, "", t0)
    repo.fail_next_save = True
    with pytest.raises(PersistenceError):
        svc.create_node("p", "n2", {}, "", t1)
    g = svc.open_project("p")
    assert [n.node_id for n in g.all_nodes()] == ["E001"]
    # next call succeeds and uses next seq from published graph
    r = svc.create_node("p", "n2", {}, "", t1)
    assert r.node_id == "E002"


def test_failed_save_with_isolation_blocks_project(t0, t1):
    """Verifies TC-48/BR-12/section 5: isolation-required failure blocks project."""
    svc, repo = make_service()
    svc.restore()
    svc.create_project("p", "P", t0)
    svc.create_project("ok", "OK", t0)
    repo.fail_next_save = True
    repo.fail_with_isolation = True
    with pytest.raises(PersistenceError):
        svc.set_project_notes("p", "x", t1)
    with pytest.raises(PersistenceError):
        svc.open_project("p")
    # other project still usable
    svc.set_project_notes("ok", "fine", t1)
    assert svc.open_project("ok").project_notes == "fine"


def test_link_label_delete_and_timestamps_saved(t0, t1):
    """Verifies TC-35/TC-46/UC-04/BR-12: link operations go through commit and save caller now."""
    svc, repo = make_service()
    svc.restore()
    svc.create_project("p", "P", t0)
    svc.create_node("p", "a", {}, "", t0)
    svc.create_node("p", "b", {}, "", t0)
    svc.create_node("p", "c", {}, "", t0)
    repo.save_calls.clear()
    svc.add_link("p", "E001", "E002", "rel", t1)
    svc.set_link_label("p", "E001", "E002", "R2", t1)
    svc.remove_link("p", "E001", "E002", t1)
    assert [c["action"] for c in repo.save_calls] == ["add_link", "set_link_label", "remove_link"]
    assert all(c["now"] == t1 for c in repo.save_calls)
    # node timestamps unchanged by link-only edits
    n = svc.open_project("p").get_node("E002")
    assert n.updated_at == t0
    assert n.created_at == t0


def test_compare_missing_entity_raises(t0):
    """Verifies TC-30/UC-06/BR-11: unknown ids rejected."""
    svc, _ = make_service()
    svc.restore()
    svc.create_project("p", "P", t0)
    svc.create_node("p", "a", {}, "", t0)
    with pytest.raises(UnknownEntityError):
        svc.compare("p", "E999", ["E001"])
