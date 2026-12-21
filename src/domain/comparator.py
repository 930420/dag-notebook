from __future__ import annotations

from math import isfinite

from .enums import ChangeKind, NodeStatus
from .exceptions import InvalidInputError
from .models import ComparisonRow, ComparisonTable, ParameterChange, ProjectDiff


class NodeComparator:
    """Comparison/domain diff service. Implements UC-06, BR-11, BR-17, BR-19."""

    def __init__(self):
        pass

    def _node_ref(self, node) -> str:
        return getattr(node, "node_id", repr(node))

    def _is_numeric(self, value) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(float(value))

    def _values_equal(self, a, b) -> bool:
        if self._is_numeric(a) and self._is_numeric(b):
            return float(a) == float(b)
        return type(a) is type(b) and a == b

    def changes(self, base, node) -> list[ParameterChange]:
        """Parameter changes from base to node. Implements BR-17, D10, TC-32."""
        if base is None or node is None:
            raise InvalidInputError("base and node are required")
        keys = sorted(set(base.parameters.keys()) | set(node.parameters.keys()))
        out: list[ParameterChange] = []
        for key in keys:
            b = base.parameters.get(key)
            a = node.parameters.get(key)
            if key not in base.parameters:
                kind = ChangeKind.ADDED
            elif key not in node.parameters:
                kind = ChangeKind.REMOVED
            elif self._values_equal(b, a):
                kind = ChangeKind.UNCHANGED
            else:
                kind = ChangeKind.CHANGED
            out.append(ParameterChange(key=key, kind=kind, before=b, after=a))
        return out

    def compare(self, base, targets: list) -> ComparisonTable:
        """Build baseline-first comparison table. Implements UC-06, BR-11, BR-19, TC-29-31/40/41/47."""
        if base is None:
            raise InvalidInputError("baseline is required")
        if not isinstance(targets, list):
            raise InvalidInputError("targets must be a list")
        if len(targets) == 0:
            raise InvalidInputError("at least one target is required")
        ids = [self._node_ref(base)] + [self._node_ref(t) for t in targets]
        if len(set(ids)) != len(ids):
            raise InvalidInputError("comparison nodes must be distinct")
        # project membership is enforced by NotebookService; comparator checks objects

        columns = ids
        statuses = [base.status] + [t.status for t in targets]
        rows: list[ComparisonRow] = []

        param_keys = sorted(set(base.parameters.keys()) | set().union(*(set(t.parameters.keys()) for t in targets)))
        for key in param_keys:
            cells = [base.parameters.get(key)] + [t.parameters.get(key) for t in targets]
            differs = [not self._values_equal(cells[0], cells[i]) for i in range(1, len(cells))]
            rows.append(ComparisonRow(
                section="parameters",
                key=key,
                cells=cells,
                units=[None] * len(cells),
                differs=differs,
                deltas=[None] * len(targets),
                delta_units=[None] * len(targets),
                reasons=[None] * len(targets),
            ))

        result_keys = sorted(set(base.results.keys()) | set().union(*(set(t.results.keys()) for t in targets)))
        for key in result_keys:
            base_val = base.results.get(key)
            base_unit = base.result_units.get(key) if key in base.results else None
            cells = [base_val]
            units = [base_unit]
            differs = []
            deltas = []
            delta_units = []
            reasons = []
            for t in targets:
                t_val = t.results.get(key)
                t_unit = t.result_units.get(key) if key in t.results else None
                cells.append(t_val)
                units.append(t_unit)
                differs.append(not self._values_equal(base_val, t_val) or (base_unit != t_unit))

                reason = None
                delta = None
                delta_unit = None
                if t.status != NodeStatus.COMPLETED:
                    reason = "unfinished"
                elif key not in t.results:
                    reason = "missing_value"
                elif not self._is_numeric(t_val):
                    reason = "non_numeric"
                elif base.status != NodeStatus.COMPLETED or key not in base.results:
                    # baseline side issues: compare still reports raw values; no delta
                    reason = "missing_value" if base.status == NodeStatus.COMPLETED and key not in base.results else "unfinished"
                elif not self._is_numeric(base_val):
                    reason = "non_numeric"
                elif base_unit is None or t_unit is None:
                    reason = "missing_unit"
                elif base_unit != t_unit:
                    reason = "unit_mismatch"
                else:
                    delta = float(t_val) - float(base_val)
                    delta_unit = "percentage points" if base_unit == "%" else base_unit
                    reason = None
                # but if baseline is the issue we should keep reason only when relevant for delta availability.
                # BR-19 reasons are for unavailable difference per target.
                if reason in {"unfinished", "missing_value", "non_numeric", "missing_unit", "unit_mismatch"}:
                    deltas.append(None)
                    delta_units.append(None)
                    reasons.append(reason)
                else:
                    deltas.append(delta)
                    delta_units.append(delta_unit)
                    reasons.append(None)
            rows.append(ComparisonRow(
                section="results",
                key=key,
                cells=cells,
                units=units,
                differs=differs,
                deltas=deltas,
                delta_units=delta_units,
                reasons=reasons,
            ))

        return ComparisonTable(columns=columns, statuses=statuses, rows=rows)

    def diff_projects(self, before, after) -> ProjectDiff:
        """D6 declaration only; not used in V1.8 core. Implements D6 boundary."""
        raise NotImplementedError("diff_projects is deferred in V1.8 core")
