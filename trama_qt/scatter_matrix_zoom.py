"""Enlarged interactive single-panel scatter detail dialog with XY area selection for Correlation Matrix."""
from __future__ import annotations

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.backends.backend_qt import NavigationToolbar2QT
from PySide6.QtCore import QEvent, QItemSelectionModel, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
)

from analisi.scatter_matrix import (
    build_zoom_pair_figure,
    format_coefficient,
    scatter_text,
)
from analisi.scatter_selection import (
    MAX_PANEL_HIGHLIGHTS,
    ScatterSelectionState,
    apply_detail_selection_overlay,
    compute_area_selection,
    selection_text,
)

from . import theme
from .scatter_matrix_selection import (
    BoundsLineEdit,
    DetailSelectionInteractor,
    ScatterSelectionController,
    SelectedObservationsModel,
    format_bound_value,
    parse_bounds_inputs,
    theme_selection_colors,
)


def scatter_pair_entries(figure) -> list[tuple[int, int, str, str]]:
    """Return all canonical lower-triangle scatter pairs ``(row_idx, col_idx, y_name, x_name)``."""
    data = getattr(figure, "_trama_scatter_data", None)
    if not data:
        return []
    names = data["names"]
    return [
        (i, j, names[i], names[j])
        for i in range(1, len(names))
        for j in range(i)
    ]


class _DetailPlotToolbar(NavigationToolbar2QT):
    """Compact Matplotlib pan/zoom/home toolbar inside the scatter detail dialog."""

    toolitems = tuple(
        item for item in NavigationToolbar2QT.toolitems
        if item[3] in {"home", "back", "forward", "pan", "zoom"}
    )

    def __init__(self, canvas, parent=None):
        super().__init__(canvas, parent, coordinates=False)

    def reset_history(self) -> None:
        self.update()
        self.push_current()

    def release(self) -> None:
        for cid in ("_id_press", "_id_release", "_id_drag"):
            handle = getattr(self, cid, None)
            if handle is not None:
                self.canvas.mpl_disconnect(handle)
                setattr(self, cid, None)
        if getattr(self.canvas, "toolbar", None) is self:
            self.canvas.toolbar = None


class ScatterPanelDialog(QDialog):
    """Modal zoom and area-selection dialog for one scatter pair (zero recalculation)."""

    def __init__(
        self,
        parent,
        scatter_data: dict,
        row_idx: int,
        col_idx: int,
        *,
        shortcuts_callback=None,
        selection_controller: ScatterSelectionController | None = None,
        run=None,
        project=None,
    ):
        super().__init__(parent)
        self.scatter_data = scatter_data
        self._window = parent
        self._run = run
        self._project = project if project is not None else getattr(parent, "project", None)
        self._controller = selection_controller or ScatterSelectionController(parent)
        if self._run is None:
            self._run = type("_LocalRun", (), {"uid": "local-scatter-detail", "title": None, "source": None})()
        self._pairs = [
            (i, j, scatter_data["names"][i], scatter_data["names"][j])
            for i in range(1, len(scatter_data["names"]))
            for j in range(i)
        ]
        self._current_index = next(
            (idx for idx, pair in enumerate(self._pairs) if pair[0] == row_idx and pair[1] == col_idx),
            0,
        )
        self.info_meta: dict = {}
        self._preview_bounds: tuple[float, float, float, float] | None = None
        self._last_nav_message: str | None = None
        self._theme_connected = False

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        nav = QHBoxLayout()
        nav.setSpacing(6)
        nav.addWidget(QLabel(f"{scatter_text('zoom_pair_label')}:"))

        self.pair_combo = QComboBox()
        self.pair_combo.setObjectName("scatterZoomPairCombo")
        self.pair_combo.setAccessibleName(scatter_text("zoom_pair_label"))
        for r_i, c_j, y_name, x_name in self._pairs:
            self.pair_combo.addItem(f"{y_name} vs {x_name}", (r_i, c_j))
        nav.addWidget(self.pair_combo, 1)

        self.prev_button = QPushButton(scatter_text("zoom_prev"))
        self.prev_button.setAutoDefault(False)
        self.prev_button.clicked.connect(lambda: self._step(-1))
        nav.addWidget(self.prev_button)

        self.next_button = QPushButton(scatter_text("zoom_next"))
        self.next_button.setAutoDefault(False)
        self.next_button.clicked.connect(lambda: self._step(1))
        nav.addWidget(self.next_button)
        layout.addLayout(nav)

        self.summary_banner = QLabel()
        self.summary_banner.setObjectName("infoBanner")
        self.summary_banner.setWordWrap(True)
        layout.addWidget(self.summary_banner)

        content = QHBoxLayout()
        content.setSpacing(8)
        layout.addLayout(content, 1)

        left_col = QVBoxLayout()
        left_col.setSpacing(4)
        content.addLayout(left_col, 1)

        figure, first_pair = build_zoom_pair_figure(scatter_data, *self._active_pair())
        self.canvas = FigureCanvasQTAgg(figure)
        self.canvas.setMinimumSize(360, 240)
        self.canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.canvas.installEventFilter(self)

        tools_row = QHBoxLayout()
        tools_row.setSpacing(6)

        self.select_area_button = QPushButton(theme.icon("square", None, 16), selection_text("select_area"))
        self.select_area_button.setObjectName("scatterSelectAreaButton")
        self.select_area_button.setAccessibleName(selection_text("select_area"))
        self.select_area_button.setToolTip(selection_text("select_area_tip"))
        self.select_area_button.setCheckable(True)
        self.select_area_button.setChecked(False)
        self.select_area_button.setAutoDefault(False)
        tools_row.addWidget(self.select_area_button)

        self.plot_toolbar = _DetailPlotToolbar(self.canvas, self)
        self.plot_toolbar.setIconSize(theme.icon_size(18))
        self.plot_toolbar.setMovable(False)
        self.plot_toolbar.setFloatable(False)
        self.plot_toolbar.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        theme.plot_toolbar(self.plot_toolbar)
        tools_row.addWidget(self.plot_toolbar)
        tools_row.addStretch(1)

        self.clear_selection_button = QPushButton(theme.icon("x", None, 16), selection_text("clear_selection"))
        self.clear_selection_button.setObjectName("scatterClearSelectionButton")
        self.clear_selection_button.setAccessibleName(selection_text("clear_selection"))
        self.clear_selection_button.setAutoDefault(False)
        tools_row.addWidget(self.clear_selection_button)

        left_col.addLayout(tools_row)
        left_col.addWidget(self.canvas, 1)

        # Side panel keeps fixed width so canvas bbox never shifts when switching variable pairs.
        self.side_panel = QFrame()
        self.side_panel.setObjectName("card")
        self.side_panel.setFixedWidth(320)
        side_layout = QVBoxLayout(self.side_panel)
        side_layout.setContentsMargins(8, 8, 8, 8)
        side_layout.setSpacing(6)
        content.addWidget(self.side_panel)

        self.bounds_group = QGroupBox(selection_text("bounds_section"))
        bounds_grid = QGridLayout(self.bounds_group)
        bounds_grid.setContentsMargins(8, 8, 8, 8)
        bounds_grid.setHorizontalSpacing(6)
        bounds_grid.setVerticalSpacing(6)

        self.x_bounds_label = QLabel("X")
        self.x_bounds_label.setFixedWidth(74)
        self.y_bounds_label = QLabel("Y")
        self.y_bounds_label.setFixedWidth(74)

        self.xmin_edit = BoundsLineEdit(self.apply_bounds_from_inputs)
        self.xmin_edit.setObjectName("scatterBoundsXMin")
        self.xmin_edit.setPlaceholderText(selection_text("bounds_min_label"))
        self.xmax_edit = BoundsLineEdit(self.apply_bounds_from_inputs)
        self.xmax_edit.setObjectName("scatterBoundsXMax")
        self.xmax_edit.setPlaceholderText(selection_text("bounds_max_label"))

        self.ymin_edit = BoundsLineEdit(self.apply_bounds_from_inputs)
        self.ymin_edit.setObjectName("scatterBoundsYMin")
        self.ymin_edit.setPlaceholderText(selection_text("bounds_min_label"))
        self.ymax_edit = BoundsLineEdit(self.apply_bounds_from_inputs)
        self.ymax_edit.setObjectName("scatterBoundsYMax")
        self.ymax_edit.setPlaceholderText(selection_text("bounds_max_label"))

        self._bound_edits = {
            "xmin": self.xmin_edit,
            "xmax": self.xmax_edit,
            "ymin": self.ymin_edit,
            "ymax": self.ymax_edit,
        }
        for key, edit in self._bound_edits.items():
            edit.textEdited.connect(lambda _txt, k=key: self._clear_bound_error(k))

        bounds_grid.addWidget(self.x_bounds_label, 0, 0)
        bounds_grid.addWidget(self.xmin_edit, 0, 1)
        bounds_grid.addWidget(self.xmax_edit, 0, 2)
        bounds_grid.addWidget(self.y_bounds_label, 1, 0)
        bounds_grid.addWidget(self.ymin_edit, 1, 1)
        bounds_grid.addWidget(self.ymax_edit, 1, 2)

        self.apply_bounds_button = QPushButton(selection_text("apply_bounds"))
        self.apply_bounds_button.setObjectName("scatterApplyBoundsButton")
        self.apply_bounds_button.setAutoDefault(False)
        self.apply_bounds_button.clicked.connect(self.apply_bounds_from_inputs)
        bounds_grid.addWidget(self.apply_bounds_button, 2, 1, 1, 2)

        self.bounds_error_label = QLabel()
        self.bounds_error_label.setObjectName("errorText")
        self.bounds_error_label.setWordWrap(True)
        self.bounds_error_label.hide()
        bounds_grid.addWidget(self.bounds_error_label, 3, 0, 1, 3)

        side_layout.addWidget(self.bounds_group)

        self.selection_count_label = QLabel(selection_text("selection_none"))
        self.selection_count_label.setObjectName("sectionTitle")
        self.selection_count_label.setWordWrap(True)
        side_layout.addWidget(self.selection_count_label)

        self.selection_origin_label = QLabel()
        self.selection_origin_label.setObjectName("muted")
        self.selection_origin_label.setWordWrap(True)
        self.selection_origin_label.hide()
        side_layout.addWidget(self.selection_origin_label)

        self.selection_notice_banner = QLabel()
        self.selection_notice_banner.setObjectName("infoBanner")
        self.selection_notice_banner.setWordWrap(True)
        self.selection_notice_banner.hide()
        side_layout.addWidget(self.selection_notice_banner)

        self.selection_model = SelectedObservationsModel(self)
        self.selection_table = QTableView()
        self.selection_table.setObjectName("scatterSelectionTable")
        self.selection_table.setAccessibleName(selection_text("selection_count_many", count=0))
        self.selection_table.setModel(self.selection_model)
        self.selection_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.selection_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.selection_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.selection_table.setTabKeyNavigation(False)
        self.selection_table.setAlternatingRowColors(False)
        self.selection_table.verticalHeader().setVisible(False)
        header = self.selection_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.selection_table.installEventFilter(self)
        side_layout.addWidget(self.selection_table, 1)

        self.go_to_sheet_button = QPushButton(theme.icon("table", None, 16), selection_text("go_to_sheet"))
        self.go_to_sheet_button.setObjectName("scatterGoToSheetButton")
        self.go_to_sheet_button.setAccessibleName(selection_text("go_to_sheet"))
        self.go_to_sheet_button.setAutoDefault(False)
        self.go_to_sheet_button.clicked.connect(self.go_to_selected_row)
        side_layout.addWidget(self.go_to_sheet_button)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.close_button = buttons.button(QDialogButtonBox.StandardButton.Close)
        self.close_button.setText(scatter_text("zoom_close"))
        self.close_button.setDefault(True)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

        if shortcuts_callback is not None:
            QShortcut(QKeySequence("F1"), self, activated=shortcuts_callback)

        self._interactor = DetailSelectionInteractor(
            self.canvas,
            is_mode_active=self.select_area_button.isChecked,
            on_preview=self._on_drag_preview,
            on_commit=self._on_drag_commit,
            on_cancel=self._on_drag_cancel,
        )

        self.select_area_button.toggled.connect(self._on_select_mode_toggled)
        self.clear_selection_button.clicked.connect(self.clear_selection)
        for action_key in ("pan", "zoom"):
            action = self.plot_toolbar._actions.get(action_key)
            if action is not None:
                action.toggled.connect(self._on_toolbar_mode_toggled)

        if self.selection_table.selectionModel() is not None:
            self.selection_table.selectionModel().selectionChanged.connect(self._sync_selection_buttons)
        self.selection_table.doubleClicked.connect(lambda _idx: self.go_to_selected_row())

        theme.SIGNALS.changed.connect(self._on_theme_changed)
        self._theme_connected = True

        self.pair_combo.currentIndexChanged.connect(self._combo_changed)
        self._show_pair_info(first_pair)
        self._sync_selection_view(update_inputs=True, redraw=False)
        self.plot_toolbar.reset_history()
        theme.fit_dialog(self, 960, 640)
        self.close_button.setFocus()

    def _active_pair(self) -> tuple[int, int]:
        if not self._pairs:
            return 1, 0
        pair = self._pairs[self._current_index]
        return pair[0], pair[1]

    def _current_selection(self) -> ScatterSelectionState | None:
        return self._controller.get_selection(self._project, self._run)

    def _on_theme_changed(self) -> None:
        self._sync_selection_view(update_inputs=False, redraw=True)

    def _on_select_mode_toggled(self, checked: bool) -> None:
        if checked:
            for action_key, method_name in (("pan", "pan"), ("zoom", "zoom")):
                action = self.plot_toolbar._actions.get(action_key)
                if action is not None and action.isChecked():
                    getattr(self.plot_toolbar, method_name)()
            self.canvas.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self._interactor.cancel_drag()
            if not self.plot_toolbar.mode:
                self.canvas.unsetCursor()
        self._update_notice_banner()

    def _on_toolbar_mode_toggled(self, checked: bool) -> None:
        if checked and self.select_area_button.isChecked():
            self.select_area_button.setChecked(False)

    def _on_drag_preview(self, bounds: tuple[float, float, float, float]) -> None:
        self._preview_bounds = bounds
        self._redraw_detail_overlay(redraw=True)

    def _on_drag_cancel(self) -> None:
        if self._preview_bounds is not None:
            self._preview_bounds = None
            self._redraw_detail_overlay(redraw=True)

    def _on_drag_commit(self, bounds: tuple[float, float, float, float]) -> None:
        self._preview_bounds = None
        self._apply_bounds(*bounds, populate_inputs=True)

    def _clear_bound_error(self, _key: str | None = None) -> None:
        self.bounds_error_label.hide()
        self.bounds_error_label.clear()
        for edit in self._bound_edits.values():
            edit.setAccessibleDescription("")

    def _show_bound_error(self, field_key: str, message: str) -> None:
        self.bounds_error_label.setText(message)
        self.bounds_error_label.show()
        edit = self._bound_edits.get(field_key)
        if edit is not None:
            edit.setAccessibleDescription(message)
            edit.setFocus()
            edit.selectAll()

    def apply_bounds_from_inputs(self) -> bool:
        """Validate the four numeric bound inputs and apply inclusive XY selection."""
        row_idx, col_idx = self._active_pair()
        names = self.scatter_data["names"]
        x_name, y_name = str(names[col_idx]), str(names[row_idx])
        bounds, err_key, err_msg = parse_bounds_inputs(
            self.xmin_edit.text(),
            self.xmax_edit.text(),
            self.ymin_edit.text(),
            self.ymax_edit.text(),
            x_name,
            y_name,
        )
        if bounds is None:
            assert err_key is not None and err_msg is not None
            self._show_bound_error(err_key, err_msg)
            return False
        self._clear_bound_error()
        self._apply_bounds(*bounds, populate_inputs=False)
        return True

    def _apply_bounds(self, xmin: float, xmax: float, ymin: float, ymax: float, *, populate_inputs: bool) -> None:
        row_idx, col_idx = self._active_pair()
        selection = compute_area_selection(self.scatter_data, row_idx, col_idx, xmin, xmax, ymin, ymax)
        self._last_nav_message = None
        self._controller.set_selection(self._project, self._run, selection)
        if populate_inputs:
            self._set_bounds_inputs(selection.bounds)
        self._sync_selection_view(update_inputs=False, redraw=True, select_first=True)

    def clear_selection(self) -> None:
        """Clear the active session selection without closing the dialog."""
        self._interactor.cancel_drag()
        self._preview_bounds = None
        self._last_nav_message = None
        self._clear_bound_error()
        self._controller.clear_selection(self._project, self._run)
        self._clear_bounds_inputs()
        self._sync_selection_view(update_inputs=False, redraw=True)

    def _set_bounds_inputs(self, bounds: tuple[float, float, float, float]) -> None:
        for key, value in zip(("xmin", "xmax", "ymin", "ymax"), bounds, strict=True):
            self._bound_edits[key].setText(format_bound_value(value))

    def _clear_bounds_inputs(self) -> None:
        for edit in self._bound_edits.values():
            edit.clear()

    def _redraw_detail_overlay(self, *, redraw: bool = True) -> tuple[int, bool]:
        row_idx, col_idx = self._active_pair()
        edge, fill = theme_selection_colors()
        total, truncated = apply_detail_selection_overlay(
            self.canvas.figure,
            self.scatter_data,
            self._current_selection(),
            row_idx,
            col_idx,
            accent_edge=edge,
            accent_fill=fill,
            preview_bounds=self._preview_bounds,
        )
        if redraw:
            self.canvas.draw_idle()
        return total, truncated

    def _sync_selection_view(
        self,
        *,
        update_inputs: bool,
        redraw: bool,
        select_first: bool = False,
    ) -> None:
        row_idx, col_idx = self._active_pair()
        selection = self._current_selection()
        prev_row = None
        if not select_first and self.selection_table.selectionModel() is not None:
            cur = self.selection_table.selectionModel().currentIndex()
            if cur.isValid():
                prev_row = cur.row()
        if update_inputs:
            self._clear_bound_error()
            if selection is not None and selection.origin_pair == (row_idx, col_idx):
                self._set_bounds_inputs(selection.bounds)
            else:
                self._clear_bounds_inputs()

        _, dataset = self._controller.resolve_source_dataset(self._project, self._run, self.scatter_data)
        self.selection_model.bind(self.scatter_data, selection, row_idx, col_idx, dataset=dataset)
        if self.selection_model.rowCount() > 0:
            sel_model = self.selection_table.selectionModel()
            if sel_model is not None:
                target_row = 0 if select_first or prev_row is None else min(prev_row, self.selection_model.rowCount() - 1)
                sel_model.setCurrentIndex(
                    self.selection_model.index(target_row, 0),
                    QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows,
                )

        total_in_panel, truncated = self._redraw_detail_overlay(redraw=redraw)
        self._last_truncated = truncated

        if selection is None:
            self.selection_count_label.setText(selection_text("selection_none"))
            self.selection_origin_label.hide()
        else:
            count_text = (
                selection_text("selection_count_one")
                if selection.count == 1
                else selection_text("selection_count_many", count=selection.count)
            )
            if selection.origin_pair != (row_idx, col_idx):
                count_text += selection_text("selection_panel_visible", visible=total_in_panel)
            self.selection_count_label.setText(count_text)
            x0, x1, y0, y1 = selection.bounds
            self.selection_origin_label.setText(
                selection_text(
                    "selection_origin",
                    y=selection.origin_names[1],
                    x=selection.origin_names[0],
                    xmin=format_bound_value(x0),
                    xmax=format_bound_value(x1),
                    ymin=format_bound_value(y0),
                    ymax=format_bound_value(y1),
                )
            )
            self.selection_origin_label.show()

        self._update_notice_banner()
        self._sync_selection_buttons()

    def _update_notice_banner(self) -> None:
        parts = []
        if self._last_nav_message:
            parts.append(self._last_nav_message)
        if getattr(self, "_last_truncated", False):
            parts.append(selection_text("selection_cap_note", cap=MAX_PANEL_HIGHLIGHTS))
        if self.select_area_button.isChecked():
            parts.append(selection_text("mode_hint"))
        if parts:
            self.selection_notice_banner.setText("\n".join(parts))
            self.selection_notice_banner.show()
        else:
            self.selection_notice_banner.hide()

    def _sync_selection_buttons(self, *_args) -> None:
        selection = self._current_selection()
        self.clear_selection_button.setEnabled(selection is not None)
        sel_model = self.selection_table.selectionModel()
        has_row = bool(
            selection is not None
            and sel_model is not None
            and (sel_model.hasSelection() or sel_model.currentIndex().isValid())
        )
        self.go_to_sheet_button.setEnabled(has_row)

    def go_to_selected_row(self) -> bool:
        """Navigate to the highlighted observation's source row in the worksheet."""
        selection = self._current_selection()
        sel_model = self.selection_table.selectionModel()
        sel_pos = None
        if sel_model is not None:
            rows = sel_model.selectedRows()
            if rows:
                sel_pos = rows[0].row()
            elif sel_model.currentIndex().isValid():
                sel_pos = sel_model.currentIndex().row()
        if sel_pos is None:
            self._last_nav_message = selection_text("nav_no_selection")
            self._update_notice_banner()
            return False

        row_idx, col_idx = self._active_pair()
        names = self.scatter_data["names"]
        ok, message = self._controller.navigate_to_source_row(
            self._window,
            self._run,
            self.scatter_data,
            selection,
            sel_pos,
            x_name=str(names[col_idx]),
            y_name=str(names[row_idx]),
        )
        if ok:
            self._last_nav_message = None
            self.accept()
            return True
        self._last_nav_message = message
        self._update_notice_banner()
        return False

    def _step(self, delta: int):
        if not self._pairs:
            return
        self._current_index = (self._current_index + delta) % len(self._pairs)
        self._render_current()

    def _combo_changed(self, index: int):
        if 0 <= index < len(self._pairs) and index != self._current_index:
            self._current_index = index
            self._render_current()

    def _render_current(self):
        if not self._pairs:
            return
        self._interactor.cancel_drag()
        self._preview_bounds = None
        self._last_nav_message = None
        _, meta = build_zoom_pair_figure(self.scatter_data, *self._active_pair(), figure=self.canvas.figure)
        self._show_pair_info(meta)
        self._sync_selection_view(update_inputs=True, redraw=False)
        self.plot_toolbar.reset_history()
        self.canvas.draw_idle()

    def _show_pair_info(self, meta):
        self.pair_combo.blockSignals(True)
        self.pair_combo.setCurrentIndex(self._current_index)
        self.pair_combo.blockSignals(False)
        multiple = len(self._pairs) > 1
        self.prev_button.setEnabled(multiple)
        self.next_button.setEnabled(multiple)

        self.info_meta = meta
        x_name = meta["x_name"]
        y_name = meta["y_name"]
        self.setWindowTitle(scatter_text("zoom_title", y=y_name, x=x_name))

        metrics = self.x_bounds_label.fontMetrics()
        self.x_bounds_label.setText(metrics.elidedText(x_name, Qt.TextElideMode.ElideRight, 72))
        self.x_bounds_label.setToolTip(x_name)
        self.y_bounds_label.setText(metrics.elidedText(y_name, Qt.TextElideMode.ElideRight, 72))
        self.y_bounds_label.setToolTip(y_name)
        self.xmin_edit.setAccessibleName(selection_text("bounds_xmin", var=x_name))
        self.xmax_edit.setAccessibleName(selection_text("bounds_xmax", var=x_name))
        self.ymin_edit.setAccessibleName(selection_text("bounds_ymin", var=y_name))
        self.ymax_edit.setAccessibleName(selection_text("bounds_ymax", var=y_name))

        missing = self.scatter_data["missing"]
        policy_key = "policy.listwise" if "Listwise" in missing else "policy.pairwise"
        policy_label = scatter_text(policy_key)
        metric = meta["metric"]
        n_pair = meta["n"]
        if meta["reason"] == "ok":
            line = scatter_text(
                "zoom_stats_ok",
                policy=policy_label,
                metric=metric,
                coef=format_coefficient(meta["coef"], metric).split("=", 1)[1].strip(),
                n=n_pair,
            )
        else:
            line = scatter_text(
                "zoom_stats_na",
                policy=policy_label,
                metric=metric,
                reason=scatter_text(meta["reason"]).replace("\n", " "),
                n=n_pair,
            )
        if meta["plotted"] < n_pair:
            line += "\n" + scatter_text("zoom_sampled", plotted=meta["plotted"], n=n_pair, metric=metric)
        self.summary_banner.setText(line)

    def _handle_escape(self) -> bool:
        if self.select_area_button.isChecked():
            if self._interactor.cancel_drag():
                return True
            if self._current_selection() is not None:
                self.clear_selection()
                return True
            self.select_area_button.setChecked(False)
            return True
        self.reject()
        return True

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            if watched is self.canvas and event.key() == Qt.Key.Key_Escape:
                event.accept()
                self._handle_escape()
                return True
            if watched is self.selection_table and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                event.accept()
                if self.go_to_sheet_button.isEnabled():
                    self.go_to_selected_row()
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            self._handle_escape()
            return
        super().keyPressEvent(event)

    def _cleanup_resources(self) -> None:
        if self._theme_connected:
            try:
                theme.SIGNALS.changed.disconnect(self._on_theme_changed)
            except (RuntimeError, TypeError):
                pass
            self._theme_connected = False
        self._interactor.release()
        self.plot_toolbar.release()

    def done(self, result: int) -> None:
        self._cleanup_resources()
        super().done(result)
