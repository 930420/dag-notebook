from enum import Enum


class NodeStatus(str, Enum):
    """Node lifecycle states. Implements BR-06, D3."""

    PLANNED = "PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    ABANDONED = "ABANDONED"


class StatusAction(str, Enum):
    """Public status actions mapped by NotebookService. Implements UC-03, BR-06."""

    START = "START"
    COMPLETE = "COMPLETE"
    ABANDON = "ABANDON"
    REOPEN = "REOPEN"


class WarningReason(str, Enum):
    """Duplicate warning reasons. Implements BR-05."""

    TITLE = "TITLE"
    PARAMETERS = "PARAMETERS"


class EdgeKind(str, Enum):
    """Lineage edge kinds. Implements BR-13, BR-18, D5."""

    SOLID = "SOLID"
    DASHED = "DASHED"


class ChangeKind(str, Enum):
    """Parameter/result comparison change kinds. Implements BR-17, BR-11."""

    ADDED = "ADDED"
    REMOVED = "REMOVED"
    CHANGED = "CHANGED"
    UNCHANGED = "UNCHANGED"
