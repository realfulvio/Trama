"""Synchronized drawing-order objects pane for native and imported layouts in Classic Qt."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QObject, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QSplitter,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from analisi import linked_tables
from analisi.figure_export import MM
from analisi.i18n import tr, ui
from analisi.layout_arrangement import step_layered_status
from analisi.layout_panels import panel_rectangle
from analisi.legacy_zip_layout import ZIP_LAYOUT, positioned_arrangement, positioned_objects

from . import theme
from .flow import FlowLayout
from .layout_transfer import graph_origin_index
from .live_layout import _local_file
from .strings import qt


@dataclass(frozen=True)
class LayoutObjectEntry:
    """Normalized description of one object row shown in the Layout Objects tree."""

    slot: int | None
    kind: str
    label: str
    status: str
    tooltip: str
    locked: bool = False
    broken: bool = False
    broken_reason: str = ""
    assignable: bool = False
    origin_valid: bool = False
    table_id: str | None = None
    imported_key: tuple | None = None
    editable_text_index: int | None = None
    group_members: tuple[int, ...] = ()


def _slot_letter(slot):
    return chr(ord("A") + slot) if 0 <= slot < 26 else f"#{slot + 1}"


def _panel_rect_text(panels, slot):
    if panels is None or not (0 <= slot < len(panels)):
        return None
    left, top, right, bottom = panel_rectangle(panels[slot])
    return (left * MM, top * MM, right * MM, bottom * MM)


def _external_link_problem(project, window, link):
    view = project.linked_graph_views.get(link)
    if view is not None and view.error:
        return view.error
    path = Path(link.path)
    sessions = getattr(window, "sessions", None)
    if sessions is not None:
        session = sessions.find(path)
        if session is not None:
            try:
                graph_origin_index(session.project, link)
            except ValueError as error:
                return str(error)
            return ""
    if _local_file(path) and not path.exists():
        return qt("qt.layout_link_missing")
    return ""


def describe_native_layout_objects(window, project, layout, panels=None) -> tuple[list[LayoutObjectEntry], list[LayoutObjectEntry]]:
    """Build front-to-back object descriptors for a native ``Layout`` (tables above panels)."""
    table_entries: list[LayoutObjectEntry] = []
    if layout.tables:
        specs = project.layout_table_specs(layout)
        for spec in reversed(specs):
            record = spec.record
            origin = record.get("origin") or tr("linked_table.unknown_source")
            mode_text = qt("qt.layout_object_table_copy") if record.get("mode") == "copy" else qt("qt.layout_object_table_linked")
            broken = not spec.resolved.ok
            reason = (spec.resolved.detail or spec.resolved.state) if broken else ""
            status = qt("qt.layout_object_broken") if broken else mode_text
            tip_lines = [f"{qt('qt.layout_object_table')} · {origin}", status]
            if reason:
                tip_lines.append(reason)
            table_entries.append(
                LayoutObjectEntry(
                    slot=None,
                    kind="table",
                    label=f"{qt('qt.layout_object_table')} · {origin}",
                    status=status,
                    tooltip="\n".join(tip_lines),
                    broken=broken,
                    broken_reason=reason,
                    table_id=record["id"],
                )
            )

    arrangement = layout.arrangement
    count = len(layout.panels)
    by_reference = {run.reference: run for run in project.runs}
    group_of = {index: group for group in arrangement.groups for index in group}
    link_names = [Path(link.path).name for _, link in layout.graph_links]
    duplicate_link_names = {name for name in link_names if link_names.count(name) > 1}
    link_pairs = [(link.label or link.title, link.title) for _, link in layout.graph_links]
    duplicate_link_pairs = {pair for pair in link_pairs if link_pairs.count(pair) > 1}

    panel_entries: list[LayoutObjectEntry] = []
    for slot in reversed(arrangement.paint_order(count)):
        letter = _slot_letter(slot)
        is_locked = slot in arrangement.locked
        group_members = group_of.get(slot, ())
        rect_mm = _panel_rect_text(panels, slot)
        status_parts: list[str] = []
        broken = False
        broken_reason = ""
        assignable = False
        origin_valid = False
        tip_lines: list[str] = []

        if (link := layout.graph_link(slot)) is not None:
            kind = "linked_graph"
            title = link.label or link.title
            file_path = Path(link.path)
            source_short = (
                f"{file_path.parent.name}/{file_path.stem}"
                if file_path.name in duplicate_link_names and file_path.parent.name
                else file_path.stem
            )
            slot_tag = f" #{link.slot + 1}" if link.slot else ""
            if link.title != title and (title, link.title) not in duplicate_link_pairs:
                source_desc = f"{link.title}{slot_tag}"
            elif link.title != title:
                source_desc = f"{source_short} · {link.title}{slot_tag}"
            else:
                source_desc = f"{source_short}{slot_tag}"
            label = f"{letter} · {title} · {source_desc}"
            broken_reason = _external_link_problem(project, window, link)
            broken = bool(broken_reason)
            origin_valid = not broken
            if broken:
                status_parts.append(qt("qt.layout_object_broken"))
            tip_lines.extend([
                f"{letter} · {qt('qt.layout_object_graph_linked')}",
                title,
                f"{qt('qt.layout_source')}: {link.path} ({link.title} #{link.slot + 1})",
            ])
        elif (ref := layout.panels[slot]) is not None:
            kind = "local_graph"
            run = by_reference.get(ref)
            if run is None:
                title = f"{ref[0]} #{ref[1] + 1}"
                label = f"{letter} · {title}"
                broken = True
                broken_reason = qt("qt.layout_link_graph_unavailable")
                status_parts.append(qt("qt.layout_object_broken"))
                tip_lines.extend([f"{letter} · {qt('qt.layout_object_graph_local')}", title, broken_reason])
            else:
                title = run.name
                if run.label or run.title not in title:
                    label = f"{letter} · {title} · {run.title} #{run.slot + 1}"
                else:
                    label = f"{letter} · {title} #{run.slot + 1}"
                if run.calculation_error:
                    broken = True
                    broken_reason = run.calculation_error
                    status_parts.append(qt("qt.layout_object_broken"))
                elif run.result is None or run.result.figure is None:
                    status_parts.append(qt("qt.layout_object_missing_result"))
                origin_valid = True
                tip_lines.extend([
                    f"{letter} · {qt('qt.layout_object_graph_local')}",
                    title,
                    f"{qt('qt.layout_source')}: {run.title} #{run.slot + 1}",
                ])
        elif (pic := arrangement.picture(slot)) is not None:
            kind = "picture"
            if rect_mm is not None:
                w_mm, h_mm = rect_mm[2] - rect_mm[0], rect_mm[3] - rect_mm[1]
            else:
                w_mm, h_mm = pic[0] * MM, pic[1] * MM
            label = f"{letter} · {qt('qt.layout_object_picture')}"
            tip_lines.extend([f"{letter} · {qt('qt.layout_object_picture')}", f"{w_mm:.1f} × {h_mm:.1f} mm"])
        else:
            kind = "empty"
            assignable = True
            label = f"{letter} · {qt('qt.layout_empty_slot')}"
            status_parts.append(qt("qt.layout_object_empty_status"))
            tip_lines.extend([f"{letter} · {qt('qt.layout_object_empty')}", qt("qt.layout_object_empty_status")])

        if is_locked:
            status_parts.append(qt("qt.layout_object_locked"))
            tip_lines.append(qt("qt.layout_object_locked"))
        if broken_reason and broken_reason not in tip_lines:
            tip_lines.append(broken_reason)
        if rect_mm is not None:
            tip_lines.append(f"[{rect_mm[0]:.1f}, {rect_mm[1]:.1f}, {rect_mm[2]:.1f}, {rect_mm[3]:.1f}] mm")

        panel_entries.append(
            LayoutObjectEntry(
                slot=slot,
                kind=kind,
                label=label,
                status=" · ".join(status_parts),
                tooltip="\n".join(tip_lines),
                locked=is_locked,
                broken=broken,
                broken_reason=broken_reason,
                assignable=assignable,
                origin_valid=origin_valid,
                group_members=group_members,
            )
        )
    return table_entries, panel_entries


def describe_imported_layout_objects(project, run, panels=None) -> list[LayoutObjectEntry]:
    """Build front-to-back object descriptors for a positioned imported layout (``ZIP_LAYOUT``)."""
    zip_layout = run.options[ZIP_LAYOUT]
    arrangement = positioned_arrangement(zip_layout)
    keys = tuple(positioned_objects(zip_layout))
    group_of = {index: group for group in arrangement.groups for index in group}
    panel_graphs = project.layout_panel_graphs(run)
    entries: list[LayoutObjectEntry] = []

    for slot in reversed(arrangement.paint_order(len(keys))):
        key = keys[slot]
        is_locked = slot in arrangement.locked
        group_members = group_of.get(slot, ())
        rect_mm = _panel_rect_text(panels, slot)
        status_parts: list[str] = []
        assignable = False
        editable_text_index = None
        tip_lines: list[str] = []

        if key[0] is True:
            rec = zip_layout["panels"][key[1]]
            title = rec.get("title") or qt("qt.layout_object_picture")
            if "picture" in rec:
                kind = "picture"
                label = f"#{slot + 1} · {title} · {qt('qt.layout_object_picture')}"
                tip_lines.extend([f"#{slot + 1} · {qt('qt.layout_object_picture')}", title])
            else:
                kind = "linked_graph"
                graph_run = panel_graphs.get(str(key[1] + 1))
                source = graph_run.title if graph_run is not None else (rec.get("binding_panel") or "")
                suffix = f" · {source}" if source and source not in title else ""
                label = f"#{slot + 1} · {title}{suffix}"
                tip_lines.extend([f"#{slot + 1} · {qt('qt.layout_object_graph_linked')}", title])
                if source:
                    tip_lines.append(f"{qt('qt.layout_source')}: {source}")
        elif key[0] is False:
            kind = "empty"
            assignable = True
            label = f"#{slot + 1} · {qt('qt.imported_empty_panel')}"
            status_parts.append(qt("qt.layout_object_empty_status"))
            tip_lines.extend([f"#{slot + 1} · {qt('qt.layout_object_empty')}", qt("qt.layout_object_empty_status")])
        elif key[0] is None:
            kind = "connector"
            label = f"#{slot + 1} · {qt('qt.layout_object_connector')}"
            tip_lines.append(label)
        else:
            kind = "text"
            editable_text_index = key[1]
            rec = zip_layout["texts"][key[1]]
            full_text = " ".join(rec.get("text", "").split())
            snippet = full_text[:35] + "…" if len(full_text) > 36 else full_text
            label = f"#{slot + 1} · {qt('qt.layout_object_text')}" + (f" · «{snippet}»" if snippet else "")
            tip_lines.extend([f"#{slot + 1} · {qt('qt.layout_object_text')}", full_text or label])

        if is_locked:
            status_parts.append(qt("qt.layout_object_locked"))
            tip_lines.append(qt("qt.layout_object_locked"))
        if rect_mm is not None:
            tip_lines.append(f"[{rect_mm[0]:.1f}, {rect_mm[1]:.1f}, {rect_mm[2]:.1f}, {rect_mm[3]:.1f}] mm")

        entries.append(
            LayoutObjectEntry(
                slot=slot,
                kind=kind,
                label=label,
                status=" · ".join(status_parts),
                tooltip="\n".join(tip_lines),
                locked=is_locked,
                assignable=assignable,
                imported_key=key,
                editable_text_index=editable_text_index,
                group_members=group_members,
            )
        )
    return entries


def _icon_for_entry(entry: LayoutObjectEntry):
    if entry.kind == "local_graph":
        if entry.broken:
            return theme.icon("triangle-alert", "error")
        return theme.classic_icon("graph", "kind_graph")
    if entry.kind == "linked_graph":
        if entry.broken:
            return theme.icon("triangle-alert", "error")
        return theme.classic_icon("link", "kind_graph")
    if entry.kind == "picture":
        return theme.icon("copy", "text2")
    if entry.kind == "text":
        return theme.icon("type", "text2")
    if entry.kind == "table":
        if entry.broken:
            return theme.icon("triangle-alert", "error")
        return theme.icon("table-2", "kind_data")
    if entry.kind == "connector":
        return theme.icon("spline", "text2")
    return theme.icon("circle-dashed", "text3")


def _step_reason_text(reason_code: str) -> str:
    return {
        "selection": qt("qt.layout_object_reason_empty_selection"),
        "multi": qt("qt.layout_object_reason_step_multi"),
        "split_group": qt("qt.layout_object_reason_step_split"),
        "split_neighbor_group": qt("qt.layout_object_reason_step_split"),
        "at_front": qt("qt.layout_object_reason_at_front"),
        "at_back": qt("qt.layout_object_reason_at_back"),
    }.get(reason_code, "")


class LayoutObjectsPane(QFrame):
    """Resizable side pane listing layout objects from front to back with arrangement controls."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("layoutObjectsPane")
        self.setMinimumWidth(220)
        self.setMinimumHeight(140)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = QFrame()
        self.header.setObjectName("layoutObjectsHeader")
        header_row = QHBoxLayout(self.header)
        header_row.setContentsMargins(8, 4, 6, 4)
        header_row.setSpacing(6)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(0)
        self.title_label = QLabel(qt("qt.layout_objects"))
        self.title_label.setObjectName("sectionTitle")
        self.title_label.setTextFormat(Qt.TextFormat.PlainText)
        title_col.addWidget(self.title_label)

        self.order_hint = QLabel(qt("qt.layout_objects_order_hint"))
        self.order_hint.setObjectName("muted")
        self.order_hint.setTextFormat(Qt.TextFormat.PlainText)
        self.order_hint.setWordWrap(True)
        title_col.addWidget(self.order_hint)
        header_row.addLayout(title_col, 1)

        self.close_button = QToolButton()
        self.close_button.setObjectName("layoutObjectsCloseButton")
        self.close_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.close_button.setIcon(theme.icon("x"))
        self.close_button.setAccessibleName(qt("qt.layout_objects_close"))
        self.close_button.setToolTip(qt("qt.layout_objects_close"))
        header_row.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        root.addWidget(self.header)

        self.actions_bar = QFrame()
        self.actions_bar.setObjectName("layoutObjectsActions")
        actions_outer = QVBoxLayout(self.actions_bar)
        actions_outer.setContentsMargins(6, 5, 6, 5)
        actions_outer.setSpacing(4)
        self.actions_flow = FlowLayout(spacing=4)
        actions_outer.addLayout(self.actions_flow)
        root.addWidget(self.actions_bar)

        self.buttons: dict[str, QToolButton] = {}
        specs = (
            ("front", qt("qt.layout_objects_front_short"), qt("qt.layout_front"), None),
            ("forward", qt("qt.layout_objects_forward_short"), qt("qt.layout_forward"), "chevron-up"),
            ("backward", qt("qt.layout_objects_backward_short"), qt("qt.layout_backward"), "chevron-down"),
            ("back", qt("qt.layout_objects_back_short"), qt("qt.layout_back"), None),
            ("group", tr("shape.objects.group"), tr("shape.objects.group"), None),
            ("ungroup", tr("shape.objects.ungroup"), tr("shape.objects.ungroup"), None),
            ("lock", qt("qt.layout_objects_lock_short"), qt("qt.layout_lock"), None),
            ("unlock", qt("qt.layout_objects_unlock_short"), qt("qt.layout_unlock"), None),
            ("origin", qt("qt.layout_go_origin_short"), qt("qt.layout_go_origin"), "move-up-right"),
        )
        for key, label, accessible, icon_name in specs:
            button = QToolButton()
            button.setObjectName("layoutObjAction")
            button.setProperty("objCommand", key)
            button.setText(label)
            button.setAccessibleName(accessible)
            button.setToolTip(accessible)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            if icon_name is not None:
                button.setIcon(theme.icon(icon_name))
                button.setIconSize(theme.icon_size(14))
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            else:
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            self.actions_flow.addWidget(button)
            self.buttons[key] = button

        self.info_banner = QLabel()
        self.info_banner.setObjectName("infoBanner")
        self.info_banner.setTextFormat(Qt.TextFormat.PlainText)
        self.info_banner.setWordWrap(True)
        self.info_banner.hide()
        root.addWidget(self.info_banner)

        self.tree = QTreeWidget()
        self.tree.setObjectName("layoutObjectsTree")
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels([qt("qt.layout_objects_col_object"), qt("qt.layout_objects_col_status")])
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setRootIsDecorated(True)
        self.tree.setIndentation(12)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.tree.setUniformRowHeights(True)
        self.tree.setIconSize(theme.icon_size(16))
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self.tree, 1)


class LayoutObjectsDockController(QObject):
    """Coordinates bidirectional sync between a layout canvas and its Layout Objects pane."""

    def __init__(self, window, page, splitter: QSplitter, *, layout_index=None, imported_run=None):
        super().__init__(page)
        self.window = window
        self.page = page
        self.splitter = splitter
        self.layout_index = layout_index
        self.imported_run = imported_run
        self.project = window.project

        self.is_open = False
        self._released = False
        self._syncing = False
        self._initial_sized = False
        self._structure_signature = None
        self._entries_by_slot: dict[int, LayoutObjectEntry] = {}
        self._table_entries: dict[str, LayoutObjectEntry] = {}
        self._last_selected_slots: set[int] = set()
        self._readonly_selected_slots: set[int] = set()
        self._selected_table_id: str | None = None
        self._read_only_reason = ""
        self._explicit_notice = ""

        self.pane = LayoutObjectsPane()
        self.tree = self.pane.tree
        self.pane.hide()
        self.splitter.setObjectName("layoutObjectsSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(4)
        self.splitter.addWidget(self.pane)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)

        self.pane.close_button.clicked.connect(self.close_panel)
        self.pane.buttons["front"].clicked.connect(lambda: self._run_arrange("front"))
        self.pane.buttons["forward"].clicked.connect(lambda: self._run_arrange("forward"))
        self.pane.buttons["backward"].clicked.connect(lambda: self._run_arrange("backward"))
        self.pane.buttons["back"].clicked.connect(lambda: self._run_arrange("back"))
        self.pane.buttons["group"].clicked.connect(lambda: self._run_arrange("group"))
        self.pane.buttons["ungroup"].clicked.connect(lambda: self._run_arrange("ungroup"))
        self.pane.buttons["lock"].clicked.connect(lambda: self._run_arrange("lock"))
        self.pane.buttons["unlock"].clicked.connect(lambda: self._run_arrange("unlock"))
        self.pane.buttons["origin"].clicked.connect(self._go_origin)

        self.tree.itemSelectionChanged.connect(self._on_tree_selection_changed)
        self.tree.itemExpanded.connect(lambda item: self._on_group_toggled(item, True))
        self.tree.itemCollapsed.connect(lambda item: self._on_group_toggled(item, False))
        self.tree.itemActivated.connect(self._on_item_activated)
        self.tree.customContextMenuRequested.connect(self._on_context_menu)

        self._theme_connected = True
        theme.SIGNALS.changed.connect(self._on_theme_changed)

    def _sheet_key(self):
        if self.layout_index is not None:
            return ("layout", self.layout_index)
        if self.imported_run is not None:
            return ("saved-layout", self.imported_run.uid)
        return None

    def _session(self):
        sessions = getattr(self.window, "sessions", None)
        return sessions.active if sessions is not None else None

    def _sheet_state(self, *, create=False):
        session = self._session()
        key = self._sheet_key()
        if session is None or key is None:
            return None
        if create:
            return session.layout_objects_states.setdefault(key, {})
        return session.layout_objects_states.get(key)

    def _expanded_groups(self):
        state = self._sheet_state(create=False)
        return state.get("expanded", set()) if state else set()

    def _controller(self):
        if self.layout_index is not None:
            return getattr(self.page, "layout_selection", None)
        return getattr(self.page, "positioned_selection", None)

    def _is_sheet_frozen(self):
        if self.layout_index is not None:
            return self.project.sheet_locked(("layout", self.layout_index))
        if self.imported_run is not None:
            for index, run in enumerate(self.project.runs):
                if run is self.imported_run:
                    return self.project.sheet_locked(("saved-layout", index))
        return False

    def _arrangement_and_count(self):
        if self.layout_index is not None:
            layout = self.project.layouts[self.layout_index]
            return layout.arrangement, len(layout.panels)
        if self.imported_run is not None and ZIP_LAYOUT in self.imported_run.options:
            zip_layout = self.imported_run.options[ZIP_LAYOUT]
            keys = tuple(positioned_objects(zip_layout))
            return positioned_arrangement(zip_layout), len(keys)
        return None, 0

    def restore_session(self, *, restore_selection=False):
        session = self._session()
        if session is None:
            return
        if session.layout_objects_open:
            self.open_panel(True, focus=False, restoring=restore_selection)
        elif restore_selection:
            state = self._sheet_state(create=False)
            saved = state.get("selected", ()) if state else ()
            _, count = self._arrangement_and_count()
            valid = tuple(slot for slot in saved if 0 <= slot < count)
            controller = self._controller()
            if valid and controller is not None:
                controller.select(valid)

    def clear_saved_selection(self):
        state = self._sheet_state(create=False)
        if state is not None:
            state.pop("selected", None)

    def save_session_selection(self):
        controller = self._controller()
        selected = tuple(sorted(controller.selected)) if controller is not None else tuple(sorted(self._readonly_selected_slots))
        state = self._sheet_state(create=bool(selected or self._expanded_groups()))
        if state is None:
            return
        if selected:
            state["selected"] = selected
        else:
            state.pop("selected", None)

    def open_panel(self, value: bool, *, focus=False, restoring=False):
        if self._released:
            return
        session = self._session()
        value = bool(value)
        if value:
            saved_to_restore = ()
            if restoring:
                state = self._sheet_state(create=False)
                if state:
                    saved_to_restore = tuple(state.get("selected", ()))
            self.is_open = True
            if session is not None:
                session.layout_objects_open = True
            self.pane.show()
            self._apply_initial_splitter_size()
            self.refresh(force=True)
            if saved_to_restore:
                _, count = self._arrangement_and_count()
                valid = tuple(slot for slot in saved_to_restore if 0 <= slot < count)
                controller = self._controller()
                if valid and controller is not None and set(valid) != controller.selected:
                    controller.select(valid)
            self.sync_selection_from_controller()
            if focus:
                self.tree.setFocus()
        else:
            self.is_open = False
            if session is not None:
                session.layout_objects_open = False
            self._explicit_notice = ""
            self.pane.hide()
            if focus:
                controller = self._controller()
                if controller is not None:
                    controller.canvas.setFocus()
        self.window.update_actions()

    def close_panel(self):
        self.open_panel(False, focus=True)

    def _apply_initial_splitter_size(self):
        if self._initial_sized or self.splitter is None:
            return
        available = self.splitter.width()
        if available <= 0:
            QTimer.singleShot(0, self, self._apply_initial_splitter_size)
            return
        self._initial_sized = True
        handle = max(0, self.splitter.handleWidth())
        pane_w = min(310, max(230, round(available * 0.32)))
        left_w = max(200, available - pane_w - handle)
        if left_w + pane_w + handle > available:
            pane_w = max(220, available - left_w - handle)
        self.splitter.setSizes([left_w, pane_w])

    def _on_theme_changed(self):
        if self._released:
            return
        self.pane.close_button.setIcon(theme.icon("x"))
        self.pane.buttons["forward"].setIcon(theme.icon("chevron-up"))
        self.pane.buttons["backward"].setIcon(theme.icon("chevron-down"))
        self.pane.buttons["origin"].setIcon(theme.icon("move-up-right"))
        if self.is_open:
            self.refresh(force=True)

    def _on_group_toggled(self, item, expanded):
        if self._syncing or self._released:
            return
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data or data[0] != "group":
            return
        state = self._sheet_state(create=True)
        if state is not None:
            groups = state.setdefault("expanded", set())
            sig = frozenset(data[1])
            if expanded:
                groups.add(sig)
            else:
                groups.discard(sig)
        self.sync_selection_from_controller()

    def refresh(self, *, force=False):
        if self._released or not self.is_open:
            return
        controller = self._controller()
        panels = controller.panels if controller is not None else None
        self._read_only_reason = ""
        table_entries: list[LayoutObjectEntry] = []
        panel_entries: list[LayoutObjectEntry] = []

        if self.layout_index is not None:
            if not (0 <= self.layout_index < len(self.project.layouts)):
                return
            layout = self.project.layouts[self.layout_index]
            table_entries, panel_entries = describe_native_layout_objects(self.window, self.project, layout, panels)
            if self._is_sheet_frozen():
                self._read_only_reason = qt("qt.sheet_frozen_notice")
        elif self.imported_run is not None:
            if ZIP_LAYOUT in self.imported_run.options:
                panel_entries = describe_imported_layout_objects(self.project, self.imported_run, panels)
                if self._is_sheet_frozen():
                    self._read_only_reason = qt("qt.sheet_frozen_notice")
            else:
                self._read_only_reason = qt("qt.layout_object_reason_legacy_readonly")

        signature = (
            tuple((e.slot, e.kind, e.label, e.status, e.tooltip, e.locked, e.broken, e.group_members, e.table_id)
                  for e in (*table_entries, *panel_entries)),
            self._read_only_reason,
        )
        if not force and signature == self._structure_signature:
            self.sync_selection_from_controller()
            return
        self._structure_signature = signature
        self._rebuild_tree(table_entries, panel_entries)
        self.sync_selection_from_controller()

    def _make_item(self, entry: LayoutObjectEntry) -> QTreeWidgetItem:
        item = QTreeWidgetItem([entry.label, entry.status])
        item.setIcon(0, _icon_for_entry(entry))
        item.setToolTip(0, entry.tooltip)
        item.setToolTip(1, entry.tooltip)
        item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if entry.broken:
            item.setForeground(0, theme.color("error"))
            item.setForeground(1, theme.color("error"))
        elif entry.locked:
            font = QFont(item.font(0))
            font.setItalic(True)
            item.setFont(0, font)
            item.setForeground(1, theme.color("text2"))
        elif entry.assignable:
            item.setForeground(1, theme.color("text2"))
        if entry.kind == "table":
            item.setData(0, Qt.ItemDataRole.UserRole, ("table", entry.table_id))
        else:
            item.setData(0, Qt.ItemDataRole.UserRole, ("panel", entry.slot))
        return item

    def _rebuild_tree(self, table_entries: list[LayoutObjectEntry], panel_entries: list[LayoutObjectEntry]):
        self._entries_by_slot = {entry.slot: entry for entry in panel_entries if entry.slot is not None}
        self._table_entries = {entry.table_id: entry for entry in table_entries if entry.table_id is not None}
        expanded = self._expanded_groups()

        self._syncing = True
        self.tree.setUpdatesEnabled(False)
        blocker = QSignalBlocker(self.tree)
        try:
            self.tree.clear()
            for entry in table_entries:
                self.tree.addTopLevelItem(self._make_item(entry))

            by_group: dict[tuple[int, ...], list[LayoutObjectEntry]] = {}
            for entry in panel_entries:
                if entry.group_members:
                    by_group.setdefault(entry.group_members, []).append(entry)

            emitted_groups: set[tuple[int, ...]] = set()
            for entry in panel_entries:
                group = entry.group_members
                if not group:
                    self.tree.addTopLevelItem(self._make_item(entry))
                    continue
                if group in emitted_groups:
                    continue
                emitted_groups.add(group)
                members = by_group[group]
                locked_count = sum(1 for member in members if member.locked)
                group_status = qt("qt.layout_object_locked") if locked_count == len(members) else (
                    f"{locked_count}/{len(members)} {qt('qt.layout_object_locked').lower()}" if locked_count else ""
                )
                group_label = qt("qt.layout_objects_group_count", count=len(members))
                group_item = QTreeWidgetItem([group_label, group_status])
                group_item.setIcon(0, theme.icon("rows-3", "accent"))
                group_item.setData(0, Qt.ItemDataRole.UserRole, ("group", group))
                group_item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                tip = "\n".join([group_label, *(member.label for member in members)])
                group_item.setToolTip(0, tip)
                group_item.setToolTip(1, tip)
                if locked_count == len(members):
                    font = QFont(group_item.font(0))
                    font.setItalic(True)
                    group_item.setFont(0, font)
                    group_item.setForeground(1, theme.color("text2"))
                self.tree.addTopLevelItem(group_item)
                for member in members:
                    group_item.addChild(self._make_item(member))
                group_item.setExpanded(frozenset(group) in expanded)
        finally:
            del blocker
            self.tree.setUpdatesEnabled(True)
            self._syncing = False

    def visible_panel_slots(self) -> list[int]:
        """Return visible panel indices from front to back, omitting group headers while keeping member order."""
        slots: list[int] = []
        for index in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(index)
            data = top.data(0, Qt.ItemDataRole.UserRole)
            if not data:
                continue
            if data[0] == "panel":
                slots.append(data[1])
            elif data[0] == "group":
                for child_index in range(top.childCount()):
                    child = top.child(child_index)
                    child_data = child.data(0, Qt.ItemDataRole.UserRole)
                    if child_data and child_data[0] == "panel":
                        slots.append(child_data[1])
        return slots

    def row_for_slot(self, slot: int) -> QTreeWidgetItem | None:
        for index in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(index)
            data = top.data(0, Qt.ItemDataRole.UserRole)
            if data == ("panel", slot):
                return top
            if data and data[0] == "group":
                for child_index in range(top.childCount()):
                    child = top.child(child_index)
                    if child.data(0, Qt.ItemDataRole.UserRole) == ("panel", slot):
                        return child
        return None

    def group_items(self) -> list[QTreeWidgetItem]:
        items: list[QTreeWidgetItem] = []
        for index in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(index)
            data = top.data(0, Qt.ItemDataRole.UserRole)
            if data and data[0] == "group":
                items.append(top)
        return items

    def _selected_slots(self) -> set[int]:
        controller = self._controller()
        if controller is not None:
            return set(controller.selected)
        return set(self._readonly_selected_slots)

    def sync_selection_from_controller(self):
        if self._released or not self.is_open:
            return
        controller = self._controller()
        if controller is not None:
            selected = set(controller.selected)
            if selected:
                self._selected_table_id = None
        else:
            selected = set(self._readonly_selected_slots)
        self._last_selected_slots = set(selected)
        self.save_session_selection()

        self._syncing = True
        blocker = QSignalBlocker(self.tree)
        scroll_target = None
        try:
            self.tree.clearSelection()
            for index in range(self.tree.topLevelItemCount()):
                top = self.tree.topLevelItem(index)
                data = top.data(0, Qt.ItemDataRole.UserRole)
                if not data:
                    continue
                if data[0] == "table":
                    if data[1] == self._selected_table_id and not selected:
                        top.setSelected(True)
                        scroll_target = scroll_target or top
                elif data[0] == "panel":
                    if data[1] in selected:
                        top.setSelected(True)
                        scroll_target = scroll_target or top
                elif data[0] == "group":
                    group_set = set(data[1])
                    if group_set <= selected and not top.isExpanded():
                        top.setSelected(True)
                        scroll_target = scroll_target or top
                    for child_index in range(top.childCount()):
                        child = top.child(child_index)
                        child_data = child.data(0, Qt.ItemDataRole.UserRole)
                        if child_data and child_data[1] in selected:
                            child.setSelected(True)
                            if top.isExpanded():
                                scroll_target = scroll_target or child
            if scroll_target is not None:
                self.tree.setCurrentItem(scroll_target, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
                self.tree.scrollToItem(scroll_target, QAbstractItemView.ScrollHint.EnsureVisible)
        finally:
            del blocker
            self._syncing = False
        self._sync_controls()

    def _on_tree_selection_changed(self):
        if self._syncing or self._released or not self.is_open:
            return
        self._explicit_notice = ""
        selected_items = self.tree.selectedItems()
        raw_panels: set[int] = set()
        raw_groups: list[tuple[int, ...]] = []
        tables: list[str] = []
        for item in selected_items:
            data = item.data(0, Qt.ItemDataRole.UserRole)
            if not data:
                continue
            if data[0] == "panel":
                raw_panels.add(data[1])
            elif data[0] == "group":
                raw_groups.append(data[1])
            elif data[0] == "table":
                tables.append(data[1])

        if tables and not raw_panels and not raw_groups:
            self._selected_table_id = tables[0]
            controller = self._controller()
            if controller is not None and controller.selected:
                self._syncing = True
                try:
                    controller.select(())
                finally:
                    self._syncing = False
            if self.window.table_move.active and self.window.table_move.controller is not None:
                self.window.table_move.controller.selected = self._selected_table_id
                self.window.table_move.controller.canvas.draw_idle()
            self.sync_selection_from_controller()
            return

        if self.window.table_move.active and (raw_panels or raw_groups):
            self.window.table_move.start(False)
        self._selected_table_id = None
        arrangement, _ = self._arrangement_and_count()
        ctrl_held = bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier)
        single_click_on_member = len(selected_items) == 1 and len(raw_panels) == 1 and not ctrl_held
        dropped_groups: set[int] = set()
        if arrangement is not None and not single_click_on_member:
            explicit_groups = set(raw_groups)
            for group in arrangement.groups:
                if group in explicit_groups:
                    continue
                group_set = set(group)
                if group_set <= self._last_selected_slots and 0 < len(group_set & raw_panels) < len(group_set):
                    dropped_groups.update(group_set)
        target = (raw_panels | {slot for group in raw_groups for slot in group}) - dropped_groups

        controller = self._controller()
        if controller is not None:
            self._syncing = True
            try:
                controller.select(tuple(sorted(target)))
            finally:
                self._syncing = False
        else:
            expanded = set(target)
            if arrangement is not None:
                expanded = {index for obj in arrangement.objects(target) for index in obj}
            self._readonly_selected_slots = expanded
        self.sync_selection_from_controller()

    def _sync_controls(self):
        buttons = self.pane.buttons
        if self._read_only_reason:
            for key, button in buttons.items():
                button.setEnabled(False)
                button.setToolTip(self._read_only_reason)
            self.pane.info_banner.setText(self._read_only_reason)
            self.pane.info_banner.show()
            return

        if self._selected_table_id is not None and self._selected_table_id in self._table_entries:
            for button in buttons.values():
                button.setEnabled(False)
                button.setToolTip(qt("qt.layout_object_reason_table"))
            entry = self._table_entries[self._selected_table_id]
            message = qt("qt.layout_object_reason_table")
            if entry.broken_reason:
                message = f"{message}\n{qt('qt.layout_object_reason_broken', error=entry.broken_reason)}"
            self.pane.info_banner.setText(message)
            self.pane.info_banner.show()
            return

        controller = self._controller()
        arrangement, count = self._arrangement_and_count()
        selected = set(controller.selected) if controller is not None else set()
        objects = arrangement.objects(selected) if arrangement is not None else ()
        any_locked = bool(selected and arrangement is not None and selected.intersection(arrangement.locked))
        all_locked = bool(selected and arrangement is not None and selected.issubset(arrangement.locked))
        all_unlocked = bool(selected and not any_locked)

        has_sel = bool(objects)
        buttons["front"].setEnabled(self.window.actions["layout_front"].isEnabled())
        buttons["front"].setToolTip(
            qt("qt.layout_front") if has_sel else qt("qt.layout_object_reason_empty_selection")
        )
        buttons["back"].setEnabled(self.window.actions["layout_back"].isEnabled())
        buttons["back"].setToolTip(
            qt("qt.layout_back") if has_sel else qt("qt.layout_object_reason_empty_selection")
        )

        fwd_ok, fwd_reason = (
            step_layered_status(arrangement, selected, count, forward=True)
            if arrangement is not None and has_sel
            else (None, "selection")
        )
        bwd_ok, bwd_reason = (
            step_layered_status(arrangement, selected, count, forward=False)
            if arrangement is not None and has_sel
            else (None, "selection")
        )
        buttons["forward"].setEnabled(fwd_ok is not None)
        buttons["forward"].setToolTip(
            qt("qt.layout_forward") if fwd_ok is not None else _step_reason_text(fwd_reason)
        )
        buttons["backward"].setEnabled(bwd_ok is not None)
        buttons["backward"].setToolTip(
            qt("qt.layout_backward") if bwd_ok is not None else _step_reason_text(bwd_reason)
        )

        can_group = self.window.actions["layout_group"].isEnabled()
        buttons["group"].setEnabled(can_group)
        if can_group:
            buttons["group"].setToolTip(tr("shape.objects.group"))
        elif any_locked:
            buttons["group"].setToolTip(qt("qt.layout_object_reason_locked_group"))
        else:
            buttons["group"].setToolTip(qt("qt.layout_object_reason_need_two_group"))

        can_ungroup = self.window.actions["layout_ungroup"].isEnabled()
        buttons["ungroup"].setEnabled(can_ungroup)
        if can_ungroup:
            buttons["ungroup"].setToolTip(tr("shape.objects.ungroup"))
        elif any_locked and any(len(obj) > 1 for obj in objects):
            buttons["ungroup"].setToolTip(qt("qt.layout_object_reason_locked_group"))
        else:
            buttons["ungroup"].setToolTip(qt("qt.layout_object_reason_not_grouped"))

        can_lock = bool(has_sel and not all_locked)
        buttons["lock"].setEnabled(can_lock)
        buttons["lock"].setToolTip(
            qt("qt.layout_lock") if can_lock else (
                qt("qt.layout_object_reason_already_locked") if has_sel else qt("qt.layout_object_reason_empty_selection")
            )
        )
        can_unlock = bool(has_sel and any_locked)
        buttons["unlock"].setEnabled(can_unlock)
        buttons["unlock"].setToolTip(
            qt("qt.layout_unlock") if can_unlock else (
                qt("qt.layout_object_reason_not_locked") if has_sel else qt("qt.layout_object_reason_empty_selection")
            )
        )

        origin_enabled = False
        origin_reason = qt("qt.layout_object_reason_no_origin")
        single_entry = None
        if self.imported_run is not None:
            origin_reason = qt("qt.layout_object_reason_imported_origin")
        elif len(selected) == 1:
            slot = next(iter(selected))
            single_entry = self._entries_by_slot.get(slot)
            if single_entry is not None and single_entry.origin_valid:
                origin_enabled = self.window.actions["layout_go_origin"].isEnabled()
            elif single_entry is not None and single_entry.broken_reason:
                origin_reason = qt("qt.layout_object_reason_broken", error=single_entry.broken_reason)
        buttons["origin"].setEnabled(origin_enabled)
        buttons["origin"].setToolTip(qt("qt.layout_go_origin") if origin_enabled else origin_reason)

        banner_text = self._explicit_notice
        if not banner_text:
            broken_reasons = [
                self._entries_by_slot[slot].broken_reason
                for slot in sorted(selected)
                if slot in self._entries_by_slot and self._entries_by_slot[slot].broken_reason
            ]
            if broken_reasons:
                banner_text = qt("qt.layout_object_reason_broken", error=broken_reasons[0])
            elif has_sel and len(objects) == 1 and fwd_reason == "split_group":
                banner_text = qt("qt.layout_object_reason_step_split")
        if banner_text:
            self.pane.info_banner.setText(banner_text)
            self.pane.info_banner.show()
        else:
            self.pane.info_banner.hide()

    def _run_arrange(self, command: str):
        if self._released or self._read_only_reason:
            return
        if command == "lock" and not self.pane.buttons["lock"].isEnabled():
            return
        if command == "unlock" and not self.pane.buttons["unlock"].isEnabled():
            return
        self.window.arrange_layout_selection(command)

    def _go_origin(self):
        if self._released or not self.pane.buttons["origin"].isEnabled():
            return
        self.window.go_to_layout_origin()

    def _on_item_activated(self, item, _column):
        if self._released or self._read_only_reason:
            return
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return
        if data[0] == "table":
            if self.window.table_move.problem() is None:
                self.window.table_move.edit(data[1])
            return
        if data[0] != "panel":
            return
        slot = data[1]
        entry = self._entries_by_slot.get(slot)
        if entry is None:
            return
        controller = self._controller()
        if controller is None:
            return
        controller.select((slot,))
        if self.imported_run is not None:
            if entry.editable_text_index is not None and not controller.locked:
                self.window.edit_layout_text(entry.editable_text_index)
            elif entry.imported_key is not None and entry.imported_key[0] in (True, False) and not controller.locked:
                filled, sub = entry.imported_key
                self.window.place_imported_layout_graph(self.window.selected[1], sub, occupied=filled)
            return
        if slot in controller.arrangement.locked:
            return
        if entry.kind == "picture" and self.window.actions["layout_position"].isEnabled():
            self.window.edit_layout_geometry()
        else:
            self.window.place_layout_graph(slot)

    def build_context_menu(self) -> QMenu:
        """Build the context menu matching the current tree/canvas selection."""
        menu = QMenu(self.tree)

        if self._selected_table_id is not None and self._selected_table_id in self._table_entries:
            edit_act = menu.addAction(qt("qt.layout_object_edit_table"))
            edit_act.setEnabled(self.window.table_move.problem() is None)
            edit_act.triggered.connect(lambda: self.window.table_move.edit(self._selected_table_id))
            manage_act = menu.addAction(qt("qt.layout_object_manage_tables"))
            manage_act.triggered.connect(lambda: self.window.edit_linked_tables())
            return menu

        buttons = self.pane.buttons
        for key, label, cmd in (
            ("front", qt("qt.layout_front"), "front"),
            ("forward", qt("qt.layout_forward"), "forward"),
            ("backward", qt("qt.layout_backward"), "backward"),
            ("back", qt("qt.layout_back"), "back"),
        ):
            act = menu.addAction(label)
            act.setEnabled(buttons[key].isEnabled())
            act.triggered.connect(lambda _checked=False, name=cmd: self._run_arrange(name))
        menu.addSeparator()
        for key, label, cmd in (
            ("group", tr("shape.objects.group"), "group"),
            ("ungroup", tr("shape.objects.ungroup"), "ungroup"),
            ("lock", qt("qt.layout_lock"), "lock"),
            ("unlock", qt("qt.layout_unlock"), "unlock"),
        ):
            act = menu.addAction(label)
            act.setEnabled(buttons[key].isEnabled())
            act.triggered.connect(lambda _checked=False, name=cmd: self._run_arrange(name))
        menu.addSeparator()
        origin_act = menu.addAction(qt("qt.layout_go_origin"))
        origin_act.setEnabled(buttons["origin"].isEnabled())
        origin_act.triggered.connect(self._go_origin)

        controller = self._controller()
        if controller is not None and len(controller.selected) == 1:
            slot = next(iter(controller.selected))
            entry = self._entries_by_slot.get(slot)
            if self.imported_run is None and entry is not None:
                if entry.assignable:
                    place_act = menu.addAction(qt("qt.layout_place_graph"))
                    place_act.setEnabled(not controller.locked and not self._read_only_reason)
                    place_act.triggered.connect(lambda: self.window.place_layout_graph(slot))
                elif self.window.actions["replace_layout_graph"].isEnabled():
                    menu.addAction(self.window.actions["replace_layout_graph"])
            if self.window.actions["layout_position"].isEnabled():
                menu.addAction(self.window.actions["layout_position"])
            if self.imported_run is not None and self.window.actions["edit_layout_text"].isEnabled():
                menu.addAction(self.window.actions["edit_layout_text"])

        return menu

    def _on_context_menu(self, position):
        if self._released:
            return
        item = self.tree.itemAt(position)
        if item is not None and not item.isSelected():
            self.tree.setCurrentItem(item, 0, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        menu = self.build_context_menu()
        menu.exec(self.tree.viewport().mapToGlobal(position))
        menu.deleteLater()

    def release(self):
        if self._released:
            return
        self._released = True
        if self._theme_connected:
            try:
                theme.SIGNALS.changed.disconnect(self._on_theme_changed)
            except (RuntimeError, TypeError):
                pass
            self._theme_connected = False
