from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from html import escape

from nicegui import ui

from src.domain.comparator import NodeComparator
from src.domain.enums import EdgeKind, NodeStatus, StatusAction
from src.domain.exceptions import (
    ConfirmationRequiredError,
    CycleDetectedError,
    InvalidInputError,
    InvalidStateTransitionError,
    MissingResultsError,
    NodeLockedError,
    PersistenceError,
    UnknownEntityError,
)
from src.domain.graph import ExperimentGraph
from src.domain.models import ComparisonTable, DuplicateWarning, GraphSummary, NodeDetails, Patch, Receipt
from src.domain.search import GraphSearchEngine, SearchQuery
from src.domain.service import NotebookService
from src.infrastructure.markdown_repository import MarkdownNotebookRepository


DOMAIN_ERRORS = (
    InvalidInputError,
    UnknownEntityError,
    CycleDetectedError,
    InvalidStateTransitionError,
    MissingResultsError,
    NodeLockedError,
    ConfirmationRequiredError,
    PersistenceError,
)

STATUS_COLORS = {
    NodeStatus.PLANNED: ("#e3f2fd", "#1565c0", "#0d47a1"),
    NodeStatus.IN_PROGRESS: ("#fff3e0", "#ef6c00", "#e65100"),
    NodeStatus.COMPLETED: ("#e8f5e9", "#2e7d32", "#1b5e20"),
    NodeStatus.ABANDONED: ("#fdecea", "#c62828", "#b71c1c"),
}

REASON_LABELS = {
    "unfinished": "unfinished run",
    "missing_value": "value missing",
    "non_numeric": "non-numeric value",
    "missing_unit": "unit missing",
    "unit_mismatch": "different units",
}

UNIT_UNSET = "__select_unit__"
UNIT_NONE = "Unspecified"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _notify_domain_error(exc: BaseException) -> None:
    ui.notify(f"{type(exc).__name__}: {exc}", type="negative", close_button=True, multi_line=True)


def _notify_warning(receipt: Receipt | None) -> None:
    if receipt is None:
        return
    for warning in receipt.warnings:
        matches = ", ".join(warning.matching_ids) if warning.matching_ids else "none"
        ui.notify(f"{warning.reason.value}: matching {matches}", type="warning", close_button=True)


def _parse_value(text: str) -> str | int | float:
    stripped = text.strip()
    if not stripped:
        return ""
    try:
        return int(stripped)
    except ValueError:
        pass
    try:
        return float(stripped)
    except ValueError:
        return stripped


def _optional_float(text: str, label: str) -> float | None:
    stripped = text.strip()
    if not stripped:
        return None
    try:
        return float(stripped)
    except ValueError as exc:
        raise InvalidInputError(f"{label} must be a number") from exc


def _format_cell(value: Any, unit: str | None = None) -> str:
    if value is None:
        return "—"
    suffix = f" {unit}" if unit else ""
    return f"{value}{suffix}"


class MapEditor:
    def __init__(
        self,
        container: ui.Element,
        key_suggestions: Callable[[str], list[str]],
        unit_suggestions: Callable[[str, str], list[str]] | None = None,
        on_change: Callable[[], None] | None = None,
        entries: dict[str, Any] | None = None,
        units: dict[str, str] | None = None,
    ):
        self.container = container
        self.key_suggestions = key_suggestions
        self.unit_suggestions = unit_suggestions
        self.on_change = on_change
        self.rows: list[dict[str, str]] = []
        for key, value in (entries or {}).items():
            self.rows.append({
                "key": str(key),
                "value": str(value),
                "unit": (units or {}).get(str(key), ""),
            })
        if not self.rows:
            self.rows.append({"key": "", "value": "", "unit": ""})
        self.render()

    def render(self) -> None:
        self.container.clear()
        with self.container:
            for index, row in enumerate(self.rows):
                with ui.row().classes("w-full items-start gap-2"):
                    key_input = ui.input("Key", value=row["key"], on_change=lambda e, i=index: self._set_key(i, e.value)).classes("w-40")
                    value_input = ui.input("Value", value=row["value"], on_change=lambda e, i=index: self._set_value(i, e.value)).classes("w-40")
                    unit_input = None
                    if self.unit_suggestions is not None:
                        unit_input = ui.input(
                            "Unit",
                            value=row["unit"],
                            placeholder="optional / custom",
                            on_change=lambda e, i=index: self._set_unit(i, e.value),
                        ).classes("w-36")
                    ui.button(icon="delete", color="negative", on_click=lambda i=index: self._remove(i)).props("dense flat")
                key_suggestions = ui.row().classes("w-full gap-1 q-pl-sm")
                self._render_key_suggestions(index, key_suggestions, key_input)
                if unit_input is not None:
                    unit_suggestions = ui.row().classes("w-full gap-1 q-pl-sm")
                    self._render_unit_suggestions(index, unit_suggestions, unit_input)
                ui.separator()
            ui.button("Add row", icon="add", on_click=self.add_row).props("outline dense")

    def add_row(self) -> None:
        self.rows.append({"key": "", "value": "", "unit": ""})
        self.render()
        self._changed()

    def values(self) -> tuple[dict[str, Any], dict[str, str]]:
        entries: dict[str, Any] = {}
        units: dict[str, str] = {}
        for row in self.rows:
            key = row["key"].strip()
            value_text = row["value"].strip()
            unit = row["unit"].strip()
            if not key and not value_text and not unit:
                continue
            entries[key] = _parse_value(row["value"])
            if unit:
                units[key] = unit
        return entries, units

    def _set_key(self, index: int, value: str) -> None:
        self.rows[index]["key"] = value
        self._changed()

    def _set_value(self, index: int, value: str) -> None:
        self.rows[index]["value"] = value
        self._changed()

    def _set_unit(self, index: int, value: str) -> None:
        self.rows[index]["unit"] = value
        self._changed()

    def _remove(self, index: int) -> None:
        self.rows.pop(index)
        self.render()
        self._changed()

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()

    def _render_key_suggestions(self, index: int, container: ui.Row, key_input: ui.Input) -> None:
        container.clear()
        prefix = self.rows[index]["key"].strip()
        if not prefix:
            return
        with container:
            for name in self.key_suggestions(prefix)[:8]:
                ui.button(name, on_click=lambda _, n=name, i=index, inp=key_input: self._apply_key(i, n, inp)).props("dense flat size=sm")

    def _render_unit_suggestions(self, index: int, container: ui.Row, unit_input: ui.Input) -> None:
        container.clear()
        if self.unit_suggestions is None:
            return
        metric = self.rows[index]["key"].strip()
        prefix = self.rows[index]["unit"].strip()
        if not metric:
            return
        with container:
            for name in self.unit_suggestions(metric, prefix)[:8]:
                ui.button(name, on_click=lambda _, n=name, i=index, inp=unit_input: self._apply_unit(i, n, inp)).props("dense flat size=sm")

    def _apply_key(self, index: int, name: str, key_input: ui.Input) -> None:
        key_input.value = name
        self.rows[index]["key"] = name
        self._changed()

    def _apply_unit(self, index: int, name: str, unit_input: ui.Input) -> None:
        unit_input.value = name
        self.rows[index]["unit"] = name
        self._changed()


class NotebookApp:
    def __init__(self) -> None:
        self.service = NotebookService(
            MarkdownNotebookRepository(Path("data") / "projects"),
            GraphSearchEngine(),
            NodeComparator(),
        )
        self.project_id: str | None = None
        self.selected_id: str | None = None
        self.summary: GraphSummary | None = None
        self.matches: list[str] = []
        self.dirty = False
        self.pending_submit: Callable[[], None] | None = None

    def build(self) -> None:
        ui.colors(primary="#157971", secondary="#476780", accent="#0d47a1")
        with ui.header().classes("bg-primary text-white items-center justify-between px-6 shadow-2"):
            ui.label("DAG Experiment Notebook").classes("text-h6 font-semibold")
            ui.label("Working copy · V1.8").classes("text-caption opacity-80")
        with ui.row().classes("w-full h-[calc(100vh-64px)] gap-0"):
            with ui.column().classes("w-72 shrink-0 bg-grey-1 q-pa-md gap-3 overflow-auto border-r"):
                self._build_sidebar()
            with ui.column().classes("flex-1 q-pa-md gap-3 overflow-auto"):
                self._build_workspace()
            with ui.column().classes("w-[460px] shrink-0 bg-grey-1 q-pa-md gap-3 overflow-auto border-l"):
                self._build_inspector()
        self._restore()

    def _build_sidebar(self) -> None:
        ui.label("Projects").classes("text-subtitle1 font-bold")
        self.project_select = ui.select({}, label="Project", on_change=lambda e: self._choose_project(e.value)).classes("w-full")
        ui.button("New project", icon="add", on_click=self._open_project_dialog).classes("w-full")
        ui.button("Project notes", icon="description", on_click=self._open_notes_dialog).classes("w-full")
        ui.separator()
        ui.label("Use cases").classes("text-caption text-grey-7")
        ui.label("UC-01 projects · UC-02 plan · UC-03 results").classes("text-caption")
        ui.label("UC-04 lineage · UC-05 find · UC-06 compare").classes("text-caption")

    def _build_workspace(self) -> None:
        self.project_header = ui.row().classes("w-full items-center justify-between")
        with ui.row().classes("w-full items-end gap-2 flex-wrap"):
            self.search_input = ui.input("Search", on_change=lambda e: self._on_search_change()).classes("w-64")
            self.status_select = ui.select(
                [status.value for status in NodeStatus],
                label="Status",
                multiple=True,
                clearable=True,
                on_change=lambda e: self._on_search_change(),
            ).classes("w-48")
            self.param_key = ui.input("Parameter key", on_change=lambda e: self._on_search_change()).classes("w-36")
            self.param_min = ui.input("Min", on_change=lambda e: self._on_search_change()).classes("w-24")
            self.param_max = ui.input("Max", on_change=lambda e: self._on_search_change()).classes("w-24")
            self.result_key = ui.input("Result key", on_change=lambda e: self._on_result_key_change()).classes("w-36")
            self.result_unit = ui.select([UNIT_UNSET, UNIT_NONE], label="Unit", value=UNIT_UNSET, on_change=lambda e: self._on_search_change()).classes("w-36")
            self.unit_hint = ui.label("").classes("text-caption text-orange-8 self-center")
            self.result_min = ui.input("Min", on_change=lambda e: self._on_search_change()).classes("w-24")
            self.result_max = ui.input("Max", on_change=lambda e: self._on_search_change()).classes("w-24")
            ui.button("Clear filters", icon="filter_off", on_click=self._clear_filters).props("outline dense")

        with ui.row().classes("w-full gap-2 flex-wrap"):
            ui.button("New experiment", icon="add", on_click=self._open_new_node_dialog)
            ui.button("Branch experiment", icon="account_tree", on_click=self._open_branch_dialog)
            ui.button("Link", icon="link", on_click=self._open_link_dialog)
            ui.button("Label link", icon="label", on_click=self._open_label_dialog)
            ui.button("Unlink", icon="link_off", on_click=self._open_unlink_dialog)
            ui.button("Delete preview", icon="delete", color="negative", on_click=self._open_delete_dialog)
            ui.button("Compare", icon="compare", on_click=self._open_compare_dialog)

        self.match_label = ui.label("").classes("text-caption text-grey-7")
        self.graph_container = ui.column().classes("w-full bg-white rounded shadow-2 q-pa-sm min-h-[320px]")
        self.node_list_container = ui.column().classes("w-full")

    def _build_inspector(self) -> None:
        ui.label("Inspector").classes("text-subtitle1 font-bold")
        self.inspector_container = ui.column().classes("w-full gap-2")

    def _restore(self) -> None:
        report, ok = self._call(self.service.restore)
        if not ok:
            return
        for diagnostic in report.diagnostics:
            ui.notify(
                f"Startup diagnostic · {diagnostic.project_id} / {diagnostic.file}: {diagnostic.cause}",
                type="negative",
                close_button=True,
                multi_line=True,
            )
        projects, ok = self._call(self.service.get_projects)
        if not ok:
            return
        if projects:
            self.project_id = projects[0].project_id
        self._refresh_project_options(projects)
        if self.project_id is None:
            ui.notify("No notebook data found. Create a project to begin.", type="info")
        self.refresh()

    def _call(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> tuple[Any, bool]:
        try:
            return func(*args, **kwargs), True
        except DOMAIN_ERRORS as exc:
            _notify_domain_error(exc)
            return None, False

    def _refresh_project_options(self, projects: list[ExperimentGraph] | None = None) -> None:
        if projects is None:
            projects, ok = self._call(self.service.get_projects)
            if not ok:
                return
        options = {project.project_id: f"{project.project_id} — {project.name}" for project in projects}
        self.project_select.options = options
        if self.project_id not in options:
            self.project_id = next(iter(options), None)
        self.project_select.value = self.project_id

    def _choose_project(self, project_id: str | None) -> None:
        if not project_id:
            self.project_id = None
            self.selected_id = None
            self.refresh()
            return
        self.project_id = project_id
        self.selected_id = None
        self.dirty = False
        self.pending_submit = None
        self._clear_filter_values()
        self.refresh()

    def refresh(self) -> None:
        self.project_header.clear()
        self.graph_container.clear()
        self.node_list_container.clear()
        self.inspector_container.clear()
        if self.project_id is None:
            with self.project_header:
                ui.label("No project selected").classes("text-h6")
            with self.graph_container:
                ui.label("Create a project to start a notebook.").classes("text-grey-7")
            self.match_label.text = ""
            return
        summary, ok = self._call(self.service.graph_summary, self.project_id)
        if not ok:
            return
        self.summary = summary
        self._run_search(refresh=False)
        with self.project_header:
            ui.label(f"{summary.name}").classes("text-h6 font-bold")
            ui.label(f"{self.project_id} · {len(summary.cards)} experiments").classes("text-caption text-grey-7")
        self._render_graph(summary)
        self._render_node_list(summary)
        self._render_inspector()

    def _render_graph(self, summary: GraphSummary) -> None:
        self.graph_container.clear()
        with self.graph_container:
            ui.mermaid(self._mermaid(summary), on_node_click=lambda event: self._choose_node(event.node_id))

    def _mermaid(self, summary: GraphSummary) -> str:
        lines = ["flowchart LR"]
        if not summary.cards:
            lines.append('  empty["No experiments yet"]')
        for card in summary.cards:
            fill, stroke, text = STATUS_COLORS[card.status]
            matched = card.node_id in self.matches
            width = "5px" if matched else "2px"
            label = f"{card.node_id}<br/>{escape(card.title)}<br/>{card.status.value}"
            lines.append(f'  {card.node_id}["{label}"]')
            lines.append(f'  classDef {self._class_name(card.status, matched)} fill:{fill},stroke:{stroke},color:{text},stroke-width:{width};')
            lines.append(f"  class {card.node_id} {self._class_name(card.status, matched)};")
        for edge in summary.edges:
            if edge.kind is EdgeKind.SOLID:
                arrow = "-->" if not edge.label else f"-->|{escape(edge.label)}|"
            else:
                arrow = "-.->" if not edge.label else f"-.->|{escape(edge.label)}|"
            lines.append(f"  {edge.parent_id} {arrow} {edge.child_id}")
        return "\n".join(lines)

    @staticmethod
    def _class_name(status: NodeStatus, matched: bool) -> str:
        suffix = "Match" if matched else "Plain"
        return f"{status.value.lower()}{suffix}"

    def _render_node_list(self, summary: GraphSummary) -> None:
        self.node_list_container.clear()
        rows = []
        for card in summary.cards:
            rows.append({
                "id": card.node_id,
                "title": card.title,
                "status": card.status.value,
                "source": card.source_id or "main",
                "score": _format_cell(card.score_value, card.score_unit),
                "match": "yes" if card.node_id in self.matches else "no",
            })
        with self.node_list_container:
            ui.table(
                rows=rows,
                columns=[
                    {"name": "id", "label": "ID", "field": "id", "sortable": True},
                    {"name": "title", "label": "Title", "field": "title", "align": "left"},
                    {"name": "status", "label": "Status", "field": "status"},
                    {"name": "source", "label": "Source", "field": "source"},
                    {"name": "score", "label": "Score", "field": "score"},
                    {"name": "match", "label": "Match", "field": "match"},
                ],
                row_key="id",
                selection="single",
                on_select=lambda event: self._choose_node(event.selection[0]["id"] if event.selection else None),
            ).classes("w-full")

    def _render_inspector(self) -> None:
        self.inspector_container.clear()
        if self.project_id is None or self.selected_id is None:
            with self.inspector_container:
                ui.label("Select a node in the graph or list.").classes("text-grey-7")
            return
        details, ok = self._call(self.service.inspect, self.project_id, self.selected_id)
        if not ok:
            return
        with self.inspector_container:
            ui.label(f"{details.node.node_id} · {details.node.title}").classes("text-h6 font-bold")
            ui.badge(details.node.status.value).props(f"color={self._status_color(details.node.status)}")
            ui.label(f"Origin: {details.source_id or 'main experiment'}").classes("text-caption")
            ui.separator()
            ui.label("Experiment notes").classes("font-bold")
            ui.label(details.node.notes or "No notes saved.").classes("whitespace-pre-wrap text-body2")
            self._render_changes(details)
            self._render_automatic_comparison(details)
            if details.node.is_read_only():
                ui.label("Record locked. Reopen to create a draft for correction.").classes("text-caption text-grey-7")
                ui.button("Reopen", icon="restart_alt", on_click=lambda: self._change_status(StatusAction.REOPEN))
            else:
                self._render_status_buttons(details)
                self._render_plan_form(details)
                self._render_draft_form(details)
                self._render_complete_form(details)

    @staticmethod
    def _status_color(status: NodeStatus) -> str:
        return {
            NodeStatus.PLANNED: "blue-6",
            NodeStatus.IN_PROGRESS: "orange-7",
            NodeStatus.COMPLETED: "green-7",
            NodeStatus.ABANDONED: "red-7",
        }[status]

    def _render_changes(self, details: NodeDetails) -> None:
        visible = [change for change in details.changes if change.kind.value != "UNCHANGED"]
        ui.label("Parameter differences").classes("font-bold")
        if not visible:
            ui.label("No parameter differences.").classes("text-caption text-grey-7")
            return
        for change in visible:
            ui.label(f"{change.key}: {_format_cell(change.before)} → {_format_cell(change.after)}").classes("text-body2")

    def _render_automatic_comparison(self, details: NodeDetails) -> None:
        ui.label("Official result comparison").classes("font-bold")
        if details.result_table is None:
            ui.label("No solid source for automatic comparison.").classes("text-caption text-grey-7")
            return
        self._render_comparison(details.result_table)

    def _render_comparison(self, table: ComparisonTable) -> None:
        if not any(any(row.differs) for row in table.rows):
            ui.label("No differences.").classes("text-caption text-grey-7")
        rows: list[dict[str, Any]] = []
        columns: list[dict[str, Any]] = [
            {"name": "section", "label": "Section", "field": "section"},
            {"name": "metric", "label": "Metric", "field": "metric", "align": "left"},
        ]
        for index, column in enumerate(table.columns):
            name = f"col{index}"
            columns.append({"name": name, "label": f"{column} · {table.statuses[index].value}", "field": name})
        for index in range(1, len(table.columns)):
            name = f"delta{index}"
            columns.append({"name": name, "label": f"Δ {table.columns[index]}", "field": name})
        for row in table.rows:
            item: dict[str, Any] = {"section": row.section, "metric": row.key}
            for index, cell in enumerate(row.cells):
                unit = row.units[index] if index < len(row.units) else None
                item[f"col{index}"] = _format_cell(cell, unit) if row.section == "results" else _format_cell(cell)
            for index in range(1, len(table.columns)):
                target = index - 1
                delta = row.deltas[target] if target < len(row.deltas) else None
                unit = row.delta_units[target] if target < len(row.delta_units) else None
                reason = row.reasons[target] if target < len(row.reasons) else None
                if delta is not None:
                    item[f"delta{index}"] = f"{delta:+.4g} {unit or ''}".strip()
                elif row.section == "results":
                    item[f"delta{index}"] = REASON_LABELS.get(reason or "", "—")
                else:
                    differs = row.differs[target] if target < len(row.differs) else False
                    item[f"delta{index}"] = "different" if differs else "same"
            rows.append(item)
        ui.table(rows=rows, columns=columns, row_key="metric").classes("w-full text-caption")

    def _render_status_buttons(self, details: NodeDetails) -> None:
        with ui.row().classes("gap-2 flex-wrap"):
            if details.node.status is NodeStatus.PLANNED:
                ui.button("Start", icon="play_arrow", on_click=lambda: self._change_status(StatusAction.START))
            if details.node.status in {NodeStatus.PLANNED, NodeStatus.IN_PROGRESS}:
                ui.button("Abandon", icon="block", color="warning", on_click=lambda: self._change_status(StatusAction.ABANDON))

    def _render_plan_form(self, details: NodeDetails) -> None:
        ui.separator()
        ui.label("Edit plan").classes("font-bold")

        def save_plan(confirm: bool = False, then: Callable[[], None] | None = None) -> None:
            entries, _ = editor.values()
            self._save_plan(details.node, title_input, notes_input, entries, confirm, then)

        title_input = ui.input("Title", value=details.node.title, on_change=lambda e: self._mark_dirty(lambda: save_plan())).classes("w-full")
        editor = MapEditor(
            ui.column().classes("w-full"),
            self._suggest_keys,
            on_change=lambda: self._mark_dirty(lambda: save_plan()),
            entries=details.node.parameters,
        )
        notes_input = ui.textarea("Experiment notes", value=details.node.notes, on_change=lambda e: self._mark_dirty(lambda: save_plan())).classes("w-full")
        ui.button("Save plan", icon="save", on_click=lambda: save_plan()).props("outline")

    def _save_plan(
        self,
        node: Any,
        title_input: ui.Input,
        notes_input: ui.Textarea,
        entries: dict[str, Any],
        confirm: bool,
        then: Callable[[], None] | None = None,
    ) -> None:
        if self.project_id is None:
            return
        patch = Patch(title=title_input.value, parameters=entries, notes=notes_input.value, confirm_clear_draft=confirm)
        try:
            receipt = self.service.update_node(self.project_id, node.node_id, patch, _now())
        except ConfirmationRequiredError as exc:
            _notify_domain_error(exc)
            self._open_confirm_dialog(lambda: self._save_plan(node, title_input, notes_input, entries, True, then))
            return
        except DOMAIN_ERRORS as exc:
            _notify_domain_error(exc)
            return
        _notify_warning(receipt)
        self.dirty = False
        self.pending_submit = None
        self.refresh()
        if then is not None:
            then()

    def _render_draft_form(self, details: NodeDetails) -> None:
        ui.separator()
        ui.label("Draft results").classes("font-bold")
        ui.label("Units are per metric. Leave blank for unspecified units.").classes("text-caption text-grey-7")

        def save_draft() -> None:
            self._save_draft(details.node.node_id, editor)

        editor = MapEditor(
            ui.column().classes("w-full"),
            self._suggest_keys,
            self._suggest_units,
            on_change=lambda: self._mark_dirty(save_draft),
            entries=details.node.draft_results,
            units=details.node.draft_units,
        )
        with ui.row().classes("gap-2"):
            ui.button("Save draft", icon="save", on_click=save_draft).props("outline")
            ui.button("Clear draft", icon="clear", on_click=lambda: self._clear_draft(details.node.node_id)).props("outline")

    def _save_draft(self, node_id: str, editor: MapEditor) -> None:
        if self.project_id is None:
            return
        entries, units = editor.values()
        receipt, ok = self._call(
            self.service.update_node,
            self.project_id,
            node_id,
            Patch(draft_results=entries, draft_units=units),
            _now(),
        )
        if not ok:
            return
        _notify_warning(receipt)
        self.dirty = False
        self.pending_submit = None
        self.refresh()

    def _clear_draft(self, node_id: str) -> None:
        if self.project_id is None:
            return
        receipt, ok = self._call(
            self.service.update_node,
            self.project_id,
            node_id,
            Patch(draft_results={}),
            _now(),
        )
        if not ok:
            return
        _notify_warning(receipt)
        self.dirty = False
        self.refresh()

    def _render_complete_form(self, details: NodeDetails) -> None:
        ui.separator()
        ui.label("Complete with official results").classes("font-bold")
        entries = details.node.draft_results or details.node.results
        units = details.node.draft_units or details.node.result_units
        editor = MapEditor(
            ui.column().classes("w-full"),
            self._suggest_keys,
            self._suggest_units,
            on_change=lambda: self._mark_dirty(None),
            entries=entries,
            units=units,
        )
        ui.button("Complete", icon="check", color="positive", on_click=lambda: self._complete(details.node.node_id, editor))

    def _complete(self, node_id: str, editor: MapEditor) -> None:
        if self.project_id is None:
            return
        metrics, units = editor.values()
        result, ok = self._call(
            self.service.change_status,
            self.project_id,
            node_id,
            StatusAction.COMPLETE,
            metrics,
            _now(),
            units,
        )
        if not ok:
            return
        ui.notify(f"Completed {result.node_id}.", type="positive")
        self.dirty = False
        self.pending_submit = None
        self.refresh()

    def _change_status(self, action: StatusAction) -> None:
        if self.project_id is None or self.selected_id is None:
            return
        result, ok = self._call(
            self.service.change_status,
            self.project_id,
            self.selected_id,
            action,
            None,
            _now(),
        )
        if not ok:
            return
        ui.notify(f"{action.value}: {result.node_id}", type="positive")
        self.dirty = False
        self.pending_submit = None
        self.refresh()

    def _mark_dirty(self, submit: Callable[[], None] | None) -> None:
        self.dirty = True
        self.pending_submit = submit

    def _choose_node(self, node_id: str | None) -> None:
        if not node_id or node_id == self.selected_id:
            return
        if self.dirty:
            self._open_dirty_dialog(node_id)
            return
        self.selected_id = node_id
        self._render_inspector()

    def _open_dirty_dialog(self, target_id: str) -> None:
        with ui.dialog() as dialog, ui.card().classes("w-[480px] p-4"):
            ui.label("Unsaved inspector text").classes("text-h6")
            ui.label("Submit, discard, or stay on this node.").classes("text-body2")
            with ui.row().classes("gap-2 justify-end w-full"):
                if self.pending_submit is not None:
                    ui.button("Submit", color="positive", on_click=lambda: self._submit_and_switch(dialog, target_id))
                ui.button("Discard", color="warning", on_click=lambda: self._discard_and_switch(dialog, target_id))
                ui.button("Stay", on_click=dialog.close)
        dialog.open()

    def _submit_and_switch(self, dialog: ui.Dialog, target_id: str) -> None:
        dialog.close()
        if self.pending_submit is not None:
            self.pending_submit()
        if not self.dirty:
            self.selected_id = target_id
            self._render_inspector()

    def _discard_and_switch(self, dialog: ui.Dialog, target_id: str) -> None:
        dialog.close()
        self.dirty = False
        self.pending_submit = None
        self.selected_id = target_id
        self._render_inspector()

    def _open_confirm_dialog(self, on_confirm: Callable[[], None]) -> None:
        with ui.dialog() as dialog, ui.card().classes("w-[480px] p-4"):
            ui.label("Clear saved draft?").classes("text-h6")
            ui.label("Changing parameters clears the saved draft and its units.").classes("text-body2")
            with ui.row().classes("gap-2 justify-end w-full"):
                ui.button("Clear and save", color="warning", on_click=lambda: (dialog.close(), on_confirm()))
                ui.button("Cancel", on_click=dialog.close)
        dialog.open()

    def _suggest_keys(self, prefix: str) -> list[str]:
        if self.project_id is None or not prefix.strip():
            return []
        result, ok = self._call(self.service.suggest_keys, self.project_id, prefix)
        return result or [] if ok else []

    def _suggest_units(self, metric: str, prefix: str) -> list[str]:
        if self.project_id is None or not metric.strip():
            return []
        result, ok = self._call(self.service.suggest_units, self.project_id, metric, prefix)
        return result or [] if ok else []

    def _clear_filter_values(self) -> None:
        self.search_input.value = ""
        self.status_select.value = []
        self.param_key.value = ""
        self.param_min.value = ""
        self.param_max.value = ""
        self.result_key.value = ""
        self._refresh_unit_options("")
        self.result_unit.value = UNIT_UNSET
        self.result_min.value = ""
        self.result_max.value = ""
        self._update_unit_hint()

    def _clear_filters(self) -> None:
        self._clear_filter_values()
        self.matches = []
        self._run_search()

    def _refresh_unit_options(self, key: str) -> None:
        options = [UNIT_UNSET, UNIT_NONE]
        if self.project_id is not None and key:
            options.extend(self._suggest_units(key, ""))
        options = list(dict.fromkeys(options))
        self.result_unit.options = options
        if self.result_unit.value not in options:
            self.result_unit.value = UNIT_UNSET
        self.result_unit.update()

    def _result_unit_pending(self) -> bool:
        return bool(self.result_key.value.strip()) and self.result_unit.value == UNIT_UNSET

    def _update_unit_hint(self) -> None:
        self.unit_hint.text = "Select a unit" if self._result_unit_pending() else ""

    def _on_result_key_change(self) -> None:
        key = self.result_key.value.strip()
        self._refresh_unit_options(key)
        self._on_search_change()

    def _build_query(self) -> SearchQuery:
        statuses = {NodeStatus(value) for value in (self.status_select.value or [])}
        parameter_ranges: dict[str, tuple[float | None, float | None]] = {}
        if self.param_key.value.strip():
            parameter_ranges[self.param_key.value.strip()] = (
                _optional_float(self.param_min.value, "parameter minimum"),
                _optional_float(self.param_max.value, "parameter maximum"),
            )
        result_ranges: dict[str, tuple[float | None, float | None]] = {}
        result_units: dict[str, str | None] = {}
        if self.result_key.value.strip():
            key = self.result_key.value.strip()
            unit_value = self.result_unit.value
            if unit_value == UNIT_UNSET:
                raise InvalidInputError("select a unit for the result filter")
            result_ranges[key] = (
                _optional_float(self.result_min.value, "result minimum"),
                _optional_float(self.result_max.value, "result maximum"),
            )
            result_units[key] = None if unit_value == UNIT_NONE else str(unit_value)
        return SearchQuery(
            text=self.search_input.value,
            statuses=statuses,
            parameter_ranges=parameter_ranges,
            result_ranges=result_ranges,
            result_units=result_units,
        )

    def _on_search_change(self) -> None:
        self._run_search()

    def _run_search(self, refresh: bool = True) -> bool:
        if self.project_id is None:
            self._update_unit_hint()
            return False
        self._update_unit_hint()
        if self._result_unit_pending():
            self.matches = []
            self.match_label.text = "Matches: 0"
            if refresh and self.summary is not None:
                self._render_graph(self.summary)
                self._render_node_list(self.summary)
            return False
        query, ok = self._call(self._build_query)
        if not ok:
            return False
        result, ok = self._call(self.service.search, self.project_id, query)
        if not ok:
            return False
        self.matches = result or []
        self.match_label.text = f"Matches: {len(self.matches)}"
        if refresh and self.summary is not None:
            self._render_graph(self.summary)
            self._render_node_list(self.summary)
        return True

    def _node_options(self) -> dict[str, str]:
        if self.summary is None:
            return {}
        return {card.node_id: f"{card.node_id} · {card.title}" for card in self.summary.cards}

    def _require_project(self) -> bool:
        if self.project_id is not None:
            return True
        ui.notify("Select a project first.", type="info")
        return False

    def _open_project_dialog(self) -> None:
        with ui.dialog() as dialog, ui.card().classes("w-[480px] p-4"):
            ui.label("New project").classes("text-h6")
            project_id = ui.input("Project ID", placeholder="svm-lab").classes("w-full")
            name = ui.input("Name", placeholder="SVM laboratory").classes("w-full")
            with ui.row().classes("gap-2 justify-end w-full"):
                ui.button("Cancel", on_click=dialog.close)

                def create() -> None:
                    project, ok = self._call(self.service.create_project, project_id.value, name.value, _now())
                    if not ok:
                        return
                    dialog.close()
                    self.project_id = project.project_id
                    self.selected_id = None
                    self._refresh_project_options()
                    self._clear_filter_values()
                    self.refresh()

                ui.button("Create", icon="add", on_click=create)
        dialog.open()

    def _open_notes_dialog(self) -> None:
        if not self._require_project():
            return
        project, ok = self._call(self.service.open_project, self.project_id)
        if not ok:
            return
        with ui.dialog() as dialog, ui.card().classes("w-[720px] p-4"):
            ui.label(f"Project notes · {self.project_id}").classes("text-h6")
            notes = ui.textarea("Dataset and preprocessing", value=project.project_notes).classes("w-full h-64")

            def save() -> None:
                _, saved = self._call(self.service.set_project_notes, self.project_id, notes.value, _now())
                if not saved:
                    return
                dialog.close()
                self.refresh()

            with ui.row().classes("gap-2 justify-end w-full"):
                ui.button("Cancel", on_click=dialog.close)
                ui.button("Save notes", icon="save", on_click=save)
        dialog.open()

    def _open_new_node_dialog(self) -> None:
        if not self._require_project():
            return
        with ui.dialog() as dialog, ui.card().classes("w-[820px] p-4"):
            ui.label("New experiment").classes("text-h6")
            title = ui.input("Title").classes("w-full")
            editor = MapEditor(ui.column().classes("w-full"), self._suggest_keys)
            notes = ui.textarea("Experiment notes").classes("w-full h-32")

            def create() -> None:
                entries, _ = editor.values()
                receipt, ok = self._call(
                    self.service.create_node,
                    self.project_id,
                    title.value,
                    entries,
                    notes.value,
                    _now(),
                )
                if not ok:
                    return
                _notify_warning(receipt)
                dialog.close()
                self.refresh()
                self.selected_id = receipt.node_id
                self._render_inspector()

            with ui.row().classes("gap-2 justify-end w-full"):
                ui.button("Cancel", on_click=dialog.close)
                ui.button("Create", icon="add", on_click=create)
        dialog.open()

    def _open_branch_dialog(self) -> None:
        if not self._require_project():
            return
        options = self._node_options()
        if not options:
            ui.notify("Create a source experiment before branching.", type="info")
            return
        with ui.dialog() as dialog, ui.card().classes("w-[860px] p-4"):
            ui.label("Branch experiment").classes("text-h6")
            source = ui.select(options, label="Source").classes("w-full")
            source_details = ui.label("").classes("text-caption text-grey-7")
            title = ui.input("Title").classes("w-full")
            editor = MapEditor(ui.column().classes("w-full"), self._suggest_keys)
            notes = ui.textarea("Experiment notes").classes("w-full h-24")
            parent_container = ui.column().classes("w-full")
            labels: dict[str, ui.Input] = {}

            def on_source_change() -> None:
                source_details.text = ""
                if source.value:
                    details, ok = self._call(self.service.inspect, self.project_id, source.value)
                    if ok:
                        source_details.text = "Copied settings: " + ", ".join(
                            f"{key}={value}" for key, value in details.node.parameters.items()
                        )
                self._build_branch_parents(options, source.value, parent_container, labels)

            source.on_value_change(on_source_change)
            on_source_change()

            def branch() -> None:
                overrides, _ = editor.values()
                additional = set(labels.keys())
                parent_ids = {source.value} | additional
                link_labels = {pid: field.value for pid, field in labels.items() if field.value.strip()}
                receipt, ok = self._call(
                    self.service.branch_node,
                    self.project_id,
                    source.value,
                    parent_ids,
                    link_labels,
                    title.value,
                    overrides,
                    notes.value,
                    _now(),
                )
                if not ok:
                    return
                _notify_warning(receipt)
                dialog.close()
                self.refresh()
                self.selected_id = receipt.node_id
                self._render_inspector()

            with ui.row().classes("gap-2 justify-end w-full"):
                ui.button("Cancel", on_click=dialog.close)
                ui.button("Branch", icon="account_tree", on_click=branch)
        dialog.open()

    def _build_branch_parents(
        self,
        options: dict[str, str],
        source_id: str | None,
        container: ui.Element,
        labels: dict[str, ui.Input],
    ) -> None:
        container.clear()
        labels.clear()
        choices = {key: value for key, value in options.items() if key != source_id}
        with container:
            label_box = ui.column().classes("w-full")

            def render_labels() -> None:
                label_box.clear()
                labels.clear()
                with label_box:
                    for pid in selected.value or []:
                        labels[pid] = ui.input(f"Label for {pid}").classes("w-full")

            selected = ui.select(choices, label="Additional parents", multiple=True, clearable=True, on_change=lambda e: render_labels())
            render_labels()

    def _open_link_dialog(self) -> None:
        if not self._require_project():
            return
        options = self._node_options()
        with ui.dialog() as dialog, ui.card().classes("w-[620px] p-4"):
            ui.label("Link experiments").classes("text-h6")
            direction = ui.label("Parent → child").classes("text-caption text-grey-7")
            parent = ui.select(options, label="Parent", on_change=lambda e: self._update_direction(direction, parent.value, child.value))
            child = ui.select(options, label="Child", on_change=lambda e: self._update_direction(direction, parent.value, child.value))
            label = ui.input("Reason (optional)").classes("w-full")

            def add() -> None:
                _, ok = self._call(
                    self.service.add_link,
                    self.project_id,
                    parent.value,
                    child.value,
                    label.value,
                    _now(),
                )
                if not ok:
                    return
                dialog.close()
                self.refresh()

            with ui.row().classes("gap-2 justify-end w-full"):
                ui.button("Cancel", on_click=dialog.close)
                ui.button("Link", icon="link", on_click=add)
        dialog.open()

    @staticmethod
    def _update_direction(label: ui.Label, parent: str | None, child: str | None) -> None:
        label.text = f"Direction: {parent or '—'} → {child or '—'}"

    def _open_label_dialog(self) -> None:
        if not self._require_project():
            return
        options = self._node_options()
        with ui.dialog() as dialog, ui.card().classes("w-[620px] p-4"):
            ui.label("Label a dashed link").classes("text-h6")
            parent = ui.select(options, label="Parent").classes("w-full")
            child = ui.select(options, label="Child").classes("w-full")
            label = ui.input("Reason").classes("w-full")

            def save() -> None:
                _, ok = self._call(
                    self.service.set_link_label,
                    self.project_id,
                    parent.value,
                    child.value,
                    label.value,
                    _now(),
                )
                if not ok:
                    return
                dialog.close()
                self.refresh()

            with ui.row().classes("gap-2 justify-end w-full"):
                ui.button("Cancel", on_click=dialog.close)
                ui.button("Save label", icon="label", on_click=save)
        dialog.open()

    def _open_unlink_dialog(self) -> None:
        if not self._require_project():
            return
        options = self._node_options()
        with ui.dialog() as dialog, ui.card().classes("w-[620px] p-4"):
            ui.label("Unlink experiments").classes("text-h6")
            parent = ui.select(options, label="Parent").classes("w-full")
            child = ui.select(options, label="Child").classes("w-full")

            def remove() -> None:
                _, ok = self._call(self.service.remove_link, self.project_id, parent.value, child.value, _now())
                if not ok:
                    return
                dialog.close()
                self.refresh()

            with ui.row().classes("gap-2 justify-end w-full"):
                ui.button("Cancel", on_click=dialog.close)
                ui.button("Unlink", icon="link_off", color="warning", on_click=remove)
        dialog.open()

    def _open_delete_dialog(self) -> None:
        if not self._require_project():
            return
        options = self._node_options()
        with ui.dialog() as dialog, ui.card().classes("w-[680px] p-4"):
            ui.label("Delete experiment").classes("text-h6")
            target = ui.select(options, label="Experiment").classes("w-full")
            preview = ui.label("Select an experiment and choose Preview.").classes("whitespace-pre-wrap text-body2")

            def show_preview() -> None:
                impact, ok = self._call(self.service.preview_delete, self.project_id, target.value)
                if not ok:
                    return
                preview.text = (
                    f"Target: {impact.target_id}\n"
                    f"Direct children: {', '.join(impact.children) or 'none'}\n"
                    f"Become main experiments: {', '.join(impact.promoted) or 'none'}\n"
                    f"Become roots: {', '.join(impact.new_roots) or 'none'}\n"
                    "Deletion cannot be undone in this release."
                )

            def remove() -> None:
                _, ok = self._call(self.service.delete_node, self.project_id, target.value, True, _now())
                if not ok:
                    return
                dialog.close()
                if self.selected_id == target.value:
                    self.selected_id = None
                self.refresh()

            with ui.row().classes("gap-2 justify-end w-full"):
                ui.button("Cancel", on_click=dialog.close)
                ui.button("Preview", icon="visibility", on_click=show_preview)
                ui.button("Delete", icon="delete", color="negative", on_click=remove)
        dialog.open()

    def _open_compare_dialog(self) -> None:
        if not self._require_project():
            return
        options = self._node_options()
        with ui.dialog() as dialog, ui.card().classes("w-[1100px] p-4"):
            ui.label("Compare experiments").classes("text-h6")
            baseline = ui.select(options, label="Baseline").classes("w-full")
            target_select = ui.select({}, label="Targets", multiple=True, clearable=True).classes("w-full")
            table_container = ui.column().classes("w-full overflow-auto")

            def selected_targets() -> list[str]:
                raw = target_select.value or []
                ordered: list[str] = []
                for value in raw:
                    node_id = str(value)
                    if node_id == baseline.value or node_id in ordered or node_id not in options:
                        continue
                    ordered.append(node_id)
                return ordered

            def sync_target_options() -> None:
                choices = {key: value for key, value in options.items() if key != baseline.value}
                current = [value for value in (target_select.value or []) if value in choices]
                target_select.options = choices
                target_select.value = current
                target_select.update()

            def render_table() -> None:
                table_container.clear()
                values = selected_targets()
                if not baseline.value or not values:
                    with table_container:
                        ui.label("Choose a baseline and at least one target.").classes("text-caption text-grey-7")
                    return
                table, ok = self._call(self.service.compare, self.project_id, baseline.value, values)
                if not ok:
                    return
                with table_container:
                    self._render_comparison(table)

            baseline.on_value_change(lambda e: (sync_target_options(), render_table()))
            target_select.on_value_change(lambda e: render_table())
            sync_target_options()
            render_table()
            with ui.row().classes("gap-2 justify-end w-full"):
                ui.button("Close", on_click=dialog.close)
        dialog.open()


def main() -> None:
    app = NotebookApp()
    app.build()
    ui.run(title="DAG Experiment Notebook", host="127.0.0.1", port=8080, reload=False, fastapi_docs=False)


if __name__ == "__main__":
    main()
