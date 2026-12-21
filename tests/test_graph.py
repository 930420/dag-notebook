import pytest

from src.domain import (
    ExperimentGraph,
    ExperimentNode,
    NodeStatus,
    EdgeKind,
    InvalidInputError,
    UnknownEntityError,
    CycleDetectedError,
    WarningReason,
)


def build_fixture(t0):
    """Builds UC-04 fixture: E001-E003 roots, E004 branched from E001 with E002 extra parent."""
    g = ExperimentGraph("svm-lab", "SVM Lab")
    e1 = g.create_node("SOM + SVM", {"kernel": "rbf", "C": 1}, "", t0)
    e2 = g.create_node("K-Means + SVM", {"kernel": "rbf", "C": 10}, "", t0)
    e3 = g.create_node("GMM + SVM", {"kernel": "rbf", "C": 5}, "", t0)
    e4 = g.branch_child("E001", {"E001", "E002"}, {"E002": "C"}, "SOM + SVM", {}, "", t0)
    return g, e1, e2, e3, e4


def test_create_project_and_nodes_ids(t0):
    """Verifies TC-01/TC-06/BR-01: project validation and sequential E001 IDs."""
    g = ExperimentGraph("svm-lab", "SVM Lab")
    assert g.project_id == "svm-lab"
    assert g.next_seq == 1
    n1 = g.create_node("SOM + SVM", {"kernel": "rbf", "C": 1}, "", t0)
    n2 = g.create_node("K-Means + SVM", {"K": 3}, "", t0)
    assert n1.node_id == "E001"
    assert n2.node_id == "E002"
    assert g.next_seq == 3
    with pytest.raises(InvalidInputError):
        ExperimentGraph("Bad ID", "x")
    with pytest.raises(InvalidInputError):
        ExperimentGraph("ok", " ")


def test_branch_requires_source_in_parent_ids(t0):
    """Verifies TC-09/UC-02 1b/BR-04: source must be in selected parents."""
    g, e1, e2, e3, e4 = build_fixture(t0)
    with pytest.raises(InvalidInputError):
        g.branch_child("E001", {"E002"}, {}, "x", {}, "", t0)
    # valid
    e5 = g.branch_child("E001", {"E001", "E002", "E003"}, {"E002": "C", "E003": ""}, "x2", {}, "", t0)
    assert e5.parent_ids[0] == "E001"
    assert e5.parent_ids[1:] == ["E002", "E003"]


def test_branch_copies_once_then_overrides(t0, t1):
    """Verifies TC-10/BR-04: overrides apply to child only."""
    g = ExperimentGraph("p", "P")
    e1 = g.create_node("E1", {"C": 1}, "", t0)
    e2 = g.branch_child("E001", {"E001"}, {}, "E2", {"C": 100}, "", t1)
    assert e2.parameters["C"] == 100
    assert e1.parameters["C"] == 1
    e1.update_content(__import__("src.domain", fromlist=["Patch"]).Patch(parameters={"C": 9}), t1)
    assert e2.parameters["C"] == 100


def test_duplicate_detection(t0):
    """Verifies TC-11/BR-05: title and parameter duplicates reported as warnings."""
    g = ExperimentGraph("p", "P")
    g.create_node("X", {}, "", t0)
    z = g.create_node("Z", {}, "", t0)
    assert g.find_duplicates(z.node_id) == []  # empty params not treated as duplicate
    g.create_node("Y", {"a": 1, "b": 2}, "", t0)
    w = g.create_node("W", {"b": 2, "a": 1}, "", t0)
    warnings = g.find_duplicates(w.node_id)
    assert len(warnings) == 1
    assert warnings[0].reason == WarningReason.PARAMETERS
    assert "E003" in warnings[0].matching_ids
    # title duplicate
    g2 = ExperimentGraph("p", "P")
    g2.create_node("SOM + SVM", {"C": 1}, "", t0)
    n = g2.create_node(" som   +   svm ", {"C": 2}, "", t0)
    tw = g2.find_duplicates(n.node_id)
    assert any(w.reason == WarningReason.TITLE for w in tw)


def test_add_link_rejects_cycle_self_duplicate_and_missing(t0):
    """Verifies TC-22/TC-25/G3/BR-03: link validation."""
    g, e1, e2, e3, e4 = build_fixture(t0)
    # cycle
    with pytest.raises(CycleDetectedError):
        g.add_link("E004", "E001", "")
    # self
    with pytest.raises(CycleDetectedError):
        g.add_link("E002", "E002", "")
    # duplicate
    with pytest.raises(InvalidInputError):
        g.add_link("E002", "E004", "")
    # missing
    with pytest.raises(UnknownEntityError):
        g.add_link("E001", "E999", "")
    # graph unchanged
    assert e4.parent_ids == ["E001", "E002"]


def test_add_link_dashed_and_label(t0):
    """Verifies TC-21/BR-13/BR-18: manual link is dashed, label stored."""
    g = ExperimentGraph("p", "P")
    g.create_node("a", {}, "", t0)
    g.create_node("b", {}, "", t0)
    g.create_node("c", {"C": 5}, "", t0)
    g.add_link("E002", "E003", "C")
    e3 = g.get_node("E003")
    assert e3.parent_ids == ["E002"]
    assert e3.link_labels == {"E002": "C"}
    assert e3.copied_from_id is None
    assert e3.parameters["C"] == 5
    assert "E003" in g.get_node("E002").child_ids
    assert g.edges()[0].kind == EdgeKind.DASHED


def test_remove_link_and_relink_stays_dashed(t0, t1):
    """Verifies TC-23/BR-09/BR-13: unlink clears solid source; relink is dashed."""
    g, e1, e2, e3, e4 = build_fixture(t0)
    g.remove_link("E001", "E004")
    assert e4.copied_from_id is None
    assert e4.parent_ids == ["E002"]
    g.add_link("E001", "E004", "")
    assert e4.parent_ids == ["E002", "E001"]
    assert e4.copied_from_id is None
    assert e4.parameters == {"kernel": "rbf", "C": 1}
    g.remove_link("E001", "E004")
    with pytest.raises(InvalidInputError):
        g.remove_link("E001", "E004")


def test_set_link_label_rules(t0):
    """Verifies TC-26/BR-18: only dashed edges have labels."""
    g, e1, e2, e3, e4 = build_fixture(t0)
    g.set_link_label("E002", "E004", "Related: C")
    assert e4.link_labels["E002"] == "Related: C"
    with pytest.raises(InvalidInputError):
        g.set_link_label("E001", "E004", "x")  # solid
    g.remove_link("E002", "E004")
    assert "E002" not in e4.link_labels


def test_delete_preview_and_delete_promotes_solid_child(t0, t1):
    """Verifies TC-24/D4/BR-09: delete rewires and preserves child state."""
    g, e1, e2, e3, e4 = build_fixture(t0)
    g.add_link("E002", "E003", "C")
    # complete nodes
    e1.complete({"F1": 0.6}, t1, units={"F1": "ratio"})
    e4.complete({"F1": 0}, t1)
    impact = g.preview_delete("E001")
    assert impact.target_id == "E001"
    assert impact.children == ["E004"]
    assert impact.promoted == ["E004"]
    assert impact.new_roots == []

    g.delete_node("E001")
    assert "E001" not in [n.node_id for n in g.all_nodes()]
    assert e4.copied_from_id is None
    assert e4.parent_ids == ["E002"]
    assert e4.parameters == {"kernel": "rbf", "C": 1}
    assert e4.results == {"F1": 0}
    assert e4.executed_at == t1
    assert e4.status == NodeStatus.COMPLETED
    # unrelated edge remains
    e3 = g.get_node("E003")
    assert e3.parent_ids == ["E002"]
    assert e3.link_labels["E002"] == "C"
    # new node gets next id
    e5 = g.create_node("new", {}, "", t1)
    assert e5.node_id == "E005"


def test_delete_removes_parent_child_adjacency(t0):
    """Verifies BR-09: deleting removes both directions."""
    g, e1, e2, e3, e4 = build_fixture(t0)
    g.delete_node("E004")
    assert "E004" not in e1.child_ids
    assert "E004" not in e2.child_ids
    assert g.get_node("E001").child_ids == []


def test_rebuild_links_detects_bad_refs_and_cycles(t0):
    """Verifies section 5: rebuild_links reports structural problems."""
    g = ExperimentGraph("p", "P")
    a = ExperimentNode("E001", "a", {}, "", t0)
    b = ExperimentNode("E002", "b", {}, "", t0)
    g.insert_node(a)
    g.insert_node(b)
    a.parent_ids = ["E002"]
    b.parent_ids = ["E001"]
    problems = g.rebuild_links()
    assert any("cycle" in p for p in problems)

    g2 = ExperimentGraph("p", "P")
    a2 = ExperimentNode("E001", "a", {}, "", t0)
    a2.parent_ids = ["E999"]
    g2.insert_node(a2)
    problems = g2.rebuild_links()
    assert problems


def test_suggest_keys(t0):
    """Verifies TC-12/BR-15: case-insensitive prefix suggestions from project."""
    g = ExperimentGraph("p", "P")
    g.create_node("a", {"learning_rate": 0.1}, "", t0)
    assert g.suggest_keys("lea") == ["learning_rate"]
    assert g.suggest_keys("LEA") == ["learning_rate"]
    assert g.suggest_keys("LR") == []
    assert g.suggest_keys("") == []


def test_suggest_units(t0):
    """Verifies TC-39/BR-20: suggests units by metric/prefix (project scope)."""
    g = ExperimentGraph("p", "P")
    n = g.create_node("a", {}, "", t0)
    n.complete({"F1": 0.1}, t0, units={"F1": "ratio"})
    n2 = g.create_node("b", {}, "", t0)
    n2.complete({"F1": 0.2}, t0, units={"F1": "ratio"})
    n3 = g.create_node("c", {}, "", t0)
    n3.complete({"F1": 30}, t0, units={"F1": "%"})
    # draft
    n4 = g.create_node("d", {}, "", t0)
    n4.update_content(__import__("src.domain", fromlist=["Patch"]).Patch(draft_results={"F1": 0.3}, draft_units={"F1": "ratio"}), t0)
    assert g.suggest_units("F1", "") == ["%", "ratio"]
    assert g.suggest_units("F1", "RA") == ["ratio"]
    assert g.suggest_units("F1", "x") == []


def test_copy_is_deep(t0):
    """Verifies TC-44/BR-12: copied graph is independent."""
    g = ExperimentGraph("p", "P")
    g.create_node("a", {"C": 1}, "", t0)
    g2 = g.copy()
    g2.get_node("E001").parameters["C"] = 99
    assert g.get_node("E001").parameters["C"] == 1
    g2.create_node("b", {}, "", t0)
    assert len(g.all_nodes()) == 1
