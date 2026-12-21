from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
import yaml

from src.domain.enums import NodeStatus
from src.domain.exceptions import PersistenceError, UnknownEntityError
from src.domain.graph import ExperimentGraph
from src.domain.models import Patch
from src.infrastructure.markdown_repository import (
    PROJECT_FILE,
    MARKER_NAME,
    MarkdownNotebookRepository,
)


NOW = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
LATER = datetime(2026, 1, 2, 9, 0, tzinfo=timezone.utc)


def _projects_root(tmp_path: Path) -> Path:
    return tmp_path / "data" / "projects"


def _graph(project_id: str = "alpha") -> ExperimentGraph:
    graph = ExperimentGraph(project_id, "Alpha Project", 1, "# Project notes\nalpha")
    base = graph.create_node("Base", {"temperature": 21}, "base notes\n\nMore.", NOW)
    base.complete({"score": 0.1}, NOW, {"score": "s"})
    child = graph.branch_child(
        base.node_id,
        {base.node_id},
        {},
        "Child",
        {"temperature": 22},
        "child notes\n\nMore.",
        NOW,
    )
    other = graph.create_node("Other", {}, "other notes", NOW)
    graph.add_link(other.node_id, child.node_id, "context")
    child.update_content(Patch(draft_results={"gain": 2.0}, draft_units={"gain": "dB"}), NOW)
    return graph


def _read_frontmatter(path: Path, loader: Any = yaml.SafeLoader) -> tuple[dict[str, Any], str]:
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    assert lines[0].strip() == "---"
    end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    data = yaml.load("".join(lines[1:end]), Loader=loader)
    assert isinstance(data, dict)
    return data, "".join(lines[end + 1:])


def _write_frontmatter(path: Path, record: dict[str, Any], body: str) -> None:
    yaml_text = yaml.safe_dump(record, sort_keys=False, allow_unicode=True, default_flow_style=False)
    path.write_text("---\n" + yaml_text + "---\n" + body, encoding="utf-8")


def _project_files(project_dir: Path) -> dict[Path, bytes]:
    files = [project_dir / PROJECT_FILE]
    nodes_dir = project_dir / "nodes"
    if nodes_dir.exists():
        files.extend(sorted(nodes_dir.glob("*.md")))
    return {path: path.read_bytes() for path in files if path.exists()}


def test_ti01_round_trip_preserves_records_and_rebuilds_edges(tmp_path: Path) -> None:
    """Verifies TI-01: YAML frontmatter round trip and reconstructed adjacency."""
    root = _projects_root(tmp_path)
    repo = MarkdownNotebookRepository(root)
    graph = _graph()
    repo.save(graph, "create", NOW)

    project_dir = root / "alpha"
    project_record, project_notes = _read_frontmatter(project_dir / PROJECT_FILE)
    assert project_record == {"project_id": "alpha", "name": "Alpha Project", "next_seq": 4}
    assert project_notes == "# Project notes\nalpha"

    node_path = project_dir / "nodes" / "E001.md"
    record, notes = _read_frontmatter(node_path)
    assert "notes" not in record
    assert "child_ids" not in record
    assert notes == "base notes\n\nMore."
    front_text = node_path.read_text(encoding="utf-8").split("---")[1]
    assert "copied_from_id:" in front_text
    assert "link_labels:" in front_text
    assert "result_units:" in front_text
    assert "draft_units:" in front_text

    reloaded_repo = MarkdownNotebookRepository(root)
    report = reloaded_repo.load_all()
    assert report.diagnostics == []
    assert len(report.graphs) == 1
    loaded = report.graphs[0]
    base = loaded.get_node("E001")
    child = loaded.get_node("E002")
    other = loaded.get_node("E003")
    assert base.status is NodeStatus.COMPLETED
    assert base.results == {"score": 0.1}
    assert base.result_units == {"score": "s"}
    assert base.child_ids == ["E002"]
    assert child.copied_from_id == "E001"
    assert child.parent_ids == ["E001", "E003"]
    assert child.link_labels == {"E003": "context"}
    assert child.draft_results == {"gain": 2.0}
    assert child.draft_units == {"gain": "dB"}
    assert other.child_ids == ["E002"]
    assert base.created_at.tzinfo is not None
    assert base.created_at.utcoffset() is not None


def test_ti02_duplicate_yaml_key_is_reported_and_project_isolated(tmp_path: Path) -> None:
    """Verifies TI-02: duplicate YAML key rejects the affected project without rewriting files."""
    root = _projects_root(tmp_path)
    repo = MarkdownNotebookRepository(root)
    graph = _graph()
    repo.save(graph, "create", NOW)
    node_path = root / "alpha" / "nodes" / "E001.md"
    text = node_path.read_text(encoding="utf-8")
    node_path.write_text(text.replace("title: Base", "title: Base\ntitle: Duplicate"), encoding="utf-8")
    damaged = node_path.read_bytes()

    report = repo.load_all()
    assert report.graphs == []
    assert len(report.diagnostics) == 1
    diag = report.diagnostics[0]
    assert diag.project_id == "alpha"
    assert "E001.md" in diag.file
    assert "duplicate key: title" in diag.cause
    assert node_path.read_bytes() == damaged
    with pytest.raises(PersistenceError) as exc:
        repo.save(graph, "update", LATER)
    assert exc.value.requires_isolation is True


def test_ti03_filename_id_mismatch_is_reported(tmp_path: Path) -> None:
    """Verifies TI-03: renamed node file is rejected and preserved."""
    root = _projects_root(tmp_path)
    repo = MarkdownNotebookRepository(root)
    repo.save(_graph(), "create", NOW)
    nodes_dir = root / "alpha" / "nodes"
    renamed = nodes_dir / "E007.md"
    (nodes_dir / "E002.md").rename(renamed)
    damaged = renamed.read_bytes()

    report = repo.load_all()
    assert report.graphs == []
    assert len(report.diagnostics) == 1
    diag = report.diagnostics[0]
    assert diag.file == "nodes/E007.md"
    assert "does not match node_id" in diag.cause
    assert renamed.read_bytes() == damaged


def test_ti04_write_failure_restores_original_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifies TI-04: staged write failure rolls back originals and clears the marker."""
    root = _projects_root(tmp_path)
    repo = MarkdownNotebookRepository(root)
    graph = _graph()
    repo.save(graph, "create", NOW)
    original = _project_files(root / "alpha")

    candidate = graph.copy()
    candidate.set_project_notes("changed notes")
    calls = 0
    original_replace = repo._replace_file

    def fail_second(src: Path, dest: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("injected second replacement failure")
        original_replace(src, dest)

    monkeypatch.setattr(repo, "_replace_file", fail_second)
    with pytest.raises(PersistenceError) as exc:
        repo.save(candidate, "set_project_notes", LATER)
    assert exc.value.requires_isolation is False
    assert calls == 2
    assert not (root / "alpha" / MARKER_NAME).exists()
    for path, content in original.items():
        assert path.read_bytes() == content


def test_ti05_missing_root_reports_empty_project_list(tmp_path: Path) -> None:
    """Verifies TI-05: a missing projects root produces an empty report without creating files."""
    root = tmp_path / "data" / "projects"
    repo = MarkdownNotebookRepository(root)
    report = repo.load_all()
    assert report.graphs == []
    assert report.diagnostics == []
    assert not root.exists()


def test_ti07_units_round_trip_and_missing_legacy_units_are_unspecified(tmp_path: Path) -> None:
    """Verifies TI-07: result/draft units persist, legacy units stay unspecified, no history is created."""
    root = _projects_root(tmp_path)
    repo = MarkdownNotebookRepository(root)
    repo.save(_graph(), "create", NOW)
    report = MarkdownNotebookRepository(root).load_all()
    loaded = report.graphs[0]
    assert loaded.get_node("E001").result_units == {"score": "s"}
    assert loaded.get_node("E002").draft_units == {"gain": "dB"}
    assert not (root / "alpha" / "history").exists()
    assert not hasattr(repo, "versions")

    node_path = root / "alpha" / "nodes" / "E001.md"
    record, body = _read_frontmatter(node_path)
    record.pop("result_units", None)
    record.pop("draft_units", None)
    _write_frontmatter(node_path, record, body)
    legacy_bytes = node_path.read_bytes()

    legacy_report = MarkdownNotebookRepository(root).load_all()
    assert legacy_report.diagnostics == []
    legacy = legacy_report.graphs[0].get_node("E001")
    assert legacy.results == {"score": 0.1}
    assert legacy.result_units == {}
    assert node_path.read_bytes() == legacy_bytes


@pytest.mark.parametrize(
    ("case", "fragment"),
    [
        ("source_outside_parents", "copied_from_id must be present in parent_ids"),
        ("unit_on_text", "unit provided for non-numeric metric"),
        ("repeated_unit_key", "duplicate key: score"),
        ("cycle", "cycle detected"),
        ("missing_parent", "missing parent E009 for E002"),
    ],
)
def test_ti08_corruption_isolated_with_project_file_and_cause(tmp_path: Path, case: str, fragment: str) -> None:
    """Verifies TI-08: corrupt working data is reported by project/file/cause and never rewritten."""
    root = _projects_root(tmp_path)
    repo = MarkdownNotebookRepository(root)
    repo.save(_graph("alpha"), "create", NOW)
    repo.save(_graph("beta"), "create", NOW)
    nodes_dir = root / "alpha" / "nodes"
    node_path = nodes_dir / "E002.md" if case in {"source_outside_parents", "missing_parent"} else nodes_dir / "E001.md"
    record, body = _read_frontmatter(node_path)

    if case == "source_outside_parents":
        record["copied_from_id"] = "E009"
        _write_frontmatter(node_path, record, body)
    elif case == "unit_on_text":
        record["results"] = {"score": "fast"}
        record["result_units"] = {"score": "s"}
        _write_frontmatter(node_path, record, body)
    elif case == "repeated_unit_key":
        _write_frontmatter(node_path, record, body)
        lines = node_path.read_text(encoding="utf-8").splitlines(keepends=True)
        for index, line in enumerate(lines):
            if line.strip() == "score: s":
                indent = line[:len(line) - len(line.lstrip())]
                lines.insert(index + 1, f"{indent}score: ms\n")
                break
        node_path.write_text("".join(lines), encoding="utf-8")
    elif case == "cycle":
        record["parent_ids"] = ["E002"]
        _write_frontmatter(node_path, record, body)
    elif case == "missing_parent":
        record["parent_ids"] = ["E001", "E003", "E009"]
        _write_frontmatter(node_path, record, body)

    damaged_bytes = {path: path.read_bytes() for path in nodes_dir.glob("*.md")}
    report = repo.load_all()
    alpha = [d for d in report.diagnostics if d.project_id == "alpha"]
    assert len(alpha) == 1
    assert alpha[0].file.startswith("nodes/")
    assert fragment in alpha[0].cause
    assert "trusted external copy" in alpha[0].cause
    assert [g.project_id for g in report.graphs] == ["beta"]
    for path, content in damaged_bytes.items():
        assert path.read_bytes() == content


def test_ti09_failed_rollback_leaves_marker_and_blocks_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifies TI-09: failed rollback isolates the project and restart keeps it blocked."""
    root = _projects_root(tmp_path)
    repo = MarkdownNotebookRepository(root)
    alpha = _graph("alpha")
    beta = _graph("beta")
    repo.save(alpha, "create", NOW)
    repo.save(beta, "create", NOW)

    candidate = alpha.copy()
    candidate.set_project_notes("changed")
    calls = 0
    original_replace = repo._replace_file

    def fail_second(src: Path, dest: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("injected second replacement failure")
        original_replace(src, dest)

    monkeypatch.setattr(repo, "_replace_file", fail_second)
    monkeypatch.setattr(repo, "_restore_file", lambda backup, dest: (_ for _ in ()).throw(OSError("injected rollback failure")))
    with pytest.raises(PersistenceError) as exc:
        repo.save(candidate, "set_project_notes", LATER)
    assert exc.value.requires_isolation is True
    assert (root / "alpha" / MARKER_NAME).exists()

    restarted = MarkdownNotebookRepository(root)
    report = restarted.load_all()
    assert [d.project_id for d in report.diagnostics] == ["alpha"]
    assert report.diagnostics[0].file == MARKER_NAME
    assert [g.project_id for g in report.graphs] == ["beta"]
    with pytest.raises(PersistenceError) as blocked:
        restarted.save(alpha, "set_project_notes", LATER)
    assert blocked.value.requires_isolation is True
    restarted.save(report.graphs[0], "set_project_notes", LATER)
    assert (root / "alpha" / MARKER_NAME).exists()


def test_ti10_deleted_source_does_not_create_automatic_baseline(tmp_path: Path) -> None:
    """Verifies TI-10: deletion preserves child content/link, promotes main, and creates no history."""
    root = _projects_root(tmp_path)
    repo = MarkdownNotebookRepository(root)
    graph = _graph()
    repo.save(graph, "create", NOW)

    candidate = graph.copy()
    candidate.delete_node("E001")
    repo.save(candidate, "delete_node", LATER)

    report = MarkdownNotebookRepository(root).load_all()
    assert report.diagnostics == []
    loaded = report.graphs[0]
    with pytest.raises(UnknownEntityError):
        loaded.get_node("E001")
    child = loaded.get_node("E002")
    assert child.is_main()
    assert child.copied_from_id is None
    assert child.parent_ids == ["E003"]
    assert child.link_labels == {"E003": "context"}
    assert child.parameters == {"temperature": 22}
    assert child.draft_results == {"gain": 2.0}
    assert child.draft_units == {"gain": "dB"}
    assert loaded.source_of("E002") is None
    assert loaded.get_node("E003").child_ids == ["E002"]
    assert not (root / "alpha" / "history").exists()
    assert not hasattr(repo, "restore_version")


def test_saved_yaml_has_no_anchors_or_aliases_for_equal_timestamps(tmp_path: Path) -> None:
    """Verifies TI-01: YAML output never emits anchors/aliases for shared values."""
    root = _projects_root(tmp_path)
    repo = MarkdownNotebookRepository(root)
    graph = ExperimentGraph("alpha", "Alpha Project", 1, "")
    node = graph.create_node("Same ts", {"lr": 0.1}, "notes", NOW)
    node.complete({"score": 1.0}, NOW, {"score": "ratio"})
    repo.save(graph, "complete", NOW)

    node_path = root / "alpha" / "nodes" / "E001.md"
    text = node_path.read_text(encoding="utf-8")
    assert "&id" not in text
    assert "*id" not in text
    record, _ = _read_frontmatter(node_path)
    assert record["updated_at"] == record["executed_at"] == NOW
