from datetime import datetime, timezone

import pytest

from src.domain import (
    ConfirmationRequiredError,
    ExperimentGraph,
    GraphSearchEngine,
    InvalidInputError,
    LoadDiagnostic,
    NodeComparator,
    NodeStatus,
    NotebookService,
    Patch,
    PersistenceError,
    SearchQuery,
    StatusAction,
)


class InMemoryNotebookRepository:
    """In-memory fake for test-plan coverage. Implements BR-12 boundary; no D6 methods."""

    def __init__(self, graphs=None, diagnostics=None):
        self._graphs = {g.project_id: g.copy() for g in (graphs or [])}
        self._diagnostics = list(diagnostics or [])
        self.save_calls = []
        self.fail_next_save = False

    def load_all(self):
        from src.domain import LoadReport
        return LoadReport(graphs=[g.copy() for g in self._graphs.values()], diagnostics=list(self._diagnostics))

    def save(self, graph, action, now, restored_from=None):
        if self.fail_next_save:
            self.fail_next_save = False
            raise PersistenceError("simulated save failure")
        self._graphs[graph.project_id] = graph.copy()
        self.save_calls.append({"project_id": graph.project_id, "action": action, "now": now, "graph": graph.copy()})
        return None


def make_service(graphs=None, diagnostics=None):
    repo = InMemoryNotebookRepository(graphs=graphs, diagnostics=diagnostics)
    return NotebookService(repo, GraphSearchEngine(), NodeComparator()), repo


def test_tc04_restore_isolates_cycle_project(t0):
    """Verifies TC-04/UC-01 1b/BR-03: cyclic project isolated, other projects remain usable."""
    ok = ExperimentGraph("ok", "OK")
    ok.create_node("n", {}, "", t0)
    diagnostics = [LoadDiagnostic(project_id="loop", file="nodes/E001.md", cause="cycle detected")]
    svc, _ = make_service(graphs=[ok], diagnostics=diagnostics)
    report = svc.restore()
    assert any(d.project_id == "loop" and "cycle" in d.cause.lower() for d in report.diagnostics)
    assert any(g.project_id == "ok" for g in report.graphs)
    assert svc.open_project("ok").project_id == "ok"
    with pytest.raises(PersistenceError):
        svc.open_project("loop")


def test_tc05_restore_empty_repository():
    """Verifies TC-05/UC-01 1a: empty repository yields no projects and no diagnostics."""
    svc, _ = make_service()
    report = svc.restore()
    assert report.graphs == []
    assert report.diagnostics == []
    assert svc.get_projects() == []


def test_tc07_create_node_rejects_invalid_entries(t0):
    """Verifies TC-07/UC-02 3a/BR-02: invalid create entries rejected without save or ID use."""
    svc, repo = make_service()
    svc.restore()
    svc.create_project("svm-lab", "SVM Lab", t0)
    repo.save_calls.clear()
    bad_inputs = [
        ("  ", {}),
        ("ok", {"": 1}),
        ("ok", {"use_bn": True}),
        ("ok", {"lr": float("nan")}),
        ("ok", {"lr": float("inf")}),
        ("ok", {"layers": [1, 2]}),
        ("ok", {"x": None}),
    ]
    for title, params in bad_inputs:
        with pytest.raises(InvalidInputError):
            svc.create_node("svm-lab", title, params, "", t0)
    assert repo.save_calls == []
    graph = svc.open_project("svm-lab")
    assert graph.all_nodes() == []
    assert graph.next_seq == 1


def test_tc08_branch_fixture_details_and_warnings(t0):
    """Verifies TC-08/UC-02 main/BR-04/05/13: branch copies params once and records lineage/warnings."""
    svc, _ = make_service()
    svc.restore()
    svc.create_project("svm-lab", "SVM Lab", t0)
    svc.create_node("svm-lab", "SOM + SVM", {"kernel": "rbf", "C": 1}, "", t0)
    svc.create_node("svm-lab", "K-Means + SVM", {"kernel": "rbf", "C": 10}, "", t0)
    svc.create_node("svm-lab", "GMM + SVM", {"kernel": "rbf", "C": 5}, "", t0)
    e1_before = svc.open_project("svm-lab").get_node("E001").to_record()
    e2_before = svc.open_project("svm-lab").get_node("E002").to_record()
    receipt = svc.branch_node(
        "svm-lab",
        "E001",
        {"E001", "E002"},
        {"E002": "C"},
        "SOM + SVM",
        {},
        "",
        t0,
    )
    g = svc.open_project("svm-lab")
    e4 = g.get_node(receipt.node_id)
    e1 = g.get_node("E001")
    e2 = g.get_node("E002")
    assert e4.parameters == {"kernel": "rbf", "C": 1}
    assert e4.parameters is not e1.parameters
    assert e4.copied_from_id == "E001"
    assert e4.parent_ids == ["E001", "E002"]
    assert e4.link_labels == {"E002": "C"}
    assert e4.results == {}
    assert e4.notes == ""
    reasons = [w.reason.name for w in receipt.warnings]
    assert "TITLE" in reasons
    assert "PARAMETERS" in reasons
    assert all("E001" in w.matching_ids for w in receipt.warnings)
    assert e1.to_record() == e1_before
    assert e2.to_record() == e2_before
    assert e1.child_ids == ["E004"]
    assert e2.child_ids == ["E004"]


def test_tc33_project_notes_do_not_leak_into_nodes_or_search(t0):
    """Verifies TC-33/BR-16: project notes saved separately; branch notes empty; node search ignores project notes."""
    svc, _ = make_service()
    svc.restore()
    svc.create_project("svm-lab", "SVM Lab", t0)
    svc.create_node("svm-lab", "n1", {}, "node note", t0)
    before = svc.open_project("svm-lab").get_node("E001").to_record()
    svc.set_project_notes("svm-lab", "Dataset: SECOM", t0)
    assert svc.open_project("svm-lab").project_notes == "Dataset: SECOM"
    assert svc.open_project("svm-lab").get_node("E001").to_record() == before
    svc.branch_node("svm-lab", "E001", {"E001"}, {}, "child", {}, "", t0)
    assert svc.open_project("svm-lab").get_node("E002").notes == ""
    assert svc.search("svm-lab", SearchQuery(text="SECOM")) == []


def test_tc35_read_only_calls_do_not_save(t0):
    """Verifies TC-35/BR-12: read-only service calls do not write."""
    svc, repo = make_service()
    svc.restore()
    svc.create_project("svm-lab", "SVM Lab", t0)
    svc.create_node("svm-lab", "a", {}, "", t0)
    svc.create_node("svm-lab", "b", {}, "", t0)
    svc.change_status("svm-lab", "E001", StatusAction.COMPLETE, {"F1": 0.1}, t0, units={"F1": "ratio"})
    repo.save_calls.clear()
    svc.search("svm-lab", SearchQuery())
    svc.compare("svm-lab", "E001", ["E002"])
    svc.preview_delete("svm-lab", "E001")
    svc.inspect("svm-lab", "E001")
    svc.graph_summary("svm-lab")
    svc.open_project("svm-lab")
    assert repo.save_calls == []


def test_tc46_full_core_workflow(t0, t1):
    """Verifies TC-46/BR-12: full fake workflow saves caller time, no revisions, preserved after reload."""
    svc, repo = make_service()
    svc.restore()
    svc.create_project("svm-lab", "SVM Lab", t0)
    svc.create_node("svm-lab", "a", {}, "", t0)
    svc.create_node("svm-lab", "b", {}, "", t0)
    svc.create_node("svm-lab", "c", {}, "", t0)
    e1_before = svc.open_project("svm-lab").get_node("E001").to_record()
    repo.save_calls.clear()
    svc.add_link("svm-lab", "E001", "E002", "rel", t1)
    svc.set_link_label("svm-lab", "E001", "E002", "label", t1)
    svc.remove_link("svm-lab", "E001", "E002", t1)
    svc.set_project_notes("svm-lab", "notes", t1)
    svc.delete_node("svm-lab", "E003", True, t1)
    assert [c["action"] for c in repo.save_calls] == [
        "add_link", "set_link_label", "remove_link", "set_project_notes", "delete_node"
    ]
    assert all(c["now"] == t1 for c in repo.save_calls)
    assert svc.open_project("svm-lab").get_node("E001").to_record() == e1_before

    svc2, _ = make_service(graphs=[repo._graphs["svm-lab"]])
    report = svc2.restore()
    g = svc2.open_project("svm-lab")
    assert report.graphs[0].project_id == "svm-lab"
    assert g.project_notes == "notes"
    assert [n.node_id for n in g.all_nodes()] == ["E001", "E002"]
