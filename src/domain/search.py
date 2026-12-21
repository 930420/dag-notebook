from __future__ import annotations

from math import isfinite
from typing import Optional

from .enums import NodeStatus
from .exceptions import InvalidInputError
from .models import Bounds


class SearchQuery:
    """Search filter value object. Implements UC-05, BR-10."""

    def __init__(
        self,
        text: str = "",
        statuses: Optional[set[NodeStatus]] = None,
        parameter_ranges: Optional[dict[str, Bounds]] = None,
        result_ranges: Optional[dict[str, Bounds]] = None,
        result_units: Optional[dict[str, Optional[str]]] = None,
    ):
        self.text = text
        self.statuses = set(statuses) if statuses is not None else set()
        self.parameter_ranges = dict(parameter_ranges) if parameter_ranges is not None else {}
        self.result_ranges = dict(result_ranges) if result_ranges is not None else {}
        self.result_units = dict(result_units) if result_units is not None else {}

    def validate(self) -> None:
        """Validate query constraints. Implements BR-10, TC-28/TC-45."""
        if not isinstance(self.text, str):
            raise InvalidInputError("text must be a string")
        if not isinstance(self.statuses, set) or not all(isinstance(s, NodeStatus) for s in self.statuses):
            raise InvalidInputError("statuses must be a set of NodeStatus")
        for name, ranges in (("parameter_ranges", self.parameter_ranges), ("result_ranges", self.result_ranges)):
            if not isinstance(ranges, dict):
                raise InvalidInputError(f"{name} must be a dict")
            for key, bounds in ranges.items():
                if not isinstance(key, str) or not key.strip():
                    raise InvalidInputError("range keys must be non-empty strings")
                if not (isinstance(bounds, tuple) and len(bounds) == 2):
                    raise InvalidInputError("bounds must be (min, max)")
                lo, hi = bounds
                for v in (lo, hi):
                    if v is None:
                        continue
                    if isinstance(v, bool) or not isinstance(v, (int, float)):
                        raise InvalidInputError("bounds must be numbers or None")
                    if isinstance(v, float) and not isfinite(v):
                        raise InvalidInputError("bounds must be finite numbers")
                if lo is not None and hi is not None and float(lo) > float(hi):
                    raise InvalidInputError("reversed bounds")
        if not isinstance(self.result_units, dict):
            raise InvalidInputError("result_units must be a dict")
        for k, v in self.result_units.items():
            if not isinstance(k, str) or not k.strip():
                raise InvalidInputError("result_units keys must be non-empty strings")
            if v is not None and not isinstance(v, str):
                raise InvalidInputError("result_units values must be strings or None")
        # BR-10: result_units contains exactly the range keys
        if set(self.result_units.keys()) != set(self.result_ranges.keys()):
            raise InvalidInputError("result_units must contain exactly the result_ranges keys")


class GraphSearchEngine:
    """Search engine over project nodes. Implements UC-05, BR-10."""

    def __init__(self):
        pass

    def search(self, nodes, query: SearchQuery) -> list[str]:
        """Return matching node IDs in numeric ID order. Implements UC-05, BR-10, TC-27/TC-45."""
        if not isinstance(query, SearchQuery):
            raise InvalidInputError("query must be a SearchQuery")
        query.validate()
        # input nodes should already be in project order; preserve numeric order by sorting defensively
        def sort_key(n):
            nid = n.node_id
            m = None
            import re
            m = re.fullmatch(r"E(\d{3,})", nid)
            return (int(m.group(1)), nid) if m else (10**9, nid)
        ordered = sorted(list(nodes), key=sort_key)
        return [n.node_id for n in ordered if self._matches(n, query)]

    def _matches(self, node, query: SearchQuery) -> bool:
        text = query.text.strip().lower()
        if text:
            hay = [node.node_id, node.title, node.notes, node.status.value]
            for k, v in node.parameters.items():
                hay.extend([str(k), str(v)])
            # official and draft result keys/values are keyword-searchable (BR-10)
            for k, v in node.results.items():
                hay.extend([str(k), str(v)])
            for k, v in node.draft_results.items():
                hay.extend([str(k), str(v)])
            if not any(text in str(part).lower() for part in hay):
                return False

        if query.statuses and node.status not in query.statuses:
            return False

        for key, (lo, hi) in query.parameter_ranges.items():
            val = node.parameters.get(key)
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                return False
            f = float(val)
            if lo is not None and f < float(lo):
                return False
            if hi is not None and f > float(hi):
                return False

        for key, (lo, hi) in query.result_ranges.items():
            selector = query.result_units.get(key, None)
            # threshold uses official results only
            val = node.results.get(key)
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                return False
            unit = node.result_units.get(key)
            if selector is None:
                if unit is not None:
                    return False
            else:
                if unit != selector:
                    return False
            f = float(val)
            if lo is not None and f < float(lo):
                return False
            if hi is not None and f > float(hi):
                return False
        return True

