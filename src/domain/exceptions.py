class InvalidInputError(ValueError):
    """Invalid caller input or domain value. Implements BR-01, BR-02, BR-07, BR-10, BR-11, BR-20."""


class UnknownEntityError(LookupError):
    """Missing project/node reference. Implements BR-03, BR-04, BR-11."""


class CycleDetectedError(ValueError):
    """Graph cycle or self-link attempt. Implements G3, BR-03."""


class InvalidStateTransitionError(RuntimeError):
    """Illegal lifecycle transition. Implements BR-06, G1/G2 state guards."""


class MissingResultsError(ValueError):
    """Completion missing a finite numeric metric. Implements G1, BR-07, D3."""


class NodeLockedError(RuntimeError):
    """Edit attempted on read-only/locked node content. Implements G2, BR-08, D1."""


class ConfirmationRequiredError(RuntimeError):
    """Operation requires explicit confirmation. Implements G4, BR-09, D4."""


class PersistenceError(RuntimeError):
    """Persistence/load/rollback failure. Implements BR-12, BR-14 deferred boundary, section 5."""

    def __init__(self, message: str, requires_isolation: bool = False):
        super().__init__(message)
        self.requires_isolation = requires_isolation
