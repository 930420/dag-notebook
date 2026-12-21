import pytest

from src.domain import (
    ExperimentGraph,
    GraphSearchEngine,
    NodeComparator,
    SearchQuery,
    NodeStatus,
    InvalidInputError,
    UnknownEntityError,
)


def build_compare_fixture(t0, t1):
    """Builds fixture for TC-27/TC-29 style comparisons. Implements UC-06/BR-19."""
    g = ExperimentGraph("p", "P")
    e1 = g.create_node("SOM + SVM", {"kernel": "rbf", "C": 1}, "", t0)
    e2 = g.create_node("K-Means + SVM", {"kernel": "rbf", "C": 10}, "", t0)
    e3 = g.create_node("GMM + SVM", {"kernel": "rbf", "C": 5}, "", t0)
    e4 = g.branch_child("E001", {"E001", "E002"}, {"E002": "C"}, "SOM + SVM", {}, "", t0)
    # set explicit units for completed F1 values
    e1.complete({"F1": 0.6}, t1, units={"F1": "ratio"})
    e4.complete({"F1": 0}, t1, units={"F1": "ratio"})
    # e3 has draft
    e3.update_content(__import__("src.domain", fromlist=["Patch"]).Patch(draft_results={"F1": 0.9}, draft_units={"F1": "ratio"}), t0)
    return g, e1, e2, e3, e4


def test_search_query_validation_tc28():
    """Verifies TC-28/BR-10: invalid ranges rejected."""
    with pytest.raises(InvalidInputError):
        SearchQuery(parameter_ranges={"C": (10, 1)}).validate()
    with pytest.raises(InvalidInputError):
        SearchQuery(parameter_ranges={"C": (float("nan"), None)}).validate()
    with pytest.raises(InvalidInputError):
        SearchQuery(parameter_ranges={"C": ("a", None)}).validate()
    # missing selector for result range
    with pytest.raises(InvalidInputError):
        SearchQuery(result_ranges={"F1": (0.5, None)}).validate()


def test_search_main_tc27(t0, t1):
    """Verifies TC-27/UC-05/BR-10: search filters and draft keyword behavior."""
    g, e1, e2, e3, e4 = build_compare_fixture(t0, t1)
    engine = GraphSearchEngine()
    q = SearchQuery(text="rbf", statuses={NodeStatus.COMPLETED}, parameter_ranges={"C": (1, None)}, result_ranges={"F1": (0, None)}, result_units={"F1": "ratio"})
    assert engine.search(g.all_nodes(), q) == ["E001", "E004"]
    # draft keyword searchable
    assert engine.search(g.all_nodes(), SearchQuery(text="0.9")) == ["E003"]
    # draft fails thresholds (official only)
    assert engine.search(g.all_nodes(), SearchQuery(result_ranges={"F1": (0.5, None)}, result_units={"F1": "ratio"})) == ["E001"]
    # empty query returns all in numeric ID order
    assert engine.search(g.all_nodes(), SearchQuery()) == ["E001", "E002", "E003", "E004"]


def test_search_unit_selector_tc45(t0, t1):
    """Verifies TC-45/BR-10: result threshold scoped by exact unit."""
    g = ExperimentGraph("p", "P")
    n1 = g.create_node("a", {}, "", t0)
    n1.complete({"F1": 0.8}, t1, units={"F1": "ratio"})
    n2 = g.create_node("b", {}, "", t0)
    n2.complete({"F1": 80}, t1, units={"F1": "%"})
    n3 = g.create_node("c", {}, "", t0)
    n3.complete({"F1": 0.9}, t1)  # unspecified
    n4 = g.create_node("d", {}, "", t0)
    n4.update_content(__import__("src.domain", fromlist=["Patch"]).Patch(draft_results={"F1": 0.95}, draft_units={"F1": "ratio"}), t0)
    engine = GraphSearchEngine()
    assert engine.search(g.all_nodes(), SearchQuery(result_ranges={"F1": (0.5, None)}, result_units={"F1": "ratio"})) == ["E001"]
    assert engine.search(g.all_nodes(), SearchQuery(result_ranges={"F1": (0.5, None)}, result_units={"F1": "%"})) == ["E002"]
    assert engine.search(g.all_nodes(), SearchQuery(result_ranges={"F1": (0.5, None)}, result_units={"F1": None})) == ["E003"]
    with pytest.raises(InvalidInputError):
        engine.search(g.all_nodes(), SearchQuery(result_ranges={"F1": (0.5, None)}))


def test_compare_tc29(t0, t1):
    """Verifies TC-29/UC-06/BR-11/BR-19: baseline-first comparison and mixed deltas."""
    g, e1, e2, e3, e4 = build_compare_fixture(t0, t1)
    cmp = NodeComparator()
    table = cmp.compare(e1, [e2, e4])
    assert table.columns == ["E001", "E002", "E004"]
    assert table.statuses == [NodeStatus.COMPLETED, NodeStatus.PLANNED, NodeStatus.COMPLETED]
    f1 = [r for r in table.rows if r.section == "results" and r.key == "F1"][0]
    assert f1.cells == [0.6, None, 0]
    assert f1.deltas == [None, -0.6]
    assert f1.delta_units == [None, "ratio"]
    assert f1.reasons == ["unfinished", None]
    c = [r for r in table.rows if r.section == "parameters" and r.key == "C"][0]
    assert c.differs == [True, False]  # E002 C=10 differs, E004 C=1 same as base


def test_compare_rejects_invalid_selection_tc30(t0):
    """Verifies TC-30/BR-11: invalid compare selections rejected."""
    g = ExperimentGraph("p", "P")
    e1 = g.create_node("a", {}, "", t0)
    e2 = g.create_node("b", {}, "", t0)
    cmp = NodeComparator()
    with pytest.raises(InvalidInputError):
        cmp.compare(e1, [])
    with pytest.raises(InvalidInputError):
        cmp.compare(e1, [e1])
    with pytest.raises(InvalidInputError):
        cmp.compare(e1, [e2, e2])


def test_compare_value_types_tc31(t0):
    """Verifies TC-31/BR-11: value comparison semantics."""
    g = ExperimentGraph("p", "P")
    a = g.create_node("A", {"x": 1}, "", t0)
    b = g.create_node("B", {"x": "1"}, "", t0)
    c = g.create_node("C", {}, "", t0)
    d = g.create_node("D", {"x": 0}, "", t0)
    table = NodeComparator().compare(a, [b, c, d])
    row = [r for r in table.rows if r.key == "x"][0]
    assert row.cells == [1, "1", None, 0]
    assert row.differs == [True, True, True]


def test_compare_mixed_units_tc40(t0, t1):
    """Verifies TC-40/BR-19: mixed units produce no delta and preserve values."""
    g = ExperimentGraph("p", "P")
    base = g.create_node("base", {}, "", t0)
    base.complete({"F1": 0.32}, t1, units={"F1": "ratio"})
    t_ratio = g.create_node("t1", {}, "", t0)
    t_ratio.complete({"F1": 0.41}, t1, units={"F1": "ratio"})
    t_pct = g.create_node("t2", {}, "", t0)
    t_pct.complete({"F1": 41}, t1, units={"F1": "%"})
    t_zero = g.create_node("t3", {}, "", t0)
    t_zero.complete({"F1": 0}, t1, units={"F1": "ratio"})
    t_none = g.create_node("t4", {}, "", t0)
    t_none.complete({"F1": 0.32}, t1)
    table = NodeComparator().compare(base, [t_ratio, t_pct, t_zero, t_none])
    row = table.rows[0]
    assert row.cells == [0.32, 0.41, 41, 0, 0.32]
    assert row.units == ["ratio", "ratio", "%", "ratio", None]
    assert row.deltas[0] == pytest.approx(0.09)
    assert row.deltas[1] is None
    assert row.deltas[2] == pytest.approx(-0.32)
    assert row.deltas[3] is None
    assert row.delta_units == ["ratio", None, "ratio", None]
    assert row.reasons == [None, "unit_mismatch", None, "missing_unit"]
    # reversal
    table2 = NodeComparator().compare(t_ratio, [base])
    row2 = table2.rows[0]
    assert row2.deltas[0] == pytest.approx(-0.09)


def test_compare_missing_unit_and_percent_tc41(t0, t1):
    """Verifies TC-41/BR-19: no-unit blocks delta; percent uses percentage points."""
    g = ExperimentGraph("p", "P")
    a = g.create_node("a", {}, "", t0)
    a.complete({"F1": 0}, t1)
    b = g.create_node("b", {}, "", t0)
    b.complete({"F1": 1}, t1)
    row = NodeComparator().compare(a, [b]).rows[0]
    assert row.reasons == ["missing_unit"]
    assert row.deltas == [None]
    g2 = ExperimentGraph("p2", "P2")
    c = g2.create_node("c", {}, "", t0)
    c.complete({"F1": 32}, t1, units={"F1": "%"})
    d = g2.create_node("d", {}, "", t0)
    d.complete({"F1": 41}, t1, units={"F1": "%"})
    row2 = NodeComparator().compare(c, [d]).rows[0]
    assert row2.deltas == [9]
    assert row2.delta_units == ["percentage points"]


def test_compare_unfinished_missing_nonnumeric_tc47(t0, t1):
    """Verifies TC-47/BR-19: per-target reasons without suppressing others."""
    g = ExperimentGraph("p", "P")
    base = g.create_node("base", {}, "", t0)
    base.complete({"F1": 0.6}, t1, units={"F1": "ratio"})
    draft = g.create_node("draft", {}, "", t0)
    draft.update_content(__import__("src.domain", fromlist=["Patch"]).Patch(draft_results={"F1": 0.9}), t0)  # planned with draft
    missing = g.create_node("missing", {}, "", t0)
    missing.complete({"recall": 0.5}, t1)
    texty = g.create_node("texty", {}, "", t0)
    texty.complete({"F1": "bad", "recall": 1.0}, t1)
    table = NodeComparator().compare(base, [draft, missing, texty])
    f1 = [r for r in table.rows if r.section == "results" and r.key == "F1"][0]
    assert f1.reasons == ["unfinished", "missing_value", "non_numeric"]
    assert f1.deltas == [None, None, None]
    assert f1.cells[0] == 0.6
    assert f1.cells[3] == "bad"  # text remains visible
    recall = [r for r in table.rows if r.section == "results" and r.key == "recall"][0]
    # baseline missing recall: target values still shown
    assert recall.cells == [None, None, 0.5, 1.0]


def test_br20_suggest_units_empty_prefix_lists_all_candidates(t0, t1):
    """Verifies BR-20: empty prefix lists all candidate units for the exact metric key."""
    g = ExperimentGraph("p", "P")
    n1 = g.create_node("a", {}, "", t0)
    n1.complete({"F1": 0.6}, t1, units={"F1": "ratio"})
    n2 = g.create_node("b", {}, "", t0)
    n2.complete({"F1": 60}, t1, units={"F1": "%"})
    n3 = g.create_node("c", {}, "", t0)
    n3.update_content(__import__("src.domain", fromlist=["Patch"]).Patch(draft_results={"F1": 0.5}, draft_units={"F1": "ratio"}), t0)

    assert g.suggest_units("F1", "") == ["%", "ratio"]
    assert g.suggest_units("F1", "   ") == ["%", "ratio"]
    assert g.suggest_units("F1", "r") == ["ratio"]


def test_changes_tc32(t0, t1):
    """Verifies TC-32/BR-17/D10: parameter diffs track source live, child unchanged."""
    g = ExperimentGraph("p", "P")
    e2 = g.create_node("e2", {"K": 3, "C": 10, "Gamma": 0.01}, "", t0)
    e5 = g.branch_child("E001", {"E001"}, {}, "e5", {"K": 5, "C": 100}, "", t0)
    cmp = NodeComparator()
    changes = cmp.changes(e2, e5)
    by_key = {c.key: c for c in changes}
    assert by_key["C"].kind.name == "CHANGED"
    assert (by_key["C"].before, by_key["C"].after) == (10, 100)
    assert (by_key["K"].before, by_key["K"].after) == (3, 5)
    assert by_key["Gamma"].kind.name == "UNCHANGED"
    e2.update_content(__import__("src.domain", fromlist=["Patch"]).Patch(parameters={"K": 3, "C": 20, "Gamma": 0.01}), t1)
    changes2 = cmp.changes(e2, e5)
    by_key2 = {c.key: c for c in changes2}
    assert (by_key2["C"].before, by_key2["C"].after) == (20, 100)
    assert e5.parameters["C"] == 100
