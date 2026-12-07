"""Set intersections (UpSet) Qt dialog editors, validation binding, hover/a11y, selection, and worksheet navigation."""
from __future__ import annotations

from bisect import bisect_left
import re
from weakref import WeakKeyDictionary

from matplotlib.colors import to_rgba
from matplotlib.patches import Rectangle
import numpy as np
from PySide6.QtCore import QItemSelection, QItemSelectionModel, QItemSelectionRange, QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from analisi import set_intersections as engine
from analisi.i18n import tr, translate_message, ui
from analisi.set_intersections import (
    ATTR_DATA,
    ERROR_PREFIX,
    INCLUDE_EMPTY,
    MAX_COMBINATIONS,
    MAX_SETS,
    METHOD,
    MIN_SETS,
    ROW_ID,
    SETS,
    check_options,
    format_accessible_summary,
    format_intersection_tooltip,
    format_set_tooltip,
    frame_snapshot_signature,
    normalize_options,
)
from analisi.worksheet_row_identity import current_spans, rows_of

from . import theme

_COLUMN_ERR_RE = re.compile(r'column "([^"]+)"|colonna «([^»]+)»')


def _is_saving_canvas(artist) -> bool:
    figure = artist.get_figure(root=True)
    canvas = figure.canvas if figure is not None else None
    return bool(canvas is not None and canvas.is_saving())


class _TransientHighlightRect(Rectangle):
    """Screen-only selection highlight rectangle; omitted during SVG/PDF/PNG/layout exports."""

    def draw(self, renderer):
        if _is_saving_canvas(self):
            return
        super().draw(renderer)


class _ReorderList(QListWidget):
    """Checkable list with Alt+Up/Down keyboard reordering and clean Enter/Tab dialog semantics."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def keyPressEvent(self, event):
        if (event.modifiers() & Qt.KeyboardModifier.AltModifier) and event.key() in (
            Qt.Key.Key_Up,
            Qt.Key.Key_Down,
        ):
            self.owner.move(-1 if event.key() == Qt.Key.Key_Up else 1)
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)


class SetOrderEditor(QWidget):
    """Ordered, checkable selector for 3–12 distinct binary set columns."""

    changed = Signal()

    def __init__(self, columns, saved):
        super().__init__()
        self._columns = [str(name) for name in columns]
        chosen = [str(name) for name in (saved or ())]

        self.list = _ReorderList(self)
        self.list.setObjectName("setIntersectionsSetsList")
        self.list.setAccessibleName(tr("set_intersections.field.sets"))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMinimumWidth(160)
        self.list.setMaximumHeight(max(108, min(196, 22 * max(len(self._columns), 4) + 8)))
        self.setFocusProxy(self.list)

        ordered = list(dict.fromkeys([*chosen, *self._columns]))
        chosen_set = set(chosen)
        for name in ordered:
            item = QListWidgetItem(name)
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(Qt.CheckState.Checked if name in chosen_set else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

        self.up = QPushButton(tr("set_intersections.order.up"))
        self.down = QPushButton(tr("set_intersections.order.down"))
        self.reverse = QPushButton(tr("set_intersections.order.reverse"))
        buttons = QVBoxLayout()
        buttons.setSpacing(4)
        for button, step in ((self.up, -1), (self.down, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, delta=step: self.move(delta))
            buttons.addWidget(button)
        self.reverse.setAutoDefault(False)
        self.reverse.clicked.connect(self.reverse_order)
        buttons.addWidget(self.reverse)
        buttons.addStretch()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.list, 1, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(buttons)

        self.list.currentRowChanged.connect(self._sync_buttons)
        self.list.itemChanged.connect(self._on_item_changed)
        self._sync_buttons()

    def _on_item_changed(self, *_args):
        self._sync_buttons()
        self.changed.emit()

    def values(self) -> list[str]:
        return [
            self.list.item(row).text()
            for row in range(self.list.count())
            if self.list.item(row).checkState() == Qt.CheckState.Checked
        ]

    def set_values(self, names) -> None:
        wanted = [str(name) for name in names]
        current = [self.list.item(row).text() for row in range(self.list.count())]
        ordered = list(dict.fromkeys([*wanted, *current]))
        wanted_set = set(wanted)
        self.list.blockSignals(True)
        self.list.clear()
        for name in ordered:
            item = QListWidgetItem(name)
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(Qt.CheckState.Checked if name in wanted_set else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self.list.blockSignals(False)
        self.list.setCurrentRow(0 if ordered else -1)
        self._sync_buttons()
        self.changed.emit()

    def move(self, step: int) -> None:
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not (0 <= target < self.list.count()):
            return
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self._sync_buttons()
        self.changed.emit()

    def reverse_order(self) -> None:
        checked_rows = [
            self.list.takeItem(r)
            for r in range(self.list.count() - 1, -1, -1)
            if self.list.item(r).checkState() == Qt.CheckState.Checked
        ]
        if len(checked_rows) <= 1:
            for item in reversed(checked_rows):
                self.list.insertItem(0, item)
            return
        unchecked_rows = [self.list.takeItem(0) for _ in range(self.list.count())]
        self.list.blockSignals(True)
        for item in checked_rows:
            self.list.addItem(item)
        for item in unchecked_rows:
            self.list.addItem(item)
        self.list.blockSignals(False)
        if self.list.count():
            self.list.setCurrentRow(0)
        self._sync_buttons()
        self.changed.emit()

    def focus_problem(self, error=None, field=None) -> bool:
        if error is not None:
            col = None
            details = getattr(error, "details", None)
            if isinstance(details, dict):
                col = details.get("column")
            if col is None:
                m = _COLUMN_ERR_RE.search(str(error))
                if m:
                    col = m.group(1) or m.group(2)
            if col:
                for row in range(self.list.count()):
                    if self.list.item(row).text() == col:
                        self.list.setCurrentRow(row)
                        break
        self.list.setFocus()
        return True

    def _sync_buttons(self, *_args) -> None:
        row = self.list.currentRow()
        count = self.list.count()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < count - 1)
        self.reverse.setEnabled(len(self.values()) > 1)


class SetIntersectionsBinding:
    """Connect Sets, Row label, Max combinations, and Include empty fields in AnalysisDialog."""

    def __init__(self, dialog, pages: dict, saved: dict):
        self.dialog = dialog
        self.sets_editor: SetOrderEditor = dialog.controls[SETS][1]
        self.row_id_box: QComboBox = dialog.controls[ROW_ID][1]
        self.max_box: QComboBox = dialog.controls[MAX_COMBINATIONS][1]
        self.empty_box = dialog.controls[INCLUDE_EMPTY][1]

        for field in (SETS, MAX_COMBINATIONS):
            dialog.rows[field][2].setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for box in (self.row_id_box, self.max_box):
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

        self.sets_editor.changed.connect(lambda: dialog.clear_field_error(SETS))
        self.row_id_box.currentIndexChanged.connect(lambda _v=None: dialog.clear_field_error(ROW_ID))
        self.max_box.currentIndexChanged.connect(lambda _v=None: dialog.clear_field_error(MAX_COMBINATIONS))
        self.empty_box.toggled.connect(lambda _v=None: dialog.clear_field_error(INCLUDE_EMPTY))

        data_note = QLabel(tr("set_intersections.note.data", min=MIN_SETS, max=MAX_SETS))
        data_note.setObjectName("infoBanner")
        data_note.setWordWrap(True)
        pages["variables"].addRow(data_note)

        opt_note = QLabel(tr("set_intersections.note.options"))
        opt_note.setObjectName("infoBanner")
        opt_note.setWordWrap(True)
        pages["options"].addRow(opt_note)

    def canonical(self, options: dict) -> dict:
        return normalize_options(options)

    def check(self, options: dict) -> None:
        check_options(self.dialog.data, options)

    def message(self, error) -> str:
        return translate_message(str(error), ERROR_PREFIX, convert={"field": ui})


def attach(dialog, pages: dict, saved: dict):
    """Attach the Set intersections binding when ``dialog.method`` is ``Set intersections``."""
    return SetIntersectionsBinding(dialog, pages, saved) if dialog.method == METHOD else None


def _tokens_for_positions(spans, positions: np.ndarray) -> list[str]:
    """Resolve immutable worksheet row tokens for 0-based positions from ``spans``."""
    if len(positions) == 0 or not spans:
        return []
    starts = np.empty(len(spans), dtype=np.int64)
    firsts = np.empty(len(spans), dtype=np.int64)
    origins: list[str] = []
    offset = 0
    for idx, (origin, first, count) in enumerate(spans):
        starts[idx] = offset
        firsts[idx] = first
        origins.append(origin)
        offset += count
    out: list[str] = []
    starts_list = starts.tolist()
    for pos in positions.tolist():
        s_idx = bisect_left(starts_list, pos + 1) - 1
        if 0 <= s_idx < len(origins):
            out.append(f"{origins[s_idx]}:{firsts[s_idx] + (pos - starts_list[s_idx])}")
    return out


def _hit_test(meta: dict, figure, event) -> tuple[str, dict] | None:
    """Return ('bar', plotted_dict), ('matrix', plotted_dict), or ('set', set_dict), or None."""
    axes = figure.axes
    if len(axes) < 3 or event.xdata is None or event.ydata is None:
        return None
    ax_bar, ax_mat, ax_set = axes[0], axes[1], axes[2]
    x, y = float(event.xdata), float(event.ydata)
    plotted = meta.get("plotted", ())
    k = len(meta.get("sets", ()))
    m = len(plotted)

    if event.inaxes is ax_bar and m > 0:
        idx = int(round(x))
        if 0 <= idx < m and abs(x - idx) <= 0.42:
            rec = plotted[idx]
            if 0.0 <= y <= max(float(rec["count"]), 0.05):
                return "bar", rec
        return None

    if event.inaxes is ax_mat and m > 0 and k > 0:
        col_idx = int(round(x))
        row_idx = int(round(y))
        if 0 <= col_idx < m and 0 <= row_idx < k and abs(x - col_idx) <= 0.45:
            return "matrix", plotted[col_idx]
        return None

    if event.inaxes is ax_set and k > 0:
        row_idx = int(round(y))
        sets_meta = meta.get("sets_meta", ())
        if 0 <= row_idx < len(sets_meta) and abs(y - row_idx) <= 0.42 and x >= 0.0:
            return "set", sets_meta[row_idx]
    return None


class SetIntersectionsSelectionController:
    """Session-only selected intersection state keyed by set membership identity and live row linking."""

    def __init__(self, host=None):
        self.host = host
        self._selected: WeakKeyDictionary = WeakKeyDictionary()

    def _map(self, project) -> dict[str, tuple[frozenset[str], frozenset[str]]]:
        store = self._selected.get(project)
        if store is None:
            store = {}
            self._selected[project] = store
        return store

    @staticmethod
    def _metadata(run):
        result = getattr(run, "result", None)
        return getattr(result.figure, ATTR_DATA, None) if result is not None else None

    @staticmethod
    def _universe(meta) -> frozenset[str]:
        return frozenset(meta.get("sets", ()))

    def get_selected_intersection(self, project, run) -> int | None:
        if project is None or run is None:
            return None
        stored = self._selected.get(project, {}).get(run.uid)
        if stored is None:
            return None
        meta = self._metadata(run)
        if meta:
            universe, active_sets = stored
            if self._universe(meta) == universe:
                for item in meta.get("plotted", ()):
                    if item["active_frozenset"] == active_sets:
                        return int(item["plot_idx"])
        self._map(project).pop(run.uid, None)
        return None

    def set_selected_intersection(self, project, run, plot_idx: int | None) -> None:
        if project is None or run is None:
            return
        store = self._map(project)
        meta = self._metadata(run) if plot_idx is not None else None
        plotted = meta.get("plotted", ()) if meta else ()
        if meta and 0 <= plot_idx < len(plotted):
            item = plotted[plot_idx]
            store[run.uid] = (self._universe(meta), item["active_frozenset"])
        else:
            store.pop(run.uid, None)

    @staticmethod
    def resolve_source_dataset(project, run):
        if project is None or run is None or getattr(run, "source", None) is not None:
            return None, None
        title = getattr(run, "title", None)
        if title and title in project.tables:
            return title, project.tables[title]
        return None, None

    def show_rows_in_worksheet(
        self,
        window,
        run,
        plot_idx: int | None = None,
        *,
        table_idx: int | None = None,
    ) -> tuple[bool, str]:
        """Select exact visible source rows of the chosen intersection in the live source worksheet."""
        if plot_idx is None and table_idx is None:
            msg = tr("set_intersections.select.no_selection")
            window.status(msg)
            return False, msg

        project = getattr(window, "project", None)
        source_title, dataset = self.resolve_source_dataset(project, run)
        if dataset is None or source_title is None:
            msg = tr("set_intersections.select.sheet_missing")
            window.status(msg)
            return False, msg

        result = getattr(run, "result", None)
        figure = getattr(result, "figure", None) if result is not None else None
        meta = getattr(figure, ATTR_DATA, None) if figure is not None else None
        if (
            meta is None
            or getattr(run, "calculation_error", None)
            or (project is not None and project.frozen(run))
        ):
            msg = tr("set_intersections.select.stale")
            window.status(msg)
            return False, msg

        sets = tuple(meta.get("sets") or ())
        row_id_col = meta.get("row_id_col")
        live_frame = dataset.frame(mask_excluded=True)
        if any(col not in live_frame.columns for col in sets) or (
            row_id_col is not None and row_id_col not in live_frame.columns
        ):
            msg = tr("set_intersections.select.stale")
            window.status(msg)
            return False, msg

        live_sig = frame_snapshot_signature(live_frame, sets, row_id_col)
        if live_sig != meta.get("snapshot_sig"):
            msg = tr("set_intersections.select.stale")
            window.status(msg)
            return False, msg

        if table_idx is not None:
            records = meta.get("all_intersections", ())
            chosen_idx = table_idx
        else:
            records = meta.get("plotted", ())
            chosen_idx = plot_idx

        if chosen_idx is None or not (0 <= chosen_idx < len(records)):
            msg = tr("set_intersections.select.no_selection")
            window.status(msg)
            return False, msg

        rec = records[chosen_idx]
        label = rec["label"]
        sorted_positions = meta.get("sorted_positions")
        pos_start = int(rec["pos_start"])
        pos_count = int(rec["pos_count"])
        positions = (
            sorted_positions[pos_start : pos_start + pos_count]
            if sorted_positions is not None and pos_count > 0
            else np.zeros(0, dtype=np.int32)
        )

        source_spans = meta.get("source_spans")
        live_spans = current_spans(dataset.raw)
        if source_spans is not None and live_spans is not None and len(positions):
            tokens = _tokens_for_positions(source_spans, positions)
            resolved = [int(r) for r in rows_of(live_spans, tokens) if r is not None]
        else:
            n_rows = len(dataset.raw)
            resolved = [int(r) for r in positions.tolist() if 0 <= int(r) < n_rows]

        # Preserve physical worksheet order (sorted ascending without duplicates)
        live_rows = sorted(set(resolved))
        if not live_rows:
            msg = tr("set_intersections.select.rows_missing", sheet=source_title)
            window.status(msg)
            return False, msg

        row_filter = getattr(window, "row_filter", None)
        hidden_count = 0
        if row_filter is not None and project is not None:
            mask = row_filter.active_mask(project, dataset)
            if mask is not None:
                visible_rows = [r for r in live_rows if r < len(mask) and bool(mask[r])]
                hidden_count = len(live_rows) - len(visible_rows)
            else:
                visible_rows = live_rows
        else:
            visible_rows = live_rows

        if not visible_rows:
            msg = tr("set_intersections.select.rows_hidden", sheet=source_title)
            window.status(msg)
            return False, msg

        if getattr(window, "selected", None) != ("data", source_title) or getattr(window, "sheet", None) is None:
            window.show_sheet("data", source_title)

        sheet = getattr(window, "sheet", None)
        if sheet is None:
            msg = tr("set_intersections.select.sheet_missing")
            window.status(msg)
            return False, msg

        model = sheet.model()
        col_count = max(1, model.columnCount())
        cols = [str(c) for c in model.frame.columns]
        target_col = None
        preferred_cols = [*( [row_id_col] if row_id_col else [] ), *sets]
        for col_name in preferred_cols:
            if col_name in cols:
                idx = cols.index(col_name)
                if not sheet.isColumnHidden(idx):
                    target_col = idx
                    break
        if target_col is None:
            target_col = next((c for c in range(col_count) if not sheet.isColumnHidden(c)), 0)

        selection = QItemSelection()
        start = prev = visible_rows[0]
        for row in visible_rows[1:]:
            if row == prev + 1:
                prev = row
            else:
                selection.append(QItemSelectionRange(model.index(start, 0), model.index(prev, col_count - 1)))
                start = prev = row
        selection.append(QItemSelectionRange(model.index(start, 0), model.index(prev, col_count - 1)))

        sel_model = sheet.selectionModel()
        sel_model.select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        first_idx = model.index(visible_rows[0], target_col)
        sel_model.setCurrentIndex(first_idx, QItemSelectionModel.SelectionFlag.NoUpdate)
        sheet.scrollTo(first_idx, QAbstractItemView.ScrollHint.PositionAtCenter)
        window.cell_changed(sheet.currentIndex())
        sheet.setFocus()

        if hidden_count:
            msg = tr(
                "set_intersections.select.done_partial_hidden",
                count=len(visible_rows),
                label=label,
                sheet=source_title,
                hidden=hidden_count,
            )
        else:
            msg = tr("set_intersections.select.done", count=len(visible_rows), label=label, sheet=source_title)
        window.status(msg)
        return True, msg


def _clear_transient_highlights(figure) -> None:
    existing = getattr(figure, "_trama_set_intersections_highlights", ())
    for artist in existing:
        try:
            artist.remove()
        except Exception:
            pass
    figure._trama_set_intersections_highlights = ()


def _apply_intersection_highlight(figure, meta: dict, plot_idx: int | None) -> dict | None:
    _clear_transient_highlights(figure)
    if plot_idx is None or len(figure.axes) < 2:
        return None
    plotted = meta.get("plotted", ())
    if not (0 <= plot_idx < len(plotted)):
        return None
    rec = plotted[plot_idx]
    ax_bar, ax_mat = figure.axes[0], figure.axes[1]
    k = len(meta.get("sets", ()))
    m = len(plotted)

    accent = theme.T["accent"]
    edge = theme.T["text"]
    bar_width = 0.68 if m <= 24 else 0.72
    created: list = []

    bar_overlay = _TransientHighlightRect(
        (float(plot_idx) - 0.5 * bar_width, 0.0),
        bar_width,
        float(rec["count"]),
        facecolor=to_rgba(accent, 0.32),
        edgecolor=accent,
        linewidth=2.2,
        zorder=4.5,
    )
    ax_bar.add_patch(bar_overlay)
    created.append(bar_overlay)

    mat_overlay = _TransientHighlightRect(
        (float(plot_idx) - 0.45, -0.48),
        0.90,
        float(k) - 0.04,
        facecolor=to_rgba(accent, 0.14),
        edgecolor=edge,
        linewidth=1.5,
        zorder=1.2,
    )
    ax_mat.add_patch(mat_overlay)
    created.append(mat_overlay)

    figure._trama_set_intersections_highlights = tuple(created)
    return rec


def _format_selected_banner(meta: dict, rec: dict) -> str:
    sorted_positions = meta.get("sorted_positions")
    pos_start = int(rec["pos_start"])
    pos_count = int(rec["pos_count"])
    if sorted_positions is not None and pos_count > 0:
        pos_slice = sorted_positions[pos_start : pos_start + pos_count]
        preview_list = rec.get("preview_rows", ())
        if preview_list:
            rows = ", ".join(str(r) for r in preview_list[:10])
        else:
            rows = ", ".join(str(int(p) + 1) for p in pos_slice[:10].tolist())
        if pos_count > len(preview_list[:10]) and pos_count > 10:
            rows += f", … (+{pos_count - 10})"
        elif pos_count > 6 and len(preview_list) <= 6:
            rows += f", … (+{pos_count - len(preview_list)})"
    else:
        rows = "—"
    return tr(
        "set_intersections.select.detail",
        label=rec["label"],
        mask=rec["mask"],
        count=f"{rec['count']:,}",
        pct=f"{rec['percent']:.4g}%",
        n_rows=f"{rec['count']:,}",
        rows=rows,
    )


def attach_graph_interactions(window, page, canvas, run) -> None:
    """Attach hover tooltip/a11y, bar/matrix/combo/keyboard selection, and Show rows in worksheet."""
    figure = canvas.figure
    meta = getattr(figure, ATTR_DATA, None)
    if not meta or not figure.axes:
        return

    default_a11y = format_accessible_summary(meta)
    canvas.setAccessibleDescription(default_a11y)
    page.set_intersections_last_hover = None

    banner_widget = QWidget()
    banner_row = QHBoxLayout(banner_widget)
    banner_row.setContentsMargins(0, 0, 0, 0)
    banner_row.setSpacing(6)
    detail_banner = QLabel(tr("set_intersections.select.hint"))
    detail_banner.setObjectName("infoBanner")
    detail_banner.setWordWrap(True)
    detail_banner.setTextFormat(Qt.TextFormat.PlainText)
    banner_row.addWidget(detail_banner, 1)

    show_rows_btn = QPushButton(tr("set_intersections.select.show_rows"))
    show_rows_btn.setObjectName("setIntersectionsShowRowsBtn")
    show_rows_btn.setAutoDefault(False)
    banner_row.addWidget(show_rows_btn)
    page.add(banner_widget, 0)
    page.set_intersections_detail_banner = detail_banner
    page.set_intersections_show_rows_btn = show_rows_btn

    combo = QComboBox()
    combo.setObjectName("setIntersectionsSelectCombo")
    combo.setAccessibleName(tr("set_intersections.select.label"))
    combo.setMinimumContentsLength(20)
    combo.addItem(tr("set_intersections.select.none"), None)
    for item in meta.get("plotted", ()):
        combo.addItem(f"{item['label']} ({item['count']:,})", int(item["plot_idx"]))
    tools = getattr(window, "plot_tools", None)
    if tools is not None:
        tools.addSeparator()
        tools.addWidget(combo)
    page.set_intersections_combo = combo

    controller: SetIntersectionsSelectionController | None = getattr(window, "set_intersections_selection", None)

    def active(*, allow_mode: bool = False) -> bool:
        return (
            window.page is page
            and window.selected is not None
            and window.selected[0] == "graph"
            and 0 <= window.selected[1] < len(window.project.runs)
            and window.project.runs[window.selected[1]] is run
            and window.gallery is None
            and window.job is None
            and not window.table_move.active
            and (allow_mode or window.plot_tools is None or not window.plot_tools.mode)
            and not (window.drawing.controller and window.drawing.controller.mode)
        )

    def select_intersection(plot_idx: int | None, *, redraw: bool = True) -> None:
        if controller is not None:
            controller.set_selected_intersection(window.project, run, plot_idx)
        info = _apply_intersection_highlight(figure, meta, plot_idx)
        if info is None:
            detail_banner.setText(tr("set_intersections.select.hint"))
            show_rows_btn.setEnabled(False)
            if hasattr(page, "set_intersections_show_rows_action"):
                page.set_intersections_show_rows_action.setEnabled(False)
            canvas.setAccessibleDescription(default_a11y)
        else:
            detail_banner.setText(_format_selected_banner(meta, info))
            show_rows_btn.setEnabled(True)
            if hasattr(page, "set_intersections_show_rows_action"):
                page.set_intersections_show_rows_action.setEnabled(True)
            canvas.setAccessibleDescription(format_accessible_summary(meta, active_intersection=info))

        combo.blockSignals(True)
        try:
            if plot_idx is None:
                combo.setCurrentIndex(0)
            else:
                pos = combo.findData(int(plot_idx))
                if pos >= 0:
                    combo.setCurrentIndex(pos)
        finally:
            combo.blockSignals(False)
        if redraw:
            canvas.draw_idle()

    page.set_intersections_select = select_intersection

    def trigger_show_rows() -> None:
        current_idx = (
            controller.get_selected_intersection(window.project, run)
            if controller is not None
            else combo.currentData()
        )
        if controller is not None:
            controller.show_rows_in_worksheet(window, run, current_idx)

    show_rows_btn.clicked.connect(trigger_show_rows)
    if hasattr(page, "set_intersections_show_rows_action"):
        page.set_intersections_show_rows_action.triggered.connect(lambda _c=False: trigger_show_rows())

    combo.currentIndexChanged.connect(lambda _idx: select_intersection(combo.currentData(), redraw=True))

    saved_sel = controller.get_selected_intersection(window.project, run) if controller is not None else None
    select_intersection(saved_sel, redraw=False)

    def on_motion(event) -> None:
        if not active():
            return
        hit = _hit_test(meta, figure, event)
        if hit is None:
            if page.set_intersections_last_hover is not None:
                page.set_intersections_last_hover = None
                canvas.setToolTip("")
                QToolTip.hideText()
            return
        kind, rec = hit
        if kind == "set":
            key = ("set", rec["set_idx"])
            tip = format_set_tooltip(rec)
            a11y = format_accessible_summary(meta, active_set=rec)
        else:
            key = ("comb", rec["plot_idx"])
            tip = format_intersection_tooltip(rec, row_id_col=meta.get("row_id_col"))
            a11y = format_accessible_summary(meta, active_intersection=rec)
        if page.set_intersections_last_hover != key or canvas.toolTip() != tip:
            page.set_intersections_last_hover = key
            canvas.setToolTip(tip)
            canvas.setAccessibleDescription(a11y)
        gui = getattr(event, "guiEvent", None)
        if gui is not None and hasattr(gui, "globalPosition"):
            global_pos = gui.globalPosition().toPoint()
        else:
            dpr = float(getattr(canvas, "device_pixel_ratio", 1.0) or 1.0)
            lx = int(round(float(event.x) / dpr)) if event.x is not None else 0
            ly = int(round(canvas.height() - (float(event.y) / dpr))) if event.y is not None else 0
            global_pos = canvas.mapToGlobal(QPoint(lx, ly))
        QToolTip.showText(global_pos, tip, canvas)

    def on_press(event) -> None:
        if event.button != 1 or not active() or getattr(window, "inspector", None) is not None:
            return
        hit = _hit_test(meta, figure, event)
        if hit is not None and hit[0] in ("bar", "matrix"):
            plot_idx = int(hit[1]["plot_idx"])
            QTimer.singleShot(0, page, lambda idx=plot_idx: select_intersection(idx) if active() else None)
        elif hit is None and controller is not None and controller.get_selected_intersection(window.project, run) is not None:
            QTimer.singleShot(0, page, lambda: select_intersection(None) if active() else None)

    def on_key(event) -> None:
        if not active():
            return
        plotted = meta.get("plotted", ())
        if event.key == "escape" and controller is not None:
            if controller.get_selected_intersection(window.project, run) is not None:
                QTimer.singleShot(0, page, lambda: select_intersection(None) if active() else None)
        elif event.key in ("left", "right") and plotted:
            cur = controller.get_selected_intersection(window.project, run) if controller is not None else combo.currentData()
            if cur is None:
                nxt = 0 if event.key == "right" else len(plotted) - 1
            else:
                delta = 1 if event.key == "right" else -1
                nxt = max(0, min(len(plotted) - 1, int(cur) + delta))
            QTimer.singleShot(0, page, lambda idx=nxt: select_intersection(idx) if active() else None)

    motion_cid = canvas.mpl_connect("motion_notify_event", on_motion)
    press_cid = canvas.mpl_connect("button_press_event", on_press)
    key_cid = canvas.mpl_connect("key_press_event", on_key)
    callbacks = canvas.figure._canvas_callbacks
    canvas.destroyed.connect(lambda: callbacks.disconnect(motion_cid))
    canvas.destroyed.connect(lambda: callbacks.disconnect(press_cid))
    canvas.destroyed.connect(lambda: callbacks.disconnect(key_cid))


def attach_result_interactions(window, page, results, run) -> None:
    """Connect Intersections result-table row selection to 'Show rows in worksheet'."""
    result = getattr(run, "result", None)
    if result is None or result.figure is None:
        return
    meta = getattr(result.figure, ATTR_DATA, None)
    if not meta:
        return
    table_keys = list(result.tables)
    try:
        inter_tab_idx = table_keys.index(engine.INTERSECTIONS_SHEET)
    except ValueError:
        return
    inter_view = results.tabs.widget(inter_tab_idx)
    controller: SetIntersectionsSelectionController | None = getattr(window, "set_intersections_selection", None)
    all_recs = meta.get("all_intersections", ())
    n_recs = len(all_recs)

    def selected_table_idx() -> int | None:
        if inter_view is None or results.tabs.currentIndex() != inter_tab_idx:
            return None
        sel_model = inter_view.selectionModel() if hasattr(inter_view, "selectionModel") else None
        if sel_model is not None:
            rows = sel_model.selectedRows()
            if rows:
                r = rows[0].row()
                return r if 0 <= r < n_recs else None
            selected_idxs = sel_model.selectedIndexes()
            if selected_idxs:
                r = selected_idxs[0].row()
                return r if 0 <= r < n_recs else None
        cur = inter_view.currentIndex() if hasattr(inter_view, "currentIndex") else None
        if cur is not None and cur.isValid() and 0 <= cur.row() < n_recs:
            return cur.row()
        return None

    def sync_action(*_args) -> None:
        idx = selected_table_idx()
        if hasattr(page, "set_intersections_show_rows_action"):
            page.set_intersections_show_rows_action.setEnabled(idx is not None)
        if controller is not None and idx is not None and results.tabs.currentIndex() == inter_tab_idx:
            rec = all_recs[idx]
            # If the table row is also plotted on the graph, keep the graph selection synced too.
            plotted_idx = next(
                (p["plot_idx"] for p in meta.get("plotted", ()) if p["mask"] == rec["mask"]),
                None,
            )
            if plotted_idx is not None:
                controller.set_selected_intersection(window.project, run, plotted_idx)

    def show_selected() -> None:
        if controller is None:
            return
        idx = selected_table_idx()
        if idx is None and results.tabs.currentIndex() == inter_tab_idx and n_recs > 0:
            cur = inter_view.currentIndex() if hasattr(inter_view, "currentIndex") else None
            if cur is not None and cur.isValid() and 0 <= cur.row() < n_recs:
                idx = cur.row()
        controller.show_rows_in_worksheet(window, run, table_idx=idx)

    if hasattr(page, "set_intersections_show_rows_action"):
        page.set_intersections_show_rows_action.triggered.connect(lambda _c=False: show_selected())

    if inter_view is not None:
        sel_model = inter_view.selectionModel() if hasattr(inter_view, "selectionModel") else None
        if sel_model is not None:
            sel_model.selectionChanged.connect(sync_action)
            sel_model.currentChanged.connect(sync_action)
        if hasattr(inter_view, "doubleClicked"):
            inter_view.doubleClicked.connect(
                lambda index: controller.show_rows_in_worksheet(window, run, table_idx=index.row())
                if controller is not None and index.isValid() and 0 <= index.row() < n_recs
                else None
            )
    results.tabs.currentChanged.connect(sync_action)
    sync_action()
