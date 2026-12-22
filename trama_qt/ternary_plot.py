"""Interactive ternary plot in Classic Qt: two-page dialog with live preview, overlap selector, and worksheet navigation."""
from __future__ import annotations

from math import sqrt
from weakref import WeakKeyDictionary

import numpy as np
import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import QAbstractTableModel, QItemSelection, QItemSelectionModel, QModelIndex, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableView,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from analisi import ternary_plot as engine
from analisi.i18n import tr, translate_message, ui
from analisi.processing import FieldError
from analisi.worksheet_row_identity import current_spans, rows_of

from . import theme
from .labels import field_label

PAGES = (("variables", "ternary.tab.data"), ("options", "ternary.tab.appearance"))


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


class _PointRingOverlay(QWidget):
    """Lightweight Qt screen overlay highlighting the active point in O(1) without redrawing 50k markers.

    Because it lives above the canvas widget, Matplotlib PNG/SVG/PDF and Layout exports never contain it.
    """

    def __init__(self, canvas):
        super().__init__(canvas)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.canvas = canvas
        self.point: tuple[float, float] | None = None
        self.hide()

    def place(self, x: float | None, y: float | None) -> None:
        self.point = (float(x), float(y)) if (x is not None and y is not None) else None
        self.setGeometry(self.canvas.rect())
        self.setVisible(self.point is not None)
        if self.point is not None:
            self.raise_()
            self.update()

    def paintEvent(self, _event) -> None:
        if self.point is None or not self.canvas.figure.axes:
            return
        axes = self.canvas.figure.axes[0]
        px, py = axes.transData.transform(self.point)
        scale = float(getattr(self.canvas, "device_pixel_ratio", 1.0) or 1.0)
        cx = px / scale
        cy = self.height() - py / scale
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(theme.color("accent"), 2.2)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), 8.5, 8.5)


def _combo(name: str, accessible: str) -> QComboBox:
    box = QComboBox()
    box.setObjectName(name)
    box.setAccessibleName(accessible)
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(10)
    box.setMinimumWidth(0)
    return box


def _caption(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    return lbl


def _format_share(val: float, scale: str) -> str:
    if scale == engine.SCALE_FRACTION:
        return engine.format_number(val)
    return f"{engine.format_number(val * 100.0)}%"


class TernaryDialogEditor:
    """Two-page Data + Appearance editor for Ternary plot with Swap/Rotate, live data limits, and wide preview."""

    def __init__(self, dialog, pages: dict, saved: dict):
        self.dialog = dialog
        self.data = dialog.data
        self.saved = dict(saved or {})
        self.forms: dict[str, tuple[QFormLayout, QWidget]] = {}

        data_form: QFormLayout = pages["variables"]
        app_form: QFormLayout = pages["options"]
        data_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        app_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        data_form.setVerticalSpacing(5)
        data_form.setContentsMargins(10, 8, 10, 8)
        app_form.setVerticalSpacing(6)
        app_form.setContentsMargins(10, 8, 10, 8)

        columns = [str(c) for c in self.data.columns]
        numeric_cols = [
            c for c in columns
            if pd.api.types.is_numeric_dtype(self.data[c]) and not pd.api.types.is_bool_dtype(self.data[c])
        ]

        # ---- Data page ----
        self.a_box = _combo("ternaryLeftA", tr("ternary.field.left_a"))
        self.b_box = _combo("ternaryRightB", tr("ternary.field.right_b"))
        self.c_box = _combo("ternaryTopC", tr("ternary.field.top_c"))
        for col in columns:
            self.a_box.addItem(col, col)
            self.b_box.addItem(col, col)
            self.c_box.addItem(col, col)

        self._add_row(data_form, engine.LEFT_A, self.a_box, caption=tr("ternary.field.left_a"))
        self._add_row(data_form, engine.RIGHT_B, self.b_box, caption=tr("ternary.field.right_b"))
        self._add_row(data_form, engine.TOP_C, self.c_box, caption=tr("ternary.field.top_c"))

        # Swap A <-> B and Rotate A -> B -> C keeping column identities
        actions_row = QWidget()
        actions_layout = QHBoxLayout(actions_row)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(6)

        self.swap_btn = QPushButton(tr("ternary.button.swap_ab"))
        self.swap_btn.setObjectName("ternarySwapBtn")
        self.swap_btn.setToolTip(tr("ternary.button.swap_ab_tip"))
        self.swap_btn.setAutoDefault(False)

        self.rotate_btn = QPushButton(tr("ternary.button.rotate"))
        self.rotate_btn.setObjectName("ternaryRotateBtn")
        self.rotate_btn.setToolTip(tr("ternary.button.rotate_tip"))
        self.rotate_btn.setAutoDefault(False)

        actions_layout.addWidget(self.swap_btn)
        actions_layout.addWidget(self.rotate_btn)
        actions_layout.addStretch(1)
        data_form.addRow("", actions_row)

        self.group_box = _combo("ternaryGroup", tr("ternary.field.group"))
        self.group_box.addItem(tr("ternary.option.none"), None)
        for col in columns:
            self.group_box.addItem(col, col)
        self._add_row(data_form, engine.GROUP, self.group_box, caption=tr("ternary.field.group"))

        self.id_box = _combo("ternaryId", tr("ternary.field.id"))
        self.id_box.addItem(tr("ternary.option.none"), None)
        for col in columns:
            self.id_box.addItem(col, col)
        self._add_row(data_form, engine.ROW_ID, self.id_box, caption=tr("ternary.field.id"))

        # ---- Appearance page ----
        self.scale_box = _combo("ternaryScale", tr("ternary.field.scale"))
        self.scale_box.addItem(tr("ternary.choice.percent"), engine.SCALE_PERCENT)
        self.scale_box.addItem(tr("ternary.choice.fraction"), engine.SCALE_FRACTION)
        self._add_row(app_form, engine.SCALE, self.scale_box, caption=tr("ternary.field.scale"))

        self.step_box = _combo("ternaryGridStep", tr("ternary.field.grid_step"))
        for step in engine.GRID_STEPS:
            self.step_box.addItem(tr(f"ternary.choice.step_{step}"), step)
        self._add_row(app_form, engine.GRID_STEP, self.step_box, caption=tr("ternary.field.grid_step"))

        self.show_ids_box = QCheckBox(tr("ternary.field.show_ids"))
        self.show_ids_box.setObjectName("ternaryShowIds")
        self.show_ids_box.setAccessibleName(tr("ternary.field.show_ids"))
        app_form.addRow("", self.show_ids_box)
        self.forms[engine.SHOW_IDS] = (app_form, self.show_ids_box)

        # ---- Shared live summary + wide preview panel (visible on both Data and Appearance tabs) ----
        self.preview_panel = QWidget()
        self.preview_panel.setObjectName("ternaryPreviewPanel")
        pv_layout = QVBoxLayout(self.preview_panel)
        pv_layout.setContentsMargins(0, 4, 0, 0)
        pv_layout.setSpacing(4)

        self.summary_banner = QLabel()
        self.summary_banner.setObjectName("infoBanner")
        self.summary_banner.setWordWrap(True)
        self.summary_banner.setMinimumWidth(0)
        self.summary_banner.setTextFormat(Qt.TextFormat.PlainText)
        pv_layout.addWidget(self.summary_banner)

        preview_heading = QLabel(tr("ternary.preview.title"))
        preview_heading.setObjectName("muted")
        pv_layout.addWidget(preview_heading)

        self.preview_canvas = FigureCanvasQTAgg(Figure(figsize=(4.2, 2.55), dpi=100))
        self.preview_canvas.setObjectName("ternaryPreviewCanvas")
        self.preview_canvas.setMinimumHeight(210)
        self.preview_canvas.setMaximumHeight(245)
        self.preview_canvas.setMinimumWidth(0)
        self.preview_canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        pv_layout.addWidget(self.preview_canvas, 0)

        self.preview_message = QLabel(tr("ternary.preview.unavailable"))
        self.preview_message.setObjectName("muted")
        self.preview_message.setWordWrap(True)
        self.preview_message.setMinimumWidth(0)
        self.preview_message.hide()
        pv_layout.addWidget(self.preview_message)

        self._data_preview_slot = QWidget()
        self._data_preview_layout = QVBoxLayout(self._data_preview_slot)
        self._data_preview_layout.setContentsMargins(0, 0, 0, 0)
        self._data_preview_layout.addWidget(self.preview_panel)
        data_form.addRow(self._data_preview_slot)

        self._app_preview_slot = QWidget()
        self._app_preview_layout = QVBoxLayout(self._app_preview_slot)
        self._app_preview_layout.setContentsMargins(0, 0, 0, 0)
        app_form.addRow(self._app_preview_slot)

        # ---- Populate initial / saved values ----
        self._init_values(columns, numeric_cols)

        # ---- Signals ----
        self.swap_btn.clicked.connect(self._swap_ab)
        self.rotate_btn.clicked.connect(self._rotate_abc)
        for box in (self.a_box, self.b_box, self.c_box, self.group_box, self.id_box, self.scale_box, self.step_box):
            box.currentIndexChanged.connect(self._on_any_change)
        self.show_ids_box.toggled.connect(self._on_any_change)
        self.dialog.tabs.currentChanged.connect(self._sync_preview_slot)

        self._sync_preview_slot(self.dialog.tabs.currentIndex())
        self._refresh_summary_and_preview()

    def _add_row(self, form: QFormLayout, name: str, widget: QWidget, *, caption: str | None = None):
        lbl = _caption(caption or field_label(name))
        lbl.setBuddy(widget)
        form.addRow(lbl, widget)
        self.forms[name] = (form, widget)

    def _sync_preview_slot(self, tab_index: int) -> None:
        target_layout = self._app_preview_layout if tab_index == 1 else self._data_preview_layout
        if self.preview_panel.parentWidget() is not target_layout.parentWidget():
            target_layout.addWidget(self.preview_panel)
            self.preview_panel.show()

    @staticmethod
    def _select_combo(box: QComboBox, value) -> None:
        idx = box.findData(value)
        if idx >= 0:
            box.setCurrentIndex(idx)

    def _init_values(self, columns: list[str], numeric_cols: list[str]) -> None:
        saved = engine.normalize_options(self.saved) if self.saved else {}
        has_saved_abc = any(saved.get(k) for k in (engine.LEFT_A, engine.RIGHT_B, engine.TOP_C))
        if has_saved_abc:
            self._select_combo(self.a_box, saved.get(engine.LEFT_A))
            self._select_combo(self.b_box, saved.get(engine.RIGHT_B))
            self._select_combo(self.c_box, saved.get(engine.TOP_C))
            self._select_combo(self.group_box, saved.get(engine.GROUP))
            self._select_combo(self.id_box, saved.get(engine.ROW_ID))
        else:
            if len(numeric_cols) >= 3:
                self._select_combo(self.a_box, numeric_cols[0])
                self._select_combo(self.b_box, numeric_cols[1])
                self._select_combo(self.c_box, numeric_cols[2])
            elif len(columns) >= 3:
                self._select_combo(self.a_box, columns[0])
                self._select_combo(self.b_box, columns[1])
                self._select_combo(self.c_box, columns[2])
            elif len(columns) >= 2:
                self._select_combo(self.a_box, columns[0])
                self._select_combo(self.b_box, columns[1])
                self._select_combo(self.c_box, columns[1])

            non_num = [c for c in columns if c not in numeric_cols]
            if len(non_num) >= 2:
                self._select_combo(self.id_box, non_num[0])
                self._select_combo(self.group_box, non_num[1])
            elif len(non_num) == 1:
                # Prefer ID when unique, otherwise Group
                s = self.data[non_num[0]]
                if len(s) > 0 and s.nunique(dropna=True) == len(s.dropna()):
                    self._select_combo(self.id_box, non_num[0])
                    self.group_box.setCurrentIndex(0)
                else:
                    self._select_combo(self.group_box, non_num[0])
                    self.id_box.setCurrentIndex(0)
            else:
                self.group_box.setCurrentIndex(0)
                self.id_box.setCurrentIndex(0)

        self._select_combo(self.scale_box, saved.get(engine.SCALE, engine.SCALE_PERCENT))
        self._select_combo(self.step_box, saved.get(engine.GRID_STEP, engine.DEFAULT_GRID_STEP))
        self.show_ids_box.setChecked(bool(saved.get(engine.SHOW_IDS, False)))

    def _swap_ab(self) -> None:
        a_col = self.a_box.currentData()
        b_col = self.b_box.currentData()
        self.a_box.blockSignals(True)
        self.b_box.blockSignals(True)
        try:
            self._select_combo(self.a_box, b_col)
            self._select_combo(self.b_box, a_col)
        finally:
            self.a_box.blockSignals(False)
            self.b_box.blockSignals(False)
        self._on_any_change()

    def _rotate_abc(self) -> None:
        a_col = self.a_box.currentData()
        b_col = self.b_box.currentData()
        c_col = self.c_box.currentData()
        self.a_box.blockSignals(True)
        self.b_box.blockSignals(True)
        self.c_box.blockSignals(True)
        try:
            self._select_combo(self.a_box, b_col)
            self._select_combo(self.b_box, c_col)
            self._select_combo(self.c_box, a_col)
        finally:
            self.a_box.blockSignals(False)
            self.b_box.blockSignals(False)
            self.c_box.blockSignals(False)
        self._on_any_change()

    def _on_any_change(self, *_args) -> None:
        for field in (
            engine.LEFT_A,
            engine.RIGHT_B,
            engine.TOP_C,
            engine.GROUP,
            engine.ROW_ID,
            engine.SCALE,
            engine.GRID_STEP,
            engine.SHOW_IDS,
        ):
            self.dialog.clear_field_error(field)
        self._refresh_summary_and_preview()

    def _set_summary(self, text: str, *, error: bool = False) -> None:
        target_name = "errorBanner" if error else "infoBanner"
        if self.summary_banner.objectName() != target_name:
            self.summary_banner.setObjectName(target_name)
            self.summary_banner.style().unpolish(self.summary_banner)
            self.summary_banner.style().polish(self.summary_banner)
        self.summary_banner.setText(text)

    def _refresh_summary_and_preview(self) -> None:
        opts = self.options()
        try:
            info = engine.preview_summary(self.data, opts)
        except FieldError as err:
            err_msg = message(err, err.field)
            self._set_summary(err_msg, error=True)
            self._show_preview_unavailable(err_msg)
            return

        valid = info["valid"]
        skipped = info["skipped"]
        counts = info["skip_counts"]
        details = engine._format_skip_details(counts)

        if valid == 0:
            if len(self.data) == 0:
                err_text = message(engine._err("empty_worksheet"), engine.LEFT_A)
            else:
                err_text = tr("ternary.error.no_valid_rows", details=details)
            summary = tr("ternary.summary.valid", valid=0, skipped=skipped)
            if details:
                summary += tr("ternary.summary.reasons", details=details)
            self._set_summary(f"{err_text}\n{summary}", error=True)
            self._show_preview_unavailable(err_text)
            return

        text = tr("ternary.summary.valid", valid=valid, skipped=skipped)
        if details:
            text += tr("ternary.summary.reasons", details=details)
        if opts.get(engine.SHOW_IDS) and valid > engine.MAX_PLOT_ID_LABELS:
            text += "\n" + tr("ternary.summary.id_cap", cap=engine.MAX_PLOT_ID_LABELS, total=valid)
        self._set_summary(text, error=False)

        try:
            fig = engine.build_preview_figure(self.data, opts)
            self._display_preview_figure(fig)
        except Exception as err:
            self._show_preview_unavailable(message(err))

    def _display_preview_figure(self, fig: Figure) -> None:
        self.preview_message.hide()
        self.preview_canvas.show()
        old = self.preview_canvas.figure
        self.preview_canvas.figure = fig
        fig.set_canvas(self.preview_canvas)
        if old is not None and old is not fig:
            old.clear()
        self.preview_canvas.draw_idle()

    def _show_preview_unavailable(self, text: str) -> None:
        self.preview_canvas.hide()
        self.preview_message.setText(text)
        self.preview_message.show()

    def options(self) -> dict:
        opts = {
            engine.LEFT_A: self.a_box.currentData(),
            engine.RIGHT_B: self.b_box.currentData(),
            engine.TOP_C: self.c_box.currentData(),
            engine.GROUP: self.group_box.currentData(),
            engine.ROW_ID: self.id_box.currentData(),
            engine.SCALE: self.scale_box.currentData() or engine.SCALE_PERCENT,
            engine.GRID_STEP: self.step_box.currentData() or engine.DEFAULT_GRID_STEP,
            engine.SHOW_IDS: bool(self.show_ids_box.isChecked()),
        }
        return engine.normalize_options(opts)

    def check(self, options: dict) -> None:
        info = engine.preview_summary(self.data, options)
        if info["valid"] == 0:
            if len(self.data) == 0:
                raise FieldError(engine.LEFT_A, engine._err("empty_worksheet"))
            raise FieldError(
                engine.LEFT_A,
                engine._err("no_valid_rows", details=engine._format_skip_details_en(info["skip_counts"])),
            )

    def focus(self, field: str, error=None) -> bool:
        target = self.forms.get(field)
        if target is None:
            return False
        form, widget = target
        tabs = self.dialog.tabs
        for index in range(tabs.count()):
            scroll = tabs.widget(index)
            if scroll.widget().layout() is form:
                tabs.setCurrentIndex(index)
                scroll.ensureWidgetVisible(widget)
                break
        widget.setFocus()
        return True


def attach(dialog, pages: dict, saved: dict):
    return TernaryDialogEditor(dialog, pages, saved) if dialog.method == engine.METHOD else None


def message(error, field=None) -> str:
    shown = translate_message(str(error), engine.ERROR_PREFIX, convert={"field": field_label})
    return ui(shown) if shown == str(error) else shown


# ---------------------------------------------------------------------------
# Virtual candidate model & interactive point/overlap selector
# ---------------------------------------------------------------------------

class TernaryCandidatesModel(QAbstractTableModel):
    """Virtual table model listing all candidate observations under a clicked/focused ternary point."""

    RIGHT = int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def __init__(self, meta: dict, parent=None):
        super().__init__(parent)
        self.meta = meta
        self.indices: list[int] = []
        self.has_group = meta.get("group_col") is not None
        self._headers = [
            tr("ternary.selector.col.row"),
            tr("ternary.selector.col.id"),
            str(meta["col_a"]),
            str(meta["col_b"]),
            str(meta["col_c"]),
            f"% {meta['col_a']}" if meta["scale"] == engine.SCALE_PERCENT else f"f({meta['col_a']})",
            f"% {meta['col_b']}" if meta["scale"] == engine.SCALE_PERCENT else f"f({meta['col_b']})",
            f"% {meta['col_c']}" if meta["scale"] == engine.SCALE_PERCENT else f"f({meta['col_c']})",
        ]
        if self.has_group:
            self._headers.append(tr("ternary.selector.col.group"))

    def set_candidates(self, indices: list[int]) -> None:
        self.beginResetModel()
        self.indices = [int(i) for i in indices]
        self.endResetModel()

    def point_index(self, row: int) -> int | None:
        if 0 <= row < len(self.indices):
            return self.indices[row]
        return None

    def rowCount(self, parent=None):
        return 0 if (parent is not None and parent.isValid()) else len(self.indices)

    def columnCount(self, parent=None):
        return 0 if (parent is not None and parent.isValid()) else len(self._headers)

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = index.row()
        col = index.column()
        if not (0 <= row < len(self.indices)):
            return None
        pt = self.indices[row]
        if role == Qt.ItemDataRole.TextAlignmentRole and col in (0, 2, 3, 4, 5, 6, 7):
            return self.RIGHT
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            m = self.meta
            scale = m["scale"]
            if col == 0:
                return str(int(m["source_rows"][pt]))
            if col == 1:
                return str(m["ids"][pt])
            if col == 2:
                return engine.format_number(float(m["raw_a"][pt]))
            if col == 3:
                return engine.format_number(float(m["raw_b"][pt]))
            if col == 4:
                return engine.format_number(float(m["raw_c"][pt]))
            if col == 5:
                return _format_share(float(m["share_a"][pt]), scale)
            if col == 6:
                return _format_share(float(m["share_b"][pt]), scale)
            if col == 7:
                return _format_share(float(m["share_c"][pt]), scale)
            if col == 8 and self.has_group:
                return str(m["groups"][pt])
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self._headers):
            if role == Qt.ItemDataRole.DisplayRole:
                return self._headers[section]
            if role == Qt.ItemDataRole.TextAlignmentRole and section in (0, 2, 3, 4, 5, 6, 7):
                return self.RIGHT
        return None


def _resolve_source_row(
    project,
    run,
    token: str | None,
    fallback_row_1b: int | None,
) -> tuple[str | None, int | None, str]:
    """Resolve ``(sheet_title, current_0based_row, error_key)`` using persistent worksheet row identity."""
    if project is None or run is None or getattr(run, "source", None) is not None:
        return None, None, "ternary.select.unresolvable"
    if getattr(run, "calculation_error", None) or project.frozen(run):
        return None, None, "ternary.select.stale"
    title = getattr(run, "title", None)
    dataset = project.tables.get(title) if title else None
    if dataset is None or len(dataset.raw) == 0:
        return None, None, "ternary.select.unresolvable"
    n_rows = len(dataset.raw)
    live_spans = current_spans(dataset.raw)
    if token is not None and live_spans is not None:
        found = rows_of(live_spans, [token])
        if found and found[0] is not None and 0 <= int(found[0]) < n_rows:
            return title, int(found[0]), ""
        return None, None, "ternary.select.unresolvable"
    if fallback_row_1b is not None:
        idx = int(fallback_row_1b) - 1
        if 0 <= idx < n_rows:
            return title, idx, ""
    return None, None, "ternary.select.unresolvable"


def _jump_to_worksheet_row(
    window,
    title: str,
    row_0b: int,
    id_text: str,
    *,
    preferred_col: str | None = None,
) -> tuple[bool, str]:
    """Select exact ``row_0b`` in worksheet ``title``, warning without jumping if hidden by a view filter."""
    project = getattr(window, "project", None)
    dataset = project.tables.get(title) if project is not None else None
    if dataset is None or not (0 <= row_0b < len(dataset.raw)):
        msg = tr("ternary.select.unresolvable")
        window.status(msg)
        return False, msg

    row_filter = getattr(window, "row_filter", None)
    if row_filter is not None and project is not None:
        mask = row_filter.active_mask(project, dataset)
        if mask is not None and (row_0b >= len(mask) or not bool(mask[row_0b])):
            msg = tr("ternary.select.hidden", row=row_0b + 1, id=id_text, sheet=title)
            window.status(msg)
            return False, msg

    if getattr(window, "selected", None) != ("data", title) or getattr(window, "sheet", None) is None:
        window.show_sheet("data", title)
    sheet = getattr(window, "sheet", None)
    if sheet is None:
        msg = tr("ternary.select.unresolvable")
        window.status(msg)
        return False, msg

    model = sheet.model()
    col_count = max(1, model.columnCount())
    cols = [str(c) for c in model.frame.columns]
    target_col = 0
    if preferred_col and preferred_col in cols:
        idx = cols.index(preferred_col)
        if not sheet.isColumnHidden(idx):
            target_col = idx
    else:
        target_col = next((c for c in range(col_count) if not sheet.isColumnHidden(c)), 0)

    selection = QItemSelection(model.index(row_0b, 0), model.index(row_0b, col_count - 1))
    sel_model = sheet.selectionModel()
    sel_model.select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
    target_idx = model.index(row_0b, target_col)
    sel_model.setCurrentIndex(target_idx, QItemSelectionModel.SelectionFlag.NoUpdate)
    sheet.scrollTo(target_idx, QAbstractItemView.ScrollHint.PositionAtCenter)
    if hasattr(window, "cell_changed"):
        window.cell_changed(sheet.currentIndex())
    sheet.setFocus()
    msg = tr("ternary.select.done", row=row_0b + 1, id=id_text, sheet=title)
    window.status(msg)
    return True, msg


def _clear_highlight(figure: Figure) -> None:
    overlay = getattr(figure, "_trama_ternary_overlay", None)
    if overlay is not None:
        try:
            overlay.place(None, None)
        except Exception:
            pass


def _highlight_point(figure: Figure, x: float | None, y: float | None) -> None:
    overlay = getattr(figure, "_trama_ternary_overlay", None)
    if overlay is not None:
        overlay.place(x, y)


class TernarySelectionController:
    """Session-only selection state keyed by persistent row identity and snapshot signature.

    Never lets a stale selection silently attach to a different row after data edits or recalculation.
    """

    def __init__(self, host=None):
        self.host = host
        self._selected: WeakKeyDictionary = WeakKeyDictionary()

    def _store(self, project) -> dict:
        store = self._selected.get(project)
        if store is None:
            store = self._selected[project] = {}
            self._selected[project] = store
        return store

    @staticmethod
    def metadata(run):
        result = getattr(run, "result", None)
        return getattr(getattr(result, "figure", None), engine.ATTR_DATA, None) if result is not None else None

    def selected_point(self, project, run) -> int | None:
        if project is None or run is None:
            return None
        entry = self._selected.get(project, {}).get(run.uid)
        meta = self.metadata(run)
        if entry is None or meta is None:
            return None
        sig, token, row_1b = entry
        if sig != meta.get("snapshot_sig"):
            # Data or vertex mapping changed -> drop stale selection so it never targets a different row.
            self._store(project).pop(run.uid, None)
            return None
        if token is not None:
            tokens = meta.get("row_tokens", ())
            for idx, tok in enumerate(tokens):
                if tok == token:
                    return idx
            self._store(project).pop(run.uid, None)
            return None
        rows = meta.get("source_rows")
        if rows is not None:
            matches = np.flatnonzero(rows == int(row_1b))
            if len(matches):
                return int(matches[0])
        self._store(project).pop(run.uid, None)
        return None

    def set_selected_point(self, project, run, pt_idx: int | None) -> None:
        if project is None or run is None:
            return
        store = self._store(project)
        meta = self.metadata(run)
        if pt_idx is None or meta is None or not (0 <= pt_idx < len(meta["source_rows"])):
            store.pop(run.uid, None)
            return
        tok = meta["row_tokens"][pt_idx] if pt_idx < len(meta["row_tokens"]) else None
        store[run.uid] = (meta.get("snapshot_sig"), tok, int(meta["source_rows"][pt_idx]))

    def jump_to_point(self, window, run, pt_idx: int | None) -> tuple[bool, str]:
        meta = self.metadata(run)
        if meta is None or pt_idx is None or not (0 <= pt_idx < len(meta["source_rows"])):
            msg = tr("ternary.select.no_selection")
            window.status(msg)
            return False, msg
        token = meta["row_tokens"][pt_idx] if pt_idx < len(meta["row_tokens"]) else None
        row_1b = int(meta["source_rows"][pt_idx])
        id_text = str(meta["ids"][pt_idx])
        title, row_0b, err_key = _resolve_source_row(getattr(window, "project", None), run, token, row_1b)
        if title is None or row_0b is None:
            msg = tr(err_key or "ternary.select.unresolvable")
            window.status(msg)
            return False, msg
        preferred = meta.get("id_col") or meta.get("col_a")
        return _jump_to_worksheet_row(window, title, row_0b, id_text, preferred_col=preferred)


def _hit_radius_data(axes, canvas, meta: dict) -> float:
    """Convert pixel hit radius (covering marker + comfortable click margin) to data coordinates."""
    dpr = float(getattr(canvas, "device_pixel_ratio", 1.0) or 1.0)
    marker_size = float(meta.get("marker_size", 54.0))
    dpi = float(getattr(axes.figure, "dpi", 100.0) or 100.0)
    marker_rad_px = 0.5 * sqrt(marker_size) * (dpi / 72.0) * dpr
    hit_px = max(8.0 * dpr, marker_rad_px + 3.0 * dpr)
    inv = axes.transData.inverted()
    p0 = inv.transform((0.0, 0.0))
    p1 = inv.transform((hit_px, 0.0))
    return float(abs(p1[0] - p0[0]))


def attach_graph_interactions(window, page, canvas, run) -> None:
    """Attach click & keyboard point selection, coincident-point candidate selector, and worksheet jump."""
    figure = canvas.figure
    meta = getattr(figure, engine.ATTR_DATA, None)
    if not meta or not figure.axes:
        return
    axes = figure.axes[0]
    n_points = len(meta["source_rows"])

    canvas.setAccessibleName(tr("ternary.a11y.name"))
    canvas.setAccessibleDescription(
        tr(
            "ternary.a11y.summary",
            left=meta["col_a"],
            right=meta["col_b"],
            top=meta["col_c"],
            valid=n_points,
            skipped=meta.get("skipped_total", 0),
        )
    )
    canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    page.ternary_last_hover = None

    controller: TernarySelectionController = (
        getattr(window, "ternary_selection", None) or TernarySelectionController(window)
    )

    # Compact selector panel below the canvas (O(1) widgets via virtual QTableView)
    selector_widget = QWidget()
    selector_widget.setObjectName("ternarySelectorPanel")
    sel_layout = QVBoxLayout(selector_widget)
    sel_layout.setContentsMargins(0, 2, 0, 0)
    sel_layout.setSpacing(4)

    bar_row = QHBoxLayout()
    bar_row.setContentsMargins(0, 0, 0, 0)
    bar_row.setSpacing(6)

    banner = QLabel(tr("ternary.select.hint"))
    banner.setObjectName("infoBanner")
    banner.setWordWrap(True)
    banner.setMinimumWidth(0)
    banner.setTextFormat(Qt.TextFormat.PlainText)
    bar_row.addWidget(banner, 1)

    prev_btn = QPushButton(tr("ternary.select.previous"))
    prev_btn.setObjectName("ternaryPrevBtn")
    prev_btn.setAutoDefault(False)
    prev_btn.setEnabled(n_points > 0)

    next_btn = QPushButton(tr("ternary.select.next"))
    next_btn.setObjectName("ternaryNextBtn")
    next_btn.setAutoDefault(False)
    next_btn.setEnabled(n_points > 0)

    go_btn = QPushButton(tr("ternary.select.go"))
    go_btn.setObjectName("ternaryGoBtn")
    go_btn.setAutoDefault(False)
    go_btn.setEnabled(False)

    clear_btn = QPushButton(tr("ternary.select.clear"))
    clear_btn.setObjectName("ternaryClearBtn")
    clear_btn.setAutoDefault(False)
    clear_btn.setEnabled(False)

    bar_row.addWidget(prev_btn, 0)
    bar_row.addWidget(next_btn, 0)
    bar_row.addWidget(go_btn, 0)
    bar_row.addWidget(clear_btn, 0)
    sel_layout.addLayout(bar_row)

    cand_model = TernaryCandidatesModel(meta, selector_widget)
    cand_table = QTableView(selector_widget)
    cand_table.setObjectName("ternaryCandidatesTable")
    cand_table.setAccessibleName(tr("ternary.selector.accessible"))
    cand_table.setModel(cand_model)
    cand_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    cand_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    cand_table.verticalHeader().hide()
    cand_table.verticalHeader().setDefaultSectionSize(22)
    cand_table.setMinimumHeight(56)
    cand_table.setMaximumHeight(124)
    header = cand_table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setStretchLastSection(True)
    for col_idx, width in enumerate((48, 66, 58, 58, 58, 148, 148, 148)):
        if col_idx < cand_model.columnCount():
            cand_table.setColumnWidth(col_idx, width)
    cand_table.hide()
    sel_layout.addWidget(cand_table)

    overlay = _PointRingOverlay(canvas)
    figure._trama_ternary_overlay = overlay
    page.ternary_overlay = overlay

    page.add(selector_widget, 0)
    page.ternary_selector = selector_widget
    page.ternary_banner = banner
    page.ternary_candidates_model = cand_model
    page.ternary_candidates_table = cand_table
    page.ternary_prev_btn = prev_btn
    page.ternary_next_btn = next_btn
    page.ternary_go_btn = go_btn
    page.ternary_clear_btn = clear_btn

    def active() -> bool:
        return (
            window.page is page
            and window.selected is not None
            and window.selected[0] == "graph"
            and 0 <= window.selected[1] < len(window.project.runs)
            and window.project.runs[window.selected[1]] is run
            and window.gallery is None
            and window.job is None
            and not window.table_move.active
            and (window.plot_tools is None or not window.plot_tools.mode)
            and not (window.drawing.controller and window.drawing.controller.mode)
        )

    def current_candidate_point() -> int | None:
        idx = cand_table.currentIndex()
        if idx.isValid():
            return cand_model.point_index(idx.row())
        if cand_model.rowCount() > 0:
            return cand_model.point_index(0)
        return None

    def _sync_go_enabled() -> None:
        pt = current_candidate_point()
        has_pt = pt is not None
        go_btn.setEnabled(has_pt)
        clear_btn.setEnabled(cand_model.rowCount() > 0)
        action = getattr(page, "ternary_go_action", None)
        if action is not None:
            action.setEnabled(has_pt)

    def show_candidates(
        candidates: list[int],
        *,
        preferred_pt: int | None = None,
        redraw: bool = True,
        focus_table: bool = False,
        no_hit_notice: bool = False,
    ) -> None:
        cand_model.set_candidates(candidates)
        if not candidates:
            controller.set_selected_point(window.project, run, None)
            _highlight_point(figure, None, None)
            cand_table.hide()
            banner.setText(tr("ternary.select.none_hit") if no_hit_notice else tr("ternary.select.hint"))
            _sync_go_enabled()
            return

        chosen_row = 0
        if preferred_pt is not None and preferred_pt in candidates:
            chosen_row = candidates.index(preferred_pt)
        chosen_pt = candidates[chosen_row]
        controller.set_selected_point(window.project, run, chosen_pt)
        _highlight_point(figure, float(meta["x"][chosen_pt]), float(meta["y"][chosen_pt]))

        cand_table.show()
        cand_table.selectionModel().blockSignals(True)
        try:
            idx = cand_model.index(chosen_row, 0)
            cand_table.setCurrentIndex(idx)
            cand_table.selectRow(chosen_row)
        finally:
            cand_table.selectionModel().blockSignals(False)

        if len(candidates) == 1:
            scale = meta["scale"]
            banner.setText(
                tr(
                    "ternary.select.single",
                    row=int(meta["source_rows"][chosen_pt]),
                    id=str(meta["ids"][chosen_pt]),
                    left=meta["col_a"],
                    pa=_format_share(float(meta["share_a"][chosen_pt]), scale),
                    right=meta["col_b"],
                    pb=_format_share(float(meta["share_b"][chosen_pt]), scale),
                    top=meta["col_c"],
                    pc=_format_share(float(meta["share_c"][chosen_pt]), scale),
                )
            )
        else:
            banner.setText(tr("ternary.select.overlap", count=len(candidates)))

        _sync_go_enabled()
        if focus_table and len(candidates) > 1:
            cand_table.setFocus()

    def on_candidate_changed(current: QModelIndex, _prev: QModelIndex) -> None:
        pt = cand_model.point_index(current.row()) if current.isValid() else None
        controller.set_selected_point(window.project, run, pt)
        if pt is not None:
            _highlight_point(figure, float(meta["x"][pt]), float(meta["y"][pt]))
        _sync_go_enabled()

    def select_at_data(x_data: float, y_data: float, *, radius_data: float | None = None, focus_table: bool = False) -> list[int]:
        rad = _hit_radius_data(axes, canvas, meta) if radius_data is None else float(radius_data)
        hits = engine.find_candidates_at_data(meta, x_data, y_data, rad, only_visible=True)
        show_candidates(hits, redraw=True, focus_table=focus_table, no_hit_notice=not hits)
        return hits

    def step(delta: int) -> None:
        if n_points == 0:
            return
        cur = current_candidate_point()
        if cur is None:
            nxt = 0 if delta > 0 else n_points - 1
        else:
            nxt = (cur + delta) % n_points
        # Collect all points coincident with ``nxt`` so keyboard navigation also reveals overlaps!
        hits = engine.find_candidates_at_data(
            meta,
            float(meta["x"][nxt]),
            float(meta["y"][nxt]),
            1e-9,
            only_visible=True,
        )
        if not hits:
            hits = [nxt]
        show_candidates(hits, preferred_pt=nxt, redraw=True)

    def jump_selected() -> bool:
        pt = current_candidate_point()
        ok, msg = controller.jump_to_point(window, run, pt)
        if not ok and msg:
            banner.setText(msg)
        return ok

    def clear_selection() -> None:
        show_candidates([], redraw=True)

    cand_table.selectionModel().currentChanged.connect(on_candidate_changed)
    cand_table.activated.connect(lambda _idx: jump_selected())
    cand_table.doubleClicked.connect(lambda _idx: jump_selected())
    prev_btn.clicked.connect(lambda _c=False: step(-1))
    next_btn.clicked.connect(lambda _c=False: step(1))
    go_btn.clicked.connect(lambda _c=False: jump_selected())
    clear_btn.clicked.connect(lambda _c=False: clear_selection())
    action = getattr(page, "ternary_go_action", None)
    if action is not None:
        action.triggered.connect(lambda _c=False: jump_selected())

    # Expose helpers on page for tests, keyboard flows, and programmatic inspection
    page.ternary_select_at_data = select_at_data
    page.ternary_show_candidates = show_candidates
    page.ternary_step = step
    page.ternary_jump = jump_selected
    page.ternary_clear = clear_selection

    # Restore session selection only if snapshot signature is unchanged (never selects a different row!)
    saved_pt = controller.selected_point(window.project, run)
    if saved_pt is not None:
        hits = engine.find_candidates_at_data(
            meta,
            float(meta["x"][saved_pt]),
            float(meta["y"][saved_pt]),
            1e-9,
            only_visible=True,
        )
        show_candidates(hits or [saved_pt], preferred_pt=saved_pt, redraw=False)
    else:
        show_candidates([], redraw=False)

    def on_motion(event) -> None:
        if not active() or event.inaxes is not axes or event.xdata is None or event.ydata is None:
            if page.ternary_last_hover is not None:
                page.ternary_last_hover = None
                canvas.setToolTip("")
                QToolTip.hideText()
            return
        rad = _hit_radius_data(axes, canvas, meta)
        hits = engine.find_candidates_at_data(meta, float(event.xdata), float(event.ydata), rad, only_visible=True)
        if not hits:
            if page.ternary_last_hover is not None:
                page.ternary_last_hover = None
                canvas.setToolTip("")
                QToolTip.hideText()
            return
        key = tuple(hits[:5]) + (len(hits),)
        if page.ternary_last_hover != key:
            page.ternary_last_hover = key
            scale = meta["scale"]
            if len(hits) == 1:
                pt = hits[0]
                tip = tr(
                    "ternary.select.single",
                    row=int(meta["source_rows"][pt]),
                    id=str(meta["ids"][pt]),
                    left=meta["col_a"],
                    pa=_format_share(float(meta["share_a"][pt]), scale),
                    right=meta["col_b"],
                    pb=_format_share(float(meta["share_b"][pt]), scale),
                    top=meta["col_c"],
                    pc=_format_share(float(meta["share_c"][pt]), scale),
                )
            else:
                preview_ids = ", ".join(str(meta["ids"][i]) for i in hits[:6])
                if len(hits) > 6:
                    preview_ids += f", … (+{len(hits) - 6})"
                tip = f"{tr('ternary.select.overlap', count=len(hits))}\n{preview_ids}"
            canvas.setToolTip(tip)
        tip = canvas.toolTip()
        gui = getattr(event, "guiEvent", None)
        if gui is not None and hasattr(gui, "globalPosition"):
            where = gui.globalPosition().toPoint()
        else:
            dpr = float(getattr(canvas, "device_pixel_ratio", 1.0) or 1.0)
            where = canvas.mapToGlobal(
                QPoint(int(round((event.x or 0) / dpr)), int(round(canvas.height() - (event.y or 0) / dpr)))
            )
        QToolTip.showText(where, tip, canvas)

    def on_press(event) -> None:
        if event.button != 1 or not active() or getattr(window, "inspector", None) is not None:
            return
        if event.inaxes is not axes or event.xdata is None or event.ydata is None:
            return
        xdata, ydata = float(event.xdata), float(event.ydata)
        dbl = bool(getattr(event, "dblclick", False))
        canvas.setFocus()

        def _handle():
            if not active():
                return
            hits = select_at_data(xdata, ydata, focus_table=True)
            if dbl and len(hits) == 1:
                jump_selected()

        QTimer.singleShot(0, page, _handle)

    def on_key(event) -> None:
        if not active():
            return
        if event.key == "right":
            QTimer.singleShot(0, page, lambda: step(1) if active() else None)
        elif event.key == "left":
            QTimer.singleShot(0, page, lambda: step(-1) if active() else None)
        elif event.key == "escape":
            QTimer.singleShot(0, page, lambda: clear_selection() if active() else None)
        elif event.key in ("enter", "return"):
            QTimer.singleShot(0, page, lambda: jump_selected() if active() else None)

    def on_draw(_event) -> None:
        if canvas.is_saving():
            return
        if overlay.point is not None:
            overlay.place(*overlay.point)

    ids = (
        canvas.mpl_connect("motion_notify_event", on_motion),
        canvas.mpl_connect("button_press_event", on_press),
        canvas.mpl_connect("key_press_event", on_key),
        canvas.mpl_connect("draw_event", on_draw),
    )
    callbacks = canvas.figure._canvas_callbacks
    for cid in ids:
        canvas.destroyed.connect(lambda _obj=None, cid=cid: callbacks.disconnect(cid))


def _table_row_target(window, run, view) -> tuple[str | None, int | None, str, str]:
    model = view.model() if view is not None else None
    frame = getattr(model, "frame", None)
    idx = view.currentIndex() if view is not None else None
    if frame is None or idx is None or not idx.isValid() or idx.row() >= len(frame):
        return None, None, "", "ternary.select.no_selection"
    if "Source row" not in frame.columns:
        return None, None, "", "ternary.select.unresolvable"
    row_pos = idx.row()
    tokens = frame.attrs.get(engine.ROWS_ATTR)
    token = tokens[row_pos] if tokens is not None and row_pos < len(tokens) else None
    raw_row = frame["Source row"].iloc[row_pos]
    row_1b = None if pd.isna(raw_row) else int(raw_row)
    id_text = str(frame["ID"].iloc[row_pos]) if "ID" in frame.columns else str(row_1b or "")
    title, row_0b, err_key = _resolve_source_row(getattr(window, "project", None), run, token, row_1b)
    return title, row_0b, id_text, err_key


def attach_result_interactions(window, page, results, run) -> None:
    """Double-click or Go to worksheet on Coordinates/Skipped jumps to the exact physical worksheet row."""
    action = getattr(page, "ternary_go_action", None)

    def current_view():
        return results.tabs.currentWidget()

    def sync_enabled(*_args):
        if action is None:
            return
        title, row_0b, _id_text, _err = _table_row_target(window, run, current_view())
        action.setEnabled(title is not None and row_0b is not None)

    def jump_current() -> bool:
        title, row_0b, id_text, err_key = _table_row_target(window, run, current_view())
        if title is None or row_0b is None:
            window.status(tr(err_key or "ternary.select.unresolvable"))
            return False
        ok, _msg = _jump_to_worksheet_row(window, title, row_0b, id_text)
        return ok

    if action is not None:
        action.triggered.connect(lambda _checked=False: jump_current())
    results.tabs.currentChanged.connect(sync_enabled)
    for pos in range(results.tabs.count()):
        view = results.tabs.widget(pos)
        if view is not None and hasattr(view, "doubleClicked"):
            view.doubleClicked.connect(lambda _idx, v=view: _jump_from_view(window, run, v))
            sel = view.selectionModel() if hasattr(view, "selectionModel") else None
            if sel is not None:
                sel.currentRowChanged.connect(sync_enabled)
    page.ternary_jump_result = jump_current
    sync_enabled()


def _jump_from_view(window, run, view) -> bool:
    title, row_0b, id_text, err_key = _table_row_target(window, run, view)
    if title is None or row_0b is None:
        window.status(tr(err_key or "ternary.select.unresolvable"))
        return False
    ok, _msg = _jump_to_worksheet_row(window, title, row_0b, id_text)
    return ok


__all__ = [
    "TernaryCandidatesModel",
    "TernaryDialogEditor",
    "TernarySelectionController",
    "attach",
    "attach_graph_interactions",
    "attach_result_interactions",
    "message",
    "page_specs",
]
