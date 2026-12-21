import copy
from datetime import timezone, datetime

import pytest

from src.domain import (
    ExperimentNode,
    NodeStatus,
    Patch,
    InvalidInputError,
    InvalidStateTransitionError,
    MissingResultsError,
    NodeLockedError,
    ConfirmationRequiredError,
)


def make_node(t0, **kwargs):
    base = dict(node_id="E001", title="SOM + SVM", parameters={"kernel": "rbf", "C": 1}, notes="", now=t0)
    base.update(kwargs)
    return ExperimentNode(**base)


def test_node_constructor_defaults(t0):
    """Verifies TC-06/BR-02/BR-04: new node starts planned with empty maps and timestamps."""
    n = make_node(t0, copied_from_id=None)
    assert n.status == NodeStatus.PLANNED
    assert n.results == {}
    assert n.draft_results == {}
    assert n.result_units == {}
    assert n.draft_units == {}
    assert n.parent_ids == []
    assert n.child_ids == []
    assert n.copied_from_id is None
    assert n.created_at == t0
    assert n.updated_at == t0
    assert n.executed_at is None


def test_constructor_branch_sets_source_parent(t0):
    """Verifies BR-13/BR-04: branch child gets copied_from_id and source in parent_ids."""
    n = make_node(t0, node_id="E002", copied_from_id="E001")
    assert n.copied_from_id == "E001"
    assert n.parent_ids == ["E001"]


def test_constructor_rejects_bad_inputs(t0):
    """Verifies BR-01/BR-02: invalid title/params/notes/now rejected."""
    with pytest.raises(InvalidInputError):
        make_node(t0, title="  ")
    with pytest.raises(InvalidInputError):
        make_node(t0, parameters={"": 1})
    with pytest.raises(InvalidInputError):
        make_node(t0, parameters={"C": True})
    with pytest.raises(InvalidInputError):
        make_node(t0, parameters={"C": float("nan")})
    with pytest.raises(InvalidInputError):
        ExperimentNode("E001", "t", {}, "", datetime(2026, 1, 1))  # naive


def test_start_only_from_planned(t0, t1):
    """Verifies TC-16/BR-06: start allowed only from PLANNED."""
    n = make_node(t0)
    n.start(t1)
    assert n.status == NodeStatus.IN_PROGRESS
    assert n.updated_at == t1
    with pytest.raises(InvalidStateTransitionError):
        n.start(t1)
    n2 = make_node(t0)
    n2.complete({"F1": 0.1}, t1)
    with pytest.raises(InvalidStateTransitionError):
        n2.start(t1)
    n3 = make_node(t0)
    n3.abandon(t1)
    with pytest.raises(InvalidStateTransitionError):
        n3.start(t1)


def test_complete_requires_finite_numeric_metric_g1(t0, t1):
    """Verifies TC-15/G1/BR-07/D3: completion needs finite numeric metric."""
    cases = [
        {"comment": "better"},
        {"F1": "0"},
        {},
    ]
    for metrics in cases:
        n = make_node(t0)
        n.start(t1)
        with pytest.raises(MissingResultsError):
            n.complete(metrics, t1)
        assert n.status == NodeStatus.IN_PROGRESS
        assert n.results == {}
    n = make_node(t0)
    with pytest.raises(InvalidInputError):
        n.complete({"F1": True}, t1)
    assert n.status == NodeStatus.PLANNED
    n = make_node(t0)
    n.complete({"F1": 0}, t1)
    assert n.status == NodeStatus.COMPLETED
    assert n.results == {"F1": 0}


def test_complete_stores_units_and_clears_drafts(t0, t1):
    """Verifies TC-13/TC-42/BR-07/BR-20: complete stores official maps and clears drafts."""
    n = make_node(t0)
    n.start(t1)
    n.update_content(Patch(draft_results={"F1": 0.6}, draft_units={"F1": "ratio"}), t1)
    n.complete({"F1": 0.6}, t1, units={"F1": "ratio"})
    assert n.status == NodeStatus.COMPLETED
    assert n.results == {"F1": 0.6}
    assert n.result_units == {"F1": "ratio"}
    assert n.draft_results == {}
    assert n.draft_units == {}
    assert n.executed_at == t1


def test_complete_rejects_invalid_unit_mappings(t0, t1):
    """Verifies BR-20/G1/TC-42: bad unit mappings rejected before save/state change."""
    n = make_node(t0)
    n.update_content(Patch(draft_results={"F1": 0.1}), t1)
    with pytest.raises(InvalidInputError):
        n.complete({"F1": 0.1}, t1, units={"acc": "ratio"})  # missing key
    with pytest.raises(InvalidInputError):
        n.complete({"comment": "ok", "F1": 0.1}, t1, units={"comment": "x"})  # text result
    with pytest.raises(InvalidInputError):
        n.complete({"F1": 0.1}, t1, units={"F1": ""})
    # Custom non-empty text is allowed (BR-20).
    n2 = make_node(t0)
    n2.complete({"F1": 0.1}, t1, units={"F1": "1"})
    assert n2.result_units == {"F1": "1"}


def test_complete_only_from_planned_or_in_progress(t0, t1):
    """Verifies TC-16/BR-06: cannot complete completed/abandoned."""
    n = make_node(t0)
    n.complete({"F1": 1}, t1)
    with pytest.raises(InvalidStateTransitionError):
        n.complete({"F1": 2}, t1)
    n2 = make_node(t0)
    n2.abandon(t1)
    with pytest.raises(InvalidStateTransitionError):
        n2.complete({"F1": 1}, t1)


def test_abandon_and_reopen_preserve_drafts(t0, t1, t2):
    """Verifies TC-20/UC-03 2a: abandon keeps drafts; reopen returns to planned."""
    n = make_node(t0)
    n.start(t0)
    n.update_content(Patch(draft_results={"F1": 0.1}, draft_units={"F1": "ratio"}), t0)
    n.abandon(t1)
    assert n.status == NodeStatus.ABANDONED
    assert n.draft_results == {"F1": 0.1}
    assert n.draft_units == {"F1": "ratio"}
    n.reopen(t2)
    assert n.status == NodeStatus.PLANNED
    assert n.draft_results == {"F1": 0.1}
    n.start(t2)
    assert n.status == NodeStatus.IN_PROGRESS


def test_reopen_completed_moves_results_to_drafts_and_keeps_lock(t0, t1, t2, t3):
    """Verifies TC-18/TC-43/UC-03 4a/BR-08/D1: reopen completed moves official to drafts."""
    n = make_node(t0)
    n.complete({"F1": 0, "note": "x"}, t1, units={"F1": "ratio"})
    old_exec = n.executed_at
    n.reopen(t2)
    assert n.status == NodeStatus.PLANNED
    assert n.results == {}
    assert n.result_units == {}
    assert n.draft_results == {"F1": 0, "note": "x"}
    assert n.draft_units == {"F1": "ratio"}
    assert n.executed_at == old_exec
    # can edit notes/results draft but not parameters/title
    n.update_content(Patch(notes="fixed", draft_results={"F1": 0.2}, draft_units={"F1": "ratio"}), t2)
    with pytest.raises(NodeLockedError):
        n.update_content(Patch(parameters={"C": 2}), t2)
    with pytest.raises(NodeLockedError):
        n.update_content(Patch(title="new"), t2)
    n.complete({"F1": 0.2}, t2, units={"F1": "ratio"})
    assert n.executed_at == old_exec
    # after abandon/reopen again still locked
    n.reopen(t3)
    n.abandon(t3)
    n.reopen(t3)
    assert n.status == NodeStatus.PLANNED
    with pytest.raises(NodeLockedError):
        n.update_content(Patch(parameters={"C": 9}), t3)
    assert n.executed_at == old_exec


def test_read_only_nodes_reject_content_updates_g2(t0, t1):
    """Verifies TC-17/G2/BR-08: completed/abandoned reject update_content."""
    n = make_node(t0)
    n.complete({"F1": 1}, t1)
    with pytest.raises(NodeLockedError):
        n.update_content(Patch(notes="x"), t1)
    n2 = make_node(t0)
    n2.abandon(t1)
    with pytest.raises(NodeLockedError):
        n2.update_content(Patch(notes="x"), t1)


def test_g4_parameter_change_clears_draft_requires_confirmation(t0, t1):
    """Verifies TC-19/G4: parameter change with existing draft needs confirm."""
    n = make_node(t0)
    n.update_content(Patch(draft_results={"F1": 0.1}), t0)
    before = (n.parameters.copy(), n.draft_results.copy(), n.draft_units.copy())
    with pytest.raises(ConfirmationRequiredError):
        n.update_content(Patch(parameters={"kernel": "rbf", "C": 6}), t1)
    assert (n.parameters, n.draft_results, n.draft_units) == before
    n.update_content(Patch(parameters={"kernel": "rbf", "C": 6}, confirm_clear_draft=True), t1)
    assert n.parameters["C"] == 6
    assert n.draft_results == {}
    assert n.draft_units == {}


def test_patch_draft_units_requires_draft_results_same_patch(t0):
    """Verifies decision 4/BR-20: units-only patch is invalid."""
    n = make_node(t0)
    with pytest.raises(InvalidInputError):
        n.update_content(Patch(draft_units={"F1": "ratio"}), t0)
    # valid when draft_results given
    n.update_content(Patch(draft_results={"F1": 1.0}, draft_units={"F1": "ratio"}), t0)
    assert n.draft_units == {"F1": "ratio"}


def test_cannot_supply_draft_units_for_non_numeric_or_missing(t0):
    """Verifies BR-20/TC-42: draft units must match numeric draft values."""
    n = make_node(t0)
    with pytest.raises(InvalidInputError):
        n.update_content(Patch(draft_results={"F1": "bad"}, draft_units={"F1": "ratio"}), t0)
    with pytest.raises(InvalidInputError):
        n.update_content(Patch(draft_results={"F1": 1.0}, draft_units={"acc": "ratio"}), t0)


def test_edge_kind_and_labels(t0):
    """Verifies BR-13/BR-18: solid vs dashed classification and label rules."""
    n = ExperimentNode("E002", "t", {}, "", t0, copied_from_id="E001")
    assert n.edge_kind("E001") == "SOLID"
    n.add_parent("E003", "C")
    assert n.edge_kind("E003") == "DASHED"
    assert n.link_labels["E003"] == "C"
    with pytest.raises(InvalidInputError):
        n.set_label("E001", "x")  # solid
    n.set_label("E003", "Related: C")
    assert n.link_labels["E003"] == "Related: C"
    n.remove_parent("E001")
    assert n.copied_from_id is None
    assert "E001" not in n.parent_ids
    n.remove_parent("E003")
    assert "E003" not in n.link_labels


def test_branch_child_copies_parameters_and_overrides(t0, t1):
    """Verifies TC-10/BR-04: branch copies params once then applies overrides."""
    src = make_node(t0)
    child = src.branch_child("E002", "child", {"C": 100}, "note", t1)
    assert child.node_id == "E002"
    assert child.parameters == {"kernel": "rbf", "C": 100}
    assert src.parameters["C"] == 1
    assert child.copied_from_id == "E001"
    assert child.parent_ids == ["E001"]
    assert child.status == NodeStatus.PLANNED
    assert child.results == {}
    assert child.executed_at is None
    assert child.notes == "note"


def test_to_from_record_round_trip(t0, t1):
    """Verifies TC-36/section 5: record round-trip preserves fields."""
    n = make_node(t0)
    n.start(t0)
    n.update_content(Patch(draft_results={"F1": 0.5}, draft_units={"F1": "ratio"}, notes="n"), t0)
    n.complete({"F1": 0.5, "comment": "ok"}, t1, units={"F1": "ratio"})
    rec = n.to_record()
    rec2 = copy.deepcopy(rec)
    n2 = ExperimentNode.from_record(rec2)
    assert n2.to_record() == rec
    assert n2.status == NodeStatus.COMPLETED
    assert n2.executed_at == t1


def test_from_record_rejects_invalid_shapes(t0):
    """Verifies TC-36/section 5: invalid records rejected."""
    base = make_node(t0).to_record()
    bad = dict(base)
    bad["status"] = "DONE"
    with pytest.raises(InvalidInputError):
        ExperimentNode.from_record(bad)
    bad = dict(base)
    bad["parameters"] = {"C": True}
    with pytest.raises(InvalidInputError):
        ExperimentNode.from_record(bad)
    bad = dict(base)
    bad["copied_from_id"] = "E002"
    bad["parent_ids"] = []
    with pytest.raises(InvalidInputError):
        ExperimentNode.from_record(bad)
    bad = dict(base)
    bad["result_units"] = {"F1": "ratio"}  # orphan / no official results
    with pytest.raises(InvalidInputError):
        ExperimentNode.from_record(bad)
