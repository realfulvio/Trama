"""Paired dot plot (dumbbell) in Classic Qt: two-page dialog with live preview, row navigation, and windowing."""
from __future__ import annotations

from weakref import WeakKeyDictionary

import numpy as np
import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from PySide6.QtCore import QItemSelection, QItemSelectionModel, QItemSelectionRange, QPoint, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from analisi import dumbbell_plot as engine
from analisi.i18n import tr, translate_message, ui
from analisi.processing import FieldError
from analisi.worksheet_row_identity import current_spans, rows_of

from . import theme
from .labels import field_label

PAGES = (("variables", "dumbbell.tab.data"), ("options", "dumbbell.tab.appearance"))


def page_specs():
    return tuple((key, tr(caption)) for key, caption in PAGES)


def _saving(artist) -> bool:
    figure = artist.get_figure(root=True)
    canvas = figure.canvas if figure is not None else None
    return bool(canvas is not None and canvas.is_saving())


class _PairHighlight(Rectangle):
    """Screen-only band highlighting the selected pair; exports and layouts never draw it."""

    def draw(self, renderer):
        if _saving(self):
            return
        super().draw(renderer)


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


class DumbbellDialogEditor:
    """Two-page Data + Appearance editor for Paired dot plot with Swap, live counts, and live preview."""

    def __init__(self, dialog, pages: dict, saved: dict):
        self.dialog = dialog
        self.data = dialog.data
        self.saved = dict(saved or {})
        self.forms: dict[str, tuple[QFormLayout, QWidget]] = {}
        self._last_first_auto = ""
        self._last_second_auto = ""
        self._valid_total = 0

        data_form: QFormLayout = pages["variables"]
        app_form: QFormLayout = pages["options"]
        data_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        app_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)

        columns = [str(c) for c in self.data.columns]
        numeric_cols = [c for c in columns if pd.api.types.is_numeric_dtype(self.data[c])]

        # ---- Data page ----
        self.label_box = _combo("dumbbellLabel", field_label(engine.LABEL))
        self.label_box.addItem(tr("dumbbell.option.none"), None)
        for col in columns:
            self.label_box.addItem(col, col)
        self._add_row(data_form, engine.LABEL, self.label_box)

        self.first_box = _combo("dumbbellFirst", field_label(engine.FIRST))
        self.second_box = _combo("dumbbellSecond", field_label(engine.SECOND))
        for col in columns:
            self.first_box.addItem(col, col)
            self.second_box.addItem(col, col)

        self._add_row(data_form, engine.FIRST, self.first_box)

        second_row = QWidget()
        second_layout = QHBoxLayout(second_row)
        second_layout.setContentsMargins(0, 0, 0, 0)
        second_layout.setSpacing(6)
        second_layout.addWidget(self.second_box, 1)
        self.swap_btn = QPushButton(tr("dumbbell.button.swap"))
        self.swap_btn.setObjectName("dumbbellSwapBtn")
        self.swap_btn.setToolTip(tr("dumbbell.button.swap_tip"))
        self.swap_btn.setAutoDefault(False)
        second_layout.addWidget(self.swap_btn, 0)
        self._add_row(data_form, engine.SECOND, second_row, focus_widget=self.second_box)

        self.first_label_edit = QLineEdit()
        self.first_label_edit.setObjectName("dumbbellFirstLabel")
        self.first_label_edit.setAccessibleName(field_label(engine.FIRST_LABEL))
        self.first_label_edit.setPlaceholderText(tr("dumbbell.placeholder.legend"))
        self.first_label_edit.setMinimumWidth(0)
        self._add_row(data_form, engine.FIRST_LABEL, self.first_label_edit)

        self.second_label_edit = QLineEdit()
        self.second_label_edit.setObjectName("dumbbellSecondLabel")
        self.second_label_edit.setAccessibleName(field_label(engine.SECOND_LABEL))
        self.second_label_edit.setPlaceholderText(tr("dumbbell.placeholder.legend"))
        self.second_label_edit.setMinimumWidth(0)
        self._add_row(data_form, engine.SECOND_LABEL, self.second_label_edit)

        self.summary_banner = QLabel()
        self.summary_banner.setObjectName("infoBanner")
        self.summary_banner.setWordWrap(True)
        self.summary_banner.setMinimumWidth(0)
        self.summary_banner.setTextFormat(Qt.TextFormat.PlainText)
        data_form.addRow(self.summary_banner)

        # ---- Appearance page ----
        self.sort_box = _combo("dumbbellSort", field_label(engine.SORT_ORDER))
        for choice in engine.SORT_ORDERS:
            self.sort_box.addItem(tr(f"dumbbell.choice.{_choice_suffix(choice)}"), choice)
        self._add_row(app_form, engine.SORT_ORDER, self.sort_box)

        self.show_delta_box = QCheckBox(field_label(engine.SHOW_DELTA))
        self.show_delta_box.setObjectName("dumbbellShowDelta")
        self.show_delta_box.setAccessibleName(field_label(engine.SHOW_DELTA))
        app_form.addRow("", self.show_delta_box)
        self.forms[engine.SHOW_DELTA] = (app_form, self.show_delta_box)

        self.zero_guide_box = QCheckBox(field_label(engine.ZERO_GUIDE))
        self.zero_guide_box.setObjectName("dumbbellZeroGuide")
        self.zero_guide_box.setAccessibleName(field_label(engine.ZERO_GUIDE))
        app_form.addRow("", self.zero_guide_box)
        self.forms[engine.ZERO_GUIDE] = (app_form, self.zero_guide_box)

        # Row window controls (proposed automatically when > 50 pairs)
        self.window_container = QWidget()
        win_layout = QHBoxLayout(self.window_container)
        win_layout.setContentsMargins(0, 0, 0, 0)
        win_layout.setSpacing(6)
        self.window_start_spin = QSpinBox()
        self.window_start_spin.setObjectName("dumbbellWindowStart")
        self.window_start_spin.setAccessibleName(field_label(engine.WINDOW_START))
        self.window_start_spin.setRange(1, max(1, len(self.data)))
        self.window_start_spin.setValue(1)
        self.window_count_spin = QSpinBox()
        self.window_count_spin.setObjectName("dumbbellWindowCount")
        self.window_count_spin.setAccessibleName(field_label(engine.WINDOW_COUNT))
        self.window_count_spin.setRange(1, max(1, len(self.data)))
        self.window_count_spin.setValue(min(engine.DEFAULT_WINDOW_SIZE, max(1, len(self.data))))
        self.window_range_lbl = QLabel()
        self.window_range_lbl.setObjectName("muted")
        self.window_range_lbl.setWordWrap(True)
        self.window_range_lbl.setMinimumWidth(0)
        win_layout.addWidget(QLabel(tr("dumbbell.window.start_label")))
        win_layout.addWidget(self.window_start_spin)
        win_layout.addWidget(QLabel(tr("dumbbell.window.count_label")))
        win_layout.addWidget(self.window_count_spin)
        win_layout.addWidget(self.window_range_lbl, 1)
        self._window_caption = _caption(tr("dumbbell.window.caption"))
        app_form.addRow(self._window_caption, self.window_container)
        self.forms[engine.WINDOW_START] = (app_form, self.window_start_spin)
        self.forms[engine.WINDOW_COUNT] = (app_form, self.window_count_spin)

        self.window_hint = QLabel(tr("dumbbell.window.hint"))
        self.window_hint.setObjectName("muted")
        self.window_hint.setWordWrap(True)
        self.window_hint.setMinimumWidth(0)
        app_form.addRow("", self.window_hint)

        # Live readable preview on Appearance page (does not create any Run/result)
        preview_box = QWidget()
        preview_layout = QVBoxLayout(preview_box)
        preview_layout.setContentsMargins(0, 4, 0, 0)
        preview_layout.setSpacing(4)
        preview_heading = QLabel(tr("dumbbell.preview.title"))
        preview_heading.setObjectName("muted")
        preview_layout.addWidget(preview_heading)

        self.preview_canvas = FigureCanvasQTAgg(Figure(figsize=(4.6, 2.7), dpi=100))
        self.preview_canvas.setObjectName("dumbbellPreviewCanvas")
        self.preview_canvas.setMinimumHeight(215)
        self.preview_canvas.setMinimumWidth(0)
        self.preview_canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        preview_layout.addWidget(self.preview_canvas)

        self.preview_message = QLabel(tr("dumbbell.preview.unavailable"))
        self.preview_message.setObjectName("muted")
        self.preview_message.setWordWrap(True)
        self.preview_message.setMinimumWidth(0)
        self.preview_message.hide()
        preview_layout.addWidget(self.preview_message)
        app_form.addRow(preview_box)

        # ---- Populate initial / saved values ----
        self._init_values(columns, numeric_cols)

        # ---- Signals ----
        self.swap_btn.clicked.connect(self._swap_measures)
        self.first_box.currentIndexChanged.connect(self._on_first_changed)
        self.second_box.currentIndexChanged.connect(self._on_second_changed)
        self.label_box.currentIndexChanged.connect(self._on_any_change)
        self.first_label_edit.textEdited.connect(self._on_any_change)
        self.second_label_edit.textEdited.connect(self._on_any_change)
        self.sort_box.currentIndexChanged.connect(self._on_any_change)
        self.show_delta_box.toggled.connect(self._on_any_change)
        self.zero_guide_box.toggled.connect(self._on_any_change)
        self.window_start_spin.valueChanged.connect(self._on_any_change)
        self.window_count_spin.valueChanged.connect(self._on_any_change)

        self._refresh_summary_and_preview()

    def _add_row(self, form: QFormLayout, name: str, widget: QWidget, *, focus_widget: QWidget | None = None):
        lbl = _caption(field_label(name))
        target = focus_widget or widget
        lbl.setBuddy(target)
        form.addRow(lbl, widget)
        self.forms[name] = (form, target)

    def _init_values(self, columns: list[str], numeric_cols: list[str]) -> None:
        saved = self.saved
        if saved and (engine.FIRST in saved or engine.SECOND in saved):
            self._select_combo(self.first_box, saved.get(engine.FIRST))
            self._select_combo(self.second_box, saved.get(engine.SECOND))
            self._select_combo(self.label_box, saved.get(engine.LABEL))
            f_col = self.first_box.currentData() or ""
            s_col = self.second_box.currentData() or ""
            self._last_first_auto = str(f_col)
            self._last_second_auto = str(s_col)
            self.first_label_edit.setText(str(saved.get(engine.FIRST_LABEL) or f_col))
            self.second_label_edit.setText(str(saved.get(engine.SECOND_LABEL) or s_col))
        else:
            # Propose two distinct numeric columns and optional leading text column as Label.
            if len(numeric_cols) >= 2:
                self._select_combo(self.first_box, numeric_cols[0])
                self._select_combo(self.second_box, numeric_cols[1])
            elif len(columns) >= 2:
                self._select_combo(self.first_box, columns[0])
                self._select_combo(self.second_box, columns[1])
            non_num = [c for c in columns if c not in numeric_cols]
            if non_num:
                self._select_combo(self.label_box, non_num[0])
            else:
                self.label_box.setCurrentIndex(0)
            f_col = str(self.first_box.currentData() or "")
            s_col = str(self.second_box.currentData() or "")
            self._last_first_auto = f_col
            self._last_second_auto = s_col
            self.first_label_edit.setText(f_col)
            self.second_label_edit.setText(s_col)

        self._select_combo(self.sort_box, saved.get(engine.SORT_ORDER, engine.WORKSHEET_ORDER))
        self.show_delta_box.setChecked(bool(saved.get(engine.SHOW_DELTA, False)))
        self.zero_guide_box.setChecked(bool(saved.get(engine.ZERO_GUIDE, False)))

        ws = saved.get(engine.WINDOW_START)
        wc = saved.get(engine.WINDOW_COUNT)
        if isinstance(ws, int) and ws >= 1:
            self.window_start_spin.setValue(min(ws, self.window_start_spin.maximum()))
        if isinstance(wc, int) and wc >= 1:
            self.window_count_spin.setValue(min(wc, self.window_count_spin.maximum()))
        self._explicit_window = isinstance(wc, int) and wc >= 1

    @staticmethod
    def _select_combo(box: QComboBox, value) -> None:
        idx = box.findData(value)
        if idx >= 0:
            box.setCurrentIndex(idx)

    def _on_first_changed(self, _idx: int) -> None:
        col = str(self.first_box.currentData() or "")
        cur = self.first_label_edit.text().strip()
        if not cur or cur == self._last_first_auto:
            self.first_label_edit.setText(col)
        self._last_first_auto = col
        self.dialog.clear_field_error(engine.FIRST)
        self.dialog.clear_field_error(engine.SECOND)
        self._refresh_summary_and_preview()

    def _on_second_changed(self, _idx: int) -> None:
        col = str(self.second_box.currentData() or "")
        cur = self.second_label_edit.text().strip()
        if not cur or cur == self._last_second_auto:
            self.second_label_edit.setText(col)
        self._last_second_auto = col
        self.dialog.clear_field_error(engine.FIRST)
        self.dialog.clear_field_error(engine.SECOND)
        self._refresh_summary_and_preview()

    def _swap_measures(self) -> None:
        first_col = self.first_box.currentData()
        second_col = self.second_box.currentData()
        first_lbl = self.first_label_edit.text()
        second_lbl = self.second_label_edit.text()
        self.first_box.blockSignals(True)
        self.second_box.blockSignals(True)
        try:
            self._select_combo(self.first_box, second_col)
            self._select_combo(self.second_box, first_col)
        finally:
            self.first_box.blockSignals(False)
            self.second_box.blockSignals(False)
        self.first_label_edit.setText(second_lbl)
        self.second_label_edit.setText(first_lbl)
        self._last_first_auto = str(self.first_box.currentData() or "")
        self._last_second_auto = str(self.second_box.currentData() or "")
        self.dialog.clear_field_error(engine.FIRST)
        self.dialog.clear_field_error(engine.SECOND)
        self._refresh_summary_and_preview()

    def _on_any_change(self, *_args) -> None:
        for field in (engine.LABEL, engine.SORT_ORDER, engine.SHOW_DELTA, engine.ZERO_GUIDE,
                      engine.WINDOW_START, engine.WINDOW_COUNT):
            self.dialog.clear_field_error(field)
        if self.dialog.sender() in (self.window_start_spin, self.window_count_spin):
            self._explicit_window = True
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
            self._valid_total = 0
            self._set_summary(message(err, err.field), error=True)
            self._sync_window_controls(0)
            self._show_preview_unavailable(message(err, err.field))
            return

        valid = info["valid"]
        skipped = info["skipped"]
        counts = info["skip_counts"]
        self._valid_total = valid
        self._sync_window_controls(valid)

        if valid == 0:
            err_text = message(engine._err("no_valid_pairs"), engine.FIRST)
            detail = tr("dumbbell.summary.valid", valid=valid, skipped=skipped)
            if skipped > 0:
                detail += tr("dumbbell.summary.reasons", **counts)
            self._set_summary(f"{err_text}\n{detail}", error=True)
            self._show_preview_unavailable(err_text)
            return

        text = tr("dumbbell.summary.valid", valid=valid, skipped=skipped)
        if skipped > 0:
            text += tr("dumbbell.summary.reasons", **counts)
        self._set_summary(text, error=False)

        # Render live preview without touching project or incrementing engine counter.
        try:
            fig = engine.build_preview_figure(self.data, self.options())
            self._display_preview_figure(fig)
        except Exception as err:
            self._show_preview_unavailable(message(err))

    def _sync_window_controls(self, valid: int) -> None:
        show_window = valid > engine.WINDOW_THRESHOLD or self._explicit_window
        self._window_caption.setVisible(show_window)
        self.window_container.setVisible(show_window)
        self.window_hint.setVisible(valid > engine.WINDOW_THRESHOLD)
        if valid > 0:
            self.window_start_spin.blockSignals(True)
            self.window_count_spin.blockSignals(True)
            try:
                self.window_start_spin.setRange(1, valid)
                self.window_count_spin.setRange(1, valid)
                if not self._explicit_window:
                    self.window_start_spin.setValue(1)
                    self.window_count_spin.setValue(
                        engine.DEFAULT_WINDOW_SIZE if valid > engine.WINDOW_THRESHOLD else valid
                    )
            finally:
                self.window_start_spin.blockSignals(False)
                self.window_count_spin.blockSignals(False)
            s, e, _ = engine.resolve_window(
                valid, self.window_start_spin.value(),
                self.window_count_spin.value() if show_window else None,
            )
            self.window_range_lbl.setText(tr("dumbbell.window.range", start=s, end=e, total=valid))
        else:
            self.window_range_lbl.setText("")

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
        first_col = self.first_box.currentData() or ""
        second_col = self.second_box.currentData() or ""
        label_col = self.label_box.currentData()
        first_lbl = self.first_label_edit.text().strip() or first_col
        second_lbl = self.second_label_edit.text().strip() or second_col
        show_window = self.window_container.isVisible()
        opts = {
            engine.FIRST: first_col,
            engine.SECOND: second_col,
            engine.LABEL: label_col if label_col else None,
            engine.FIRST_LABEL: first_lbl,
            engine.SECOND_LABEL: second_lbl,
            engine.SORT_ORDER: self.sort_box.currentData() or engine.WORKSHEET_ORDER,
            engine.SHOW_DELTA: bool(self.show_delta_box.isChecked()),
            engine.ZERO_GUIDE: bool(self.zero_guide_box.isChecked()),
            engine.WINDOW_START: int(self.window_start_spin.value()) if show_window else 1,
            engine.WINDOW_COUNT: int(self.window_count_spin.value()) if show_window else "",
        }
        return engine.normalize_options(opts)

    def check(self, options: dict) -> None:
        info = engine.preview_summary(self.data, options)
        if info["valid"] == 0:
            raise FieldError(engine.FIRST, engine._err("no_valid_pairs"))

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


def _choice_suffix(choice: str) -> str:
    return {
        engine.WORKSHEET_ORDER: "worksheet_order",
        engine.DIFF_ASC: "diff_asc",
        engine.DIFF_DESC: "diff_desc",
        engine.ABS_DIFF_DESC: "abs_diff_desc",
    }[choice]


def attach(dialog, pages: dict, saved: dict):
    return DumbbellDialogEditor(dialog, pages, saved) if dialog.method == engine.METHOD else None


def message(error, field=None) -> str:
    shown = translate_message(str(error), engine.ERROR_PREFIX, convert={"field": field_label})
    return ui(shown) if shown == str(error) else shown


# ---------------------------------------------------------------------------
# Graph & Result interactions: selection, row-identity jump, window navigation
# ---------------------------------------------------------------------------

def _resolve_source_row(project, run, token: str | None, fallback_row_1b: int | None) -> tuple[str | None, int | None]:
    """Return ``(sheet_title, current_0based_row)`` if origin is resolvable, else ``(None, None)``."""
    if project is None or run is None or getattr(run, "source", None) is not None:
        return None, None
    if getattr(run, "calculation_error", None) or project.frozen(run):
        return None, None
    title = getattr(run, "title", None)
    dataset = project.tables.get(title) if title else None
    if dataset is None:
        return None, None
    n_rows = len(dataset.raw)
    if n_rows == 0:
        return None, None
    live_spans = current_spans(dataset.raw)
    if token is not None and live_spans is not None:
        found = rows_of(live_spans, [token])
        if found and found[0] is not None and 0 <= int(found[0]) < n_rows:
            return title, int(found[0])
        return None, None
    if fallback_row_1b is not None:
        idx = int(fallback_row_1b) - 1
        if 0 <= idx < n_rows:
            return title, idx
    return None, None


def _select_worksheet_row(window, title: str, row_0b: int, label_text: str) -> bool:
    """Jump to exact ``row_0b`` in worksheet ``title`` and report status."""
    project = getattr(window, "project", None)
    dataset = project.tables.get(title) if project is not None else None
    if dataset is None or not (0 <= row_0b < len(dataset.raw)):
        window.status(tr("dumbbell.select.unresolvable"))
        return False
    row_filter = getattr(window, "row_filter", None)
    if row_filter is not None and project is not None:
        mask = row_filter.active_mask(project, dataset)
        if mask is not None and (row_0b >= len(mask) or not bool(mask[row_0b])):
            window.status(tr("dumbbell.select.hidden", row=row_0b + 1, sheet=title))
            return False
    if getattr(window, "selected", None) != ("data", title) or getattr(window, "sheet", None) is None:
        window.show_sheet("data", title)
    sheet = getattr(window, "sheet", None)
    if sheet is None:
        window.status(tr("dumbbell.select.unresolvable"))
        return False
    model = sheet.model()
    last_col = max(0, model.columnCount() - 1)
    selection = QItemSelection(model.index(row_0b, 0), model.index(row_0b, last_col))
    sel_model = sheet.selectionModel()
    sel_model.select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
    target_idx = model.index(row_0b, 0)
    sel_model.setCurrentIndex(target_idx, QItemSelectionModel.SelectionFlag.NoUpdate)
    sheet.scrollTo(target_idx, QAbstractItemView.ScrollHint.PositionAtCenter)
    if hasattr(window, "cell_changed"):
        window.cell_changed(sheet.currentIndex())
    sheet.setFocus()
    window.status(tr("dumbbell.select.done", row=row_0b + 1, label=label_text, sheet=title))
    return True


def _clear_highlight(figure: Figure) -> None:
    for artist in getattr(figure, "_trama_dumbbell_highlight", ()):
        try:
            artist.remove()
        except Exception:
            pass
    figure._trama_dumbbell_highlight = ()


def _highlight_row(figure: Figure, local_y: int | None) -> None:
    _clear_highlight(figure)
    if local_y is None or not figure.axes:
        return
    axes = figure.axes[0]
    x0, x1 = axes.get_xlim()
    accent = theme.T["accent"]
    band = _PairHighlight(
        (x0, float(local_y) - 0.42),
        x1 - x0,
        0.84,
        facecolor=accent,
        edgecolor=accent,
        alpha=0.14,
        linewidth=1.1,
        zorder=1.5,
    )
    axes.add_patch(band)
    figure._trama_dumbbell_highlight = (band,)


def _hit_local_row(meta: dict, axes, event) -> int | None:
    """Return 0-based visible window row index under the pointer, or None."""
    if event.inaxes is not axes or event.ydata is None:
        return None
    m = meta["window_count"]
    if m <= 0:
        return None
    idx = int(round(float(event.ydata)))
    if 0 <= idx < m and abs(float(event.ydata) - idx) <= 0.45:
        return idx
    return None


def _pair_detail_text(meta: dict, global_idx: int) -> str:
    return tr(
        "dumbbell.select.detail",
        position=int(meta["positions"][global_idx]),
        row=int(meta["sorted_rows"][global_idx]),
        label=str(meta["sorted_labels"][global_idx]),
        first_name=meta["first_label"],
        first_val=engine.format_number(float(meta["sorted_first"][global_idx])),
        second_name=meta["second_label"],
        second_val=engine.format_number(float(meta["sorted_second"][global_idx])),
        delta=engine.format_delta(float(meta["sorted_deltas"][global_idx])),
    )


class DumbbellSelectionController:
    """Tracks selected pair per run by global 0-based sorted position across redraws."""

    def __init__(self, host=None):
        self.host = host
        self._selected: WeakKeyDictionary = WeakKeyDictionary()

    def _store(self, project) -> dict:
        store = self._selected.get(project)
        if store is None:
            store = self._selected[project] = {}
        return store

    @staticmethod
    def metadata(run):
        result = getattr(run, "result", None)
        return getattr(getattr(result, "figure", None), engine.ATTR_DATA, None) if result is not None else None

    def selected_index(self, project, run) -> int | None:
        if project is None or run is None:
            return None
        idx = self._selected.get(project, {}).get(run.uid)
        meta = self.metadata(run)
        if idx is None or meta is None:
            return None
        if 0 <= idx < len(meta["sorted_rows"]):
            return idx
        return None

    def set_selected_index(self, project, run, idx: int | None) -> None:
        if project is None or run is None:
            return
        store = self._store(project)
        if idx is None:
            store.pop(run.uid, None)
        else:
            store[run.uid] = int(idx)

    def can_jump(self, window, run, global_idx: int | None) -> bool:
        meta = self.metadata(run)
        if meta is None or global_idx is None or not (0 <= global_idx < len(meta["sorted_rows"])):
            return False
        token = meta["pair_tokens"][global_idx] if global_idx < len(meta["pair_tokens"]) else None
        row_1b = int(meta["sorted_rows"][global_idx])
        title, row_0b = _resolve_source_row(getattr(window, "project", None), run, token, row_1b)
        return title is not None and row_0b is not None

    def jump_to_pair(self, window, run, global_idx: int | None) -> bool:
        meta = self.metadata(run)
        if meta is None or global_idx is None or not (0 <= global_idx < len(meta["sorted_rows"])):
            window.status(tr("dumbbell.select.none"))
            return False
        token = meta["pair_tokens"][global_idx] if global_idx < len(meta["pair_tokens"]) else None
        row_1b = int(meta["sorted_rows"][global_idx])
        title, row_0b = _resolve_source_row(getattr(window, "project", None), run, token, row_1b)
        if title is None or row_0b is None:
            window.status(tr("dumbbell.select.unresolvable"))
            return False
        label = str(meta["sorted_labels"][global_idx])
        return _select_worksheet_row(window, title, row_0b, label)


def attach_graph_interactions(window, page, canvas, run) -> None:
    """Attach pair selection, hover full-label tooltip, source-row jump, and window navigation."""
    figure = canvas.figure
    meta = getattr(figure, engine.ATTR_DATA, None)
    if not meta or not figure.axes:
        return
    axes = figure.axes[0]
    total = len(meta["sorted_rows"])

    canvas.setAccessibleName(tr("dumbbell.a11y.name"))
    canvas.setAccessibleDescription(
        tr(
            "dumbbell.a11y.summary",
            start=meta["window_start"],
            end=meta["window_end"],
            total=total,
            first=meta["first_label"],
            second=meta["second_label"],
        )
    )
    canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    page.dumbbell_last_hover = None

    # Selection info banner + dedicated Go to source row button
    info_row = QWidget()
    info_layout = QHBoxLayout(info_row)
    info_layout.setContentsMargins(0, 0, 0, 0)
    info_layout.setSpacing(6)
    banner = QLabel(tr("dumbbell.select.hint"))
    banner.setObjectName("infoBanner")
    banner.setWordWrap(True)
    banner.setMinimumWidth(0)
    banner.setTextFormat(Qt.TextFormat.PlainText)
    banner.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    info_layout.addWidget(banner, 1)

    jump_btn = QPushButton(tr("dumbbell.select.show_row"))
    jump_btn.setObjectName("dumbbellShowRowBtn")
    jump_btn.setAutoDefault(False)
    jump_btn.setEnabled(False)
    info_layout.addWidget(jump_btn, 0)
    page.add(info_row, 0)
    page.dumbbell_banner = banner
    page.dumbbell_show_row_btn = jump_btn

    controller: DumbbellSelectionController = getattr(window, "dumbbell_selection", None) or DumbbellSelectionController(window)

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

    def current_global() -> int | None:
        return controller.selected_index(window.project, run)

    def select_global(global_idx: int | None, *, redraw: bool = True) -> None:
        page.dumbbell_selected = global_idx
        controller.set_selected_index(window.project, run, global_idx)
        s0 = meta["window_start"] - 1
        e0 = meta["window_end"]
        local_y = (global_idx - s0) if (global_idx is not None and s0 <= global_idx < e0) else None
        _highlight_row(figure, local_y)
        resolvable = controller.can_jump(window, run, global_idx)
        jump_btn.setEnabled(resolvable)
        action = getattr(page, "dumbbell_show_row_action", None)
        if action is not None:
            action.setEnabled(resolvable)
        if global_idx is None:
            banner.setText(tr("dumbbell.select.hint"))
        else:
            detail = _pair_detail_text(meta, global_idx)
            if not resolvable:
                detail = f"{detail} — {tr('dumbbell.select.unresolvable')}"
            banner.setText(detail)
            canvas.setAccessibleDescription(detail)
        if redraw:
            canvas.draw_idle()

    def jump() -> bool:
        return controller.jump_to_pair(window, run, current_global())

    page.dumbbell_selected = None
    page.dumbbell_select = select_global
    page.dumbbell_jump = jump
    jump_btn.clicked.connect(lambda _checked=False: jump())
    action = getattr(page, "dumbbell_show_row_action", None)
    if action is not None:
        action.triggered.connect(lambda _checked=False: jump())

    # Optional inline window navigation bar when > 50 pairs or currently windowed
    if total > engine.WINDOW_THRESHOLD or meta["window_count"] < total:
        win_bar = QWidget()
        win_bar.setObjectName("dumbbellWindowBar")
        wb_layout = QHBoxLayout(win_bar)
        wb_layout.setContentsMargins(0, 0, 0, 0)
        wb_layout.setSpacing(6)

        range_lbl = QLabel()
        range_lbl.setObjectName("muted")
        range_lbl.setMinimumWidth(0)
        wb_layout.addWidget(range_lbl)

        start_spin = QSpinBox()
        start_spin.setObjectName("dumbbellGraphWindowStart")
        start_spin.setRange(1, total)
        start_spin.setValue(meta["window_start"])

        count_spin = QSpinBox()
        count_spin.setObjectName("dumbbellGraphWindowCount")
        count_spin.setRange(1, total)
        count_spin.setValue(meta["window_count"])

        btn_first = QPushButton(tr("dumbbell.window.first"))
        btn_prev = QPushButton(tr("dumbbell.window.prev"))
        btn_next = QPushButton(tr("dumbbell.window.next"))
        btn_last = QPushButton(tr("dumbbell.window.last"))
        for b in (btn_first, btn_prev, btn_next, btn_last):
            b.setAutoDefault(False)

        wb_layout.addWidget(QLabel(tr("dumbbell.window.start_label")))
        wb_layout.addWidget(start_spin)
        wb_layout.addWidget(QLabel(tr("dumbbell.window.count_label")))
        wb_layout.addWidget(count_spin)
        wb_layout.addWidget(btn_first)
        wb_layout.addWidget(btn_prev)
        wb_layout.addWidget(btn_next)
        wb_layout.addWidget(btn_last)
        wb_layout.addStretch(1)
        page.add(win_bar, 0)

        def sync_window_ui():
            s, e = meta["window_start"], meta["window_end"]
            range_lbl.setText(tr("dumbbell.window.range", start=s, end=e, total=total))
            start_spin.blockSignals(True)
            count_spin.blockSignals(True)
            try:
                start_spin.setValue(s)
                count_spin.setValue(meta["window_count"])
            finally:
                start_spin.blockSignals(False)
                count_spin.blockSignals(False)
            btn_first.setEnabled(s > 1)
            btn_prev.setEnabled(s > 1)
            btn_next.setEnabled(e < total)
            btn_last.setEnabled(e < total)

        def apply_window(new_start: int, new_count: int):
            s, e, m = engine.set_window(figure, new_start, new_count)
            run.options[engine.WINDOW_START] = s
            run.options[engine.WINDOW_COUNT] = new_count
            sync_window_ui()
            select_global(current_global(), redraw=False)
            canvas.setAccessibleDescription(
                tr("dumbbell.a11y.summary", start=s, end=e, total=total,
                   first=meta["first_label"], second=meta["second_label"])
            )
            canvas.draw_idle()

        btn_first.clicked.connect(lambda: apply_window(1, count_spin.value()))
        btn_prev.clicked.connect(lambda: apply_window(max(1, meta["window_start"] - count_spin.value()), count_spin.value()))
        btn_next.clicked.connect(lambda: apply_window(min(total, meta["window_start"] + count_spin.value()), count_spin.value()))
        btn_last.clicked.connect(lambda: apply_window(max(1, total - count_spin.value() + 1), count_spin.value()))
        start_spin.valueChanged.connect(lambda val: apply_window(val, count_spin.value()))
        count_spin.valueChanged.connect(lambda val: apply_window(start_spin.value(), val))

        page.dumbbell_set_window = apply_window
        page.dumbbell_window_bar = win_bar
        sync_window_ui()

    select_global(current_global(), redraw=False)

    def on_motion(event) -> None:
        if not active():
            return
        local_y = _hit_local_row(meta, axes, event)
        if local_y is None:
            if page.dumbbell_last_hover is not None:
                page.dumbbell_last_hover = None
                canvas.setToolTip("")
                QToolTip.hideText()
            return
        global_idx = (meta["window_start"] - 1) + local_y
        tip = _pair_detail_text(meta, global_idx)
        if page.dumbbell_last_hover != global_idx:
            page.dumbbell_last_hover = global_idx
            canvas.setToolTip(tip)
        gui = getattr(event, "guiEvent", None)
        if gui is not None and hasattr(gui, "globalPosition"):
            where = gui.globalPosition().toPoint()
        else:
            ratio = float(getattr(canvas, "device_pixel_ratio", 1.0) or 1.0)
            where = canvas.mapToGlobal(
                QPoint(int(round((event.x or 0) / ratio)), int(round(canvas.height() - (event.y or 0) / ratio)))
            )
        QToolTip.showText(where, tip, canvas)

    def on_press(event) -> None:
        if event.button != 1 or not active() or getattr(window, "inspector", None) is not None:
            return
        local_y = _hit_local_row(meta, axes, event)
        canvas.setFocus()
        if local_y is not None:
            global_idx = (meta["window_start"] - 1) + local_y
            QTimer.singleShot(0, page, lambda g=global_idx: select_global(g) if active() else None)
            if getattr(event, "dblclick", False):
                QTimer.singleShot(0, page, lambda g=global_idx: controller.jump_to_pair(window, run, g) if active() else None)

    def on_key(event) -> None:
        if not active():
            return
        s0 = meta["window_start"] - 1
        e0 = meta["window_end"] - 1
        cur = current_global()
        if event.key == "down":
            target = s0 if cur is None or cur < s0 or cur >= e0 else cur + 1
            QTimer.singleShot(0, page, lambda g=target: select_global(g) if active() else None)
        elif event.key == "up":
            target = e0 if cur is None or cur <= s0 or cur > e0 else cur - 1
            QTimer.singleShot(0, page, lambda g=target: select_global(g) if active() else None)
        elif event.key == "home":
            QTimer.singleShot(0, page, lambda g=s0: select_global(g) if active() else None)
        elif event.key == "end":
            QTimer.singleShot(0, page, lambda g=e0: select_global(g) if active() else None)
        elif event.key == "escape" and cur is not None:
            QTimer.singleShot(0, page, lambda: select_global(None) if active() else None)
        elif event.key in ("enter", "return") and cur is not None:
            QTimer.singleShot(0, page, lambda: jump() if active() else None)

    ids = (
        canvas.mpl_connect("motion_notify_event", on_motion),
        canvas.mpl_connect("button_press_event", on_press),
        canvas.mpl_connect("key_press_event", on_key),
    )
    callbacks = canvas.figure._canvas_callbacks
    for cid in ids:
        canvas.destroyed.connect(lambda _obj=None, cid=cid: callbacks.disconnect(cid))


def _table_row_target(window, run, view) -> tuple[str | None, int | None, str]:
    model = view.model() if view is not None else None
    frame = getattr(model, "frame", None)
    idx = view.currentIndex() if view is not None else None
    if frame is None or idx is None or not idx.isValid() or idx.row() >= len(frame):
        return None, None, ""
    if "Source row" not in frame.columns:
        return None, None, ""
    row_pos = idx.row()
    tokens = frame.attrs.get(engine.ROWS_ATTR)
    token = tokens[row_pos] if tokens is not None and row_pos < len(tokens) else None
    raw_row = frame["Source row"].iloc[row_pos]
    row_1b = None if pd.isna(raw_row) else int(raw_row)
    label = str(frame["Label"].iloc[row_pos]) if "Label" in frame.columns else str(row_1b or "")
    title, row_0b = _resolve_source_row(getattr(window, "project", None), run, token, row_1b)
    return title, row_0b, label


def attach_result_interactions(window, page, results, run) -> None:
    """Double-click or Go to source row on Pairs/Skipped jumps to the exact worksheet row."""
    action = getattr(page, "dumbbell_show_row_action", None)

    def current_view():
        return results.tabs.currentWidget()

    def sync_enabled(*_args):
        if action is None:
            return
        title, row_0b, _label = _table_row_target(window, run, current_view())
        action.setEnabled(title is not None and row_0b is not None)

    def jump_current():
        title, row_0b, label = _table_row_target(window, run, current_view())
        if title is None or row_0b is None:
            window.status(tr("dumbbell.select.unresolvable"))
            return False
        return _select_worksheet_row(window, title, row_0b, label)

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
    page.dumbbell_jump_result = jump_current
    sync_enabled()


def _jump_from_view(window, run, view) -> bool:
    title, row_0b, label = _table_row_target(window, run, view)
    if title is None or row_0b is None:
        window.status(tr("dumbbell.select.unresolvable"))
        return False
    return _select_worksheet_row(window, title, row_0b, label)


__all__ = [
    "DumbbellDialogEditor",
    "DumbbellSelectionController",
    "attach",
    "attach_graph_interactions",
    "attach_result_interactions",
    "message",
    "page_specs",
]
