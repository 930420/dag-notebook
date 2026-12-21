from __future__ import annotations

from datetime import datetime
from typing import Optional

from .graph import ExperimentGraph
from .models import LoadReport, Revision


class NotebookRepository:
    """Repository port. Implements BR-12, section 5, D6 boundary."""

    def load_all(self) -> LoadReport:
        raise NotImplementedError

    def save(
        self,
        graph: ExperimentGraph,
        action: str,
        now: datetime,
        restored_from: Optional[int] = None,
    ) -> Optional[Revision]:
        """Persist working copy. Core returns None. Implements BR-12, D6 boundary."""
        raise NotImplementedError

    # D6 declarations only; omitted from V1.8 core/fakes per AGENTS rule 11:
    # versions(project_id) -> list[Revision]
    # load_version(project_id, version_id) -> ExperimentGraph
