from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
import json
import os
from uuid import uuid4

import yaml

from src.domain.exceptions import InvalidInputError, PersistenceError
from src.domain.graph import ExperimentGraph
from src.domain.models import LoadDiagnostic, LoadReport, Revision
from src.domain.node import ExperimentNode
from src.domain.repository import NotebookRepository


MARKER_NAME = "_incomplete_transaction.json"
PROJECT_FILE = "_project.md"
NODES_DIR = "nodes"
ROLLBACK_DIR = "_rollback"
STAGING_DIR = "_staging"
HISTORY_DIR = "history"


class UniqueKeySafeLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects duplicate mapping keys after trimming. Implements BR-02, section 5, TI-02/TI-08."""


class _NoAliasSafeDumper(yaml.SafeDumper):
    """Safe dumper that never emits YAML anchors/aliases. Implements BR-12, section 5."""

    def ignore_aliases(self, data: object) -> bool:
        return True


def _construct_unique_mapping(loader: UniqueKeySafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    """Construct mapping while rejecting duplicate keys. Implements section 5, TI-02/TI-08."""
    mapping: dict[Any, Any] = {}
    seen: set[str] = set()
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if isinstance(key, str):
            normalized = key.strip()
            if normalized in seen:
                raise InvalidInputError(f"duplicate key: {normalized}")
            seen.add(normalized)
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


UniqueKeySafeLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping)


class MarkdownNotebookRepository(NotebookRepository):
    """Markdown/YAML working-copy repository. Implements BR-12/16, section 5, TI-01-05/TI-07-10."""

    def __init__(self, root: Path):
        if not isinstance(root, Path):
            raise TypeError("root must be a Path")
        self.root = root
        self._isolated: set[str] = set()

    def load_all(self) -> LoadReport:
        """Load and validate all projects. Implements UC-01, section 5, TI-02/03/05/07/08/09."""
        graphs: list[ExperimentGraph] = []
        diagnostics: list[LoadDiagnostic] = []
        if not self.root.exists():
            return LoadReport(graphs=graphs, diagnostics=diagnostics)
        if not self.root.is_dir():
            raise PersistenceError(f"projects root is not a directory: {self.root}")
        self._isolated = set()

        for project_dir in sorted(self.root.iterdir(), key=lambda p: p.name):
            if not project_dir.is_dir():
                continue
            project_id = project_dir.name
            marker_path = project_dir / MARKER_NAME
            if marker_path.exists():
                diagnostics.append(LoadDiagnostic(
                    project_id=project_id,
                    file=MARKER_NAME,
                    cause="incomplete transaction marker present; external recovery required before reopening",
                ))
                self._isolated.add(project_id)
                continue
            try:
                graph = self._load_project(project_dir)
                graphs.append(graph)
            except (PersistenceError, InvalidInputError, yaml.YAMLError, OSError, UnicodeError, ValueError, TypeError) as exc:
                file = getattr(exc, "file", None) or PROJECT_FILE
                diagnostics.append(LoadDiagnostic(project_id=project_id, file=str(file), cause=self._cause(exc)))
                self._isolated.add(project_id)
        return LoadReport(graphs=graphs, diagnostics=diagnostics)

    def save(
        self,
        graph: ExperimentGraph,
        action: str,
        now: datetime,
        restored_from: int | None = None,
    ) -> Revision | None:
        """Stage, back up, and commit working-copy files. Implements BR-12, section 5, TI-01/04/07/09/10."""
        if not isinstance(graph, ExperimentGraph):
            raise InvalidInputError("graph must be an ExperimentGraph")
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise InvalidInputError("now must be timezone-aware")
        project_id = graph.project_id
        if project_id in self._isolated or self._marker_path(project_id).exists():
            raise PersistenceError(f"project is isolated: {project_id}", requires_isolation=True)

        project_dir = self._project_dir(project_id)
        nodes_dir = project_dir / NODES_DIR
        project_file = project_dir / PROJECT_FILE
        if project_dir.exists():
            try:
                self._load_project(project_dir)
            except Exception as exc:
                self._isolated.add(project_id)
                raise PersistenceError(
                    f"project is damaged and cannot be overwritten: {project_id}; {self._cause(exc)}",
                    requires_isolation=True,
                ) from exc

        staged: list[tuple[Path, bytes]] = []
        project_record = {
            "project_id": graph.project_id,
            "name": graph.name,
            "next_seq": graph.next_seq,
        }
        staged.append((project_file, self._render_frontmatter(project_record, graph.project_notes)))
        for node in graph.all_nodes():
            record = node.to_record()
            record.pop("notes", None)
            staged.append((nodes_dir / f"{node.node_id}.md", self._render_frontmatter(record, node.notes)))

        existing_nodes = sorted(p for p in nodes_dir.glob("*.md")) if nodes_dir.exists() else []
        keep = {path.name for path, _ in staged if path.parent == nodes_dir}
        removals = [p for p in existing_nodes if p.name not in keep]

        backups: dict[Path, tuple[Path, bytes]] = {}
        transaction_id = uuid4().hex
        rollback_dir = project_dir / ROLLBACK_DIR / transaction_id
        staging_dir = project_dir / STAGING_DIR / transaction_id
        marker_path = self._marker_path(project_id)

        try:
            self.root.mkdir(parents=True, exist_ok=True)
            project_dir.mkdir(parents=True, exist_ok=True)
            nodes_dir.mkdir(parents=True, exist_ok=True)
            rollback_dir.mkdir(parents=True, exist_ok=True)
            staging_dir.mkdir(parents=True, exist_ok=True)

            staged_paths: list[tuple[Path, Path]] = []
            for index, (dest, content) in enumerate(staged):
                tmp = staging_dir / f"{index:04d}_{dest.name}"
                tmp.write_bytes(content)
                staged_paths.append((tmp, dest))

            self._write_marker(marker_path, project_id, action, now, transaction_id, graph)

            # Back up every original before any replacement or removal.
            for tmp, dest in staged_paths:
                if dest.exists():
                    backup = rollback_dir / dest.name
                    backup.write_bytes(dest.read_bytes())
                    backups[dest] = (backup, dest.read_bytes())
            for dest in removals:
                backup = rollback_dir / dest.name
                backup.write_bytes(dest.read_bytes())
                backups[dest] = (backup, dest.read_bytes())

            for tmp, dest in staged_paths:
                self._replace_file(tmp, dest)
            for dest in removals:
                self._remove_file(dest)

            self._cleanup_transaction(project_dir, rollback_dir, staging_dir, marker_path)
            return None
        except Exception as exc:
            rollback_error: Exception | None = None
            for dest, (backup, _original) in backups.items():
                try:
                    self._restore_file(backup, dest)
                except Exception as inner:  # pragma: no cover - failure path exercised by injection
                    rollback_error = inner
            if rollback_error is not None:
                self._isolated.add(project_id)
                raise PersistenceError(
                    f"rollback failed for {project_id}: {self._cause(rollback_error)}",
                    requires_isolation=True,
                ) from rollback_error
            self._cleanup_transaction(project_dir, rollback_dir, staging_dir, marker_path)
            if isinstance(exc, PersistenceError):
                raise
            raise PersistenceError(f"save failed for {project_id}: {self._cause(exc)}") from exc

    # D6 declarations only: versions/load_version are intentionally not implemented in V1.8 core.

    def _load_project(self, project_dir: Path) -> ExperimentGraph:
        """Load one project directory. Implements section 5, TI-01/02/03/07/08."""
        project_file = project_dir / PROJECT_FILE
        if not project_file.exists():
            raise self._with_file(PersistenceError(f"missing {PROJECT_FILE}"), PROJECT_FILE)
        project_front, project_notes = self._parse_file(project_file)
        if set(project_front) != {"project_id", "name", "next_seq"}:
            raise self._with_file(InvalidInputError("project frontmatter must contain project_id, name, next_seq"), PROJECT_FILE)
        project_id = project_front["project_id"]
        if project_id != project_dir.name:
            raise self._with_file(InvalidInputError(f"project_id {project_id!r} does not match directory {project_dir.name!r}"), PROJECT_FILE)
        name = project_front["name"]
        if not isinstance(name, str) or not name.strip():
            raise self._with_file(InvalidInputError("name must be a non-empty string"), PROJECT_FILE)
        next_seq = project_front["next_seq"]
        if not isinstance(next_seq, int) or isinstance(next_seq, bool) or next_seq < 1:
            raise self._with_file(InvalidInputError("next_seq must be a positive integer"), PROJECT_FILE)

        nodes_dir = project_dir / NODES_DIR
        node_files: list[Path] = []
        if nodes_dir.exists():
            node_files = sorted(nodes_dir.glob("*.md"), key=lambda p: p.name)
        records: list[tuple[Path, dict[str, object]]] = []
        for path in node_files:
            front, body = self._parse_file(path)
            record = dict(front)
            record["notes"] = body
            # Older files may omit unit maps; absence means unspecified units.
            record.setdefault("draft_units", {})
            record.setdefault("result_units", {})
            node_id = record.get("node_id")
            if not isinstance(node_id, str) or path.stem != node_id:
                raise self._with_file(
                    InvalidInputError(f"filename {path.name} does not match node_id {node_id!r}"),
                    f"{NODES_DIR}/{path.name}",
                )
            try:
                ExperimentNode.from_record(record)
            except (InvalidInputError, ValueError, TypeError) as exc:
                raise self._with_file(exc, f"{NODES_DIR}/{path.name}") from exc
            records.append((path, record))

        graph = ExperimentGraph(project_id, name, next_seq, project_notes)
        for path, record in records:
            try:
                node = ExperimentNode.from_record(record)
            except (InvalidInputError, ValueError, TypeError) as exc:
                raise self._with_file(exc, f"{NODES_DIR}/{path.name}") from exc
            if node.node_id != path.stem:
                raise self._with_file(InvalidInputError("node id mismatch"), f"{NODES_DIR}/{path.name}")
            graph.insert_node(node)

        max_seq = 0
        for node in graph.all_nodes():
            digits = node.node_id[1:]
            if digits.isdigit():
                max_seq = max(max_seq, int(digits))
        if max_seq >= next_seq:
            raise self._with_file(InvalidInputError("next_seq does not exceed highest node id"), PROJECT_FILE)

        problems = graph.rebuild_links()
        if problems:
            file = self._problem_file(problems, node_files)
            raise self._with_file(InvalidInputError("; ".join(problems)), file)
        # Defensively copy loaded graph so callers cannot mutate repository state.
        return graph.copy()

    def _parse_file(self, path: Path) -> tuple[dict[str, Any], str]:
        """Parse UTF-8 YAML frontmatter and body. Implements section 5, TI-01/TI-02."""
        display_path = self._display_path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise self._with_file(exc, display_path) from exc
        lines = text.splitlines(keepends=True)
        if len(lines) < 2 or lines[0].strip() != "---":
            raise self._with_file(InvalidInputError("missing YAML frontmatter"), display_path)
        end = None
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                end = i
                break
        if end is None:
            raise self._with_file(InvalidInputError("unterminated YAML frontmatter"), display_path)
        yaml_text = "".join(lines[1:end])
        body = "".join(lines[end + 1:])
        try:
            data = yaml.load(yaml_text, Loader=UniqueKeySafeLoader)
        except InvalidInputError as exc:
            raise self._with_file(exc, display_path) from exc
        except yaml.YAMLError as exc:
            raise self._with_file(exc, display_path) from exc
        if not isinstance(data, dict):
            raise self._with_file(InvalidInputError("frontmatter must be a mapping"), display_path)
        return data, body

    def _display_path(self, path: Path) -> str:
        """Return project-relative diagnostic path. Implements section 5, TI-08."""
        if path.name == PROJECT_FILE:
            return PROJECT_FILE
        if path.parent.name == NODES_DIR:
            return f"{NODES_DIR}/{path.name}"
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return path.name

    @staticmethod
    def _render_frontmatter(data: dict[str, Any], body: str) -> bytes:
        """Render YAML frontmatter plus body. Implements section 5, TI-01."""
        yaml_text = yaml.dump(
            data,
            Dumper=_NoAliasSafeDumper,
            sort_keys=False,
            allow_unicode=True,
            default_flow_style=False,
        )
        return ("---\n" + yaml_text + "---\n" + body).encode("utf-8")

    @staticmethod
    def _problem_file(problems: Iterable[str], node_files: list[Path]) -> str:
        """Choose a diagnostic file for graph-level problems. Implements section 5, TI-08."""
        joined = " ".join(problems)
        for path in node_files:
            if path.stem in joined:
                return f"{NODES_DIR}/{path.name}"
        if node_files:
            return f"{NODES_DIR}/{node_files[0].name}"
        return PROJECT_FILE

    def _project_dir(self, project_id: str) -> Path:
        return self.root / project_id

    def _marker_path(self, project_id: str) -> Path:
        return self._project_dir(project_id) / MARKER_NAME

    @staticmethod
    def _write_marker(path: Path, project_id: str, action: str, now: datetime, transaction_id: str, graph: ExperimentGraph) -> None:
        """Write incomplete-transaction marker. Implements section 5, TI-09."""
        payload = {
            "project_id": project_id,
            "action": action,
            "started_at": now.isoformat(),
            "transaction_id": transaction_id,
            "node_ids": [n.node_id for n in graph.all_nodes()],
            "next_seq": graph.next_seq,
        }
        path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

    @staticmethod
    def _cleanup_transaction(project_dir: Path, rollback_dir: Path, staging_dir: Path, marker_path: Path) -> None:
        """Remove temporary write state. Implements section 5 rollback/TI-04."""
        for path in (marker_path,):
            try:
                if path.exists():
                    path.unlink()
            except OSError:
                pass
        for directory in (staging_dir, rollback_dir):
            try:
                if directory.exists():
                    for child in sorted(directory.iterdir(), reverse=True):
                        if child.is_file():
                            child.unlink()
                    directory.rmdir()
            except OSError:
                pass
        try:
            parent = project_dir / ROLLBACK_DIR
            if parent.exists() and not any(parent.iterdir()):
                parent.rmdir()
        except OSError:
            pass
        try:
            parent = project_dir / STAGING_DIR
            if parent.exists() and not any(parent.iterdir()):
                parent.rmdir()
        except OSError:
            pass

    def _replace_file(self, src: Path, dest: Path) -> None:
        """Replace destination with staged file. Implements section 5/TI-04 injection point."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(src, dest)

    def _remove_file(self, path: Path) -> None:
        """Remove a file staged for deletion. Implements section 5/TI-10."""
        if path.exists():
            path.unlink()

    def _restore_file(self, backup: Path, dest: Path) -> None:
        """Restore a backed-up file. Implements section 5/TI-04/TI-09 injection point."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(backup, dest)

    @staticmethod
    def _with_file(exc: Exception, file: str) -> Exception:
        """Attach file name to diagnostic exceptions. Implements section 5, TI-08."""
        try:
            setattr(exc, "file", file)
        except Exception:  # pragma: no cover
            pass
        return exc

    @staticmethod
    def _cause(exc: BaseException) -> str:
        """Format diagnostic cause with next-step guidance. Implements section 5, TI-08."""
        message = str(exc) or exc.__class__.__name__
        if isinstance(exc, InvalidInputError):
            return f"{message}. Original files kept. Check the file or a trusted external copy, then reopen."
        return f"{message}. Original files kept. Check the file or a trusted external copy, then reopen."
