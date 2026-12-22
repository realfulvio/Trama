"""Scatter plot with marginal histograms in Classic Qt: dialog binding, bar selection, and source navigation."""
from __future__ import annotations

from weakref import WeakKeyDictionary

from matplotlib.colors import to_rgba
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np
from PySide6.QtCore import (
    QAbstractTableModel, QEvent, QItemSelection, QItemSelectionModel, QItemSelectionRange,
    QModelIndex, QObject, QSignalBlocker, Qt, QTimer,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QTableView, QVBoxLayout, QWidget,
)

from analisi import marginal_scatter as engine
from analisi.i18n import tr, translate_message, ui
from analisi.marginal_scatter import (
    ATTR_DATA, BINS_X, BINS_Y, METHOD, PAIRS_SHEET, X_BINS_SHEET, Y_BINS_SHEET,
    bar_record, check_options, format_accessible_summary, format_number,
    frame_snapshot_signature, normalize_options,
)
from analisi.worksheet_row_identity import current_spans, rows_of, token_at

from . import theme
from .models import display as format_display_value

MAX_HIGHLIGHT_POINTS = 5_000


def _saving(artist) -> bool:
    figure = artist.get_figure(root=True)
    canvas = figure.canvas if figure is not None else None
    return bool(canvas is not None and canvas.is_saving())


class _BarHighlight(Rectangle):
    """Screen-only outline and tint for the selected marginal bar (omitted from saved exports/layouts)."""

    def draw(self, renderer):
        if _saving(self):
            return
        super().draw(renderer)


class _PointHighlightLine(Line2D):
    """Screen-only highlight overlay for points belonging to the selected bar."""

    def draw(self, renderer):
        if _saving(self):
            return
        super().draw(renderer)


class MarginalScatterBinding:
    """Notes, field-error clearing, and validation for Marginal Scatter in AnalysisDialog."""

    def __init__(self, dialog, pages: dict, saved: dict):
        self.dialog = dialog
        for field in (engine.X, engine.Y, engine.BINS_X, engine.BINS_Y, engine.SCALE,
                      engine.POINT_MARKER, engine.POINT_SIZE, engine.BAR_STYLE):
            if field in dialog.rows:
                dialog.rows[field][2].setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for field in (engine.X, engine.Y, engine.ROW_ID, engine.BINS_X, engine.BINS_Y, engine.SCALE,
                      engine.SHOW_X, engine.SHOW_Y, engine.POINT_MARKER, engine.POINT_SIZE,
                      engine.POINT_COLOR, engine.BAR_COLOR, engine.BAR_STYLE):
            control = dialog.controls.get(field)
            widget = control[1] if control else None
            if widget is None:
                continue
            for sig_name in ("currentIndexChanged", "valueChanged", "toggled", "changed", "textEdited"):
                sig = getattr(widget, sig_name, None)
                if sig is not None:
                    sig.connect(lambda *_a, name=field: dialog.clear_field_error(name))
                    break

        data_note = QLabel(tr("marginal_scatter.note.data"))
        data_note.setObjectName("infoBanner")
        data_note.setWordWrap(True)
        pages["variables"].addRow(data_note)

        options_note = QLabel(tr("marginal_scatter.note.options"))
        options_note.setObjectName("infoBanner")
        options_note.setWordWrap(True)
        pages["options"].addRow(options_note)

    def canonical(self, options: dict) -> dict:
        return normalize_options(options)

    def check(self, options: dict) -> None:
        check_options(self.dialog.data, options)

    def message(self, error) -> str:
        return translate_message(str(error), engine.ERROR_PREFIX, convert={"field": ui})


def attach(dialog, pages: dict, saved: dict):
    return MarginalScatterBinding(dialog, pages, saved) if dialog.method == METHOD else None


# == live row resolution & virtual row model ===========================================================

def _resolve_live_rows(dataset, meta: dict, source_positions: np.ndarray) -> tuple[list[int | None], bool]:
    """Map stored 0-based source positions to current live 0-based worksheet rows (following reordering)."""
    spans = meta.get("source_spans")
    if dataset is None:
        return [int(p) for p in source_positions.tolist()], False
    live_spans = current_spans(dataset.raw)
    if spans is not None and live_spans is not None and live_spans != spans:
        tokens = [token_at(spans, int(p) + 1) for p in source_positions.tolist()]
        resolved = rows_of(live_spans, tokens)
        return [None if r is None else int(r) for r in resolved], True
    n_live = len(dataset.raw)
    return [int(p) if 0 <= int(p) < n_live else None for p in source_positions.tolist()], False


class SelectedBarRowsModel(QAbstractTableModel):
    """Virtual read-only table model for all rows of the selected marginal bar (O(1) memory for 50k rows)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._meta: dict | None = None
        self._pair_indices: np.ndarray = np.empty(0, dtype=np.int64)
        self._live_rows: list[int | None] | None = None
        self._has_id: bool = False
        self._x_name: str = "X"
        self._y_name: str = "Y"

    def bind(self, meta: dict | None, record: dict | None, *, dataset=None) -> None:
        self.beginResetModel()
        try:
            self._meta = meta
            if meta is None or record is None or record["n"] == 0:
                self._pair_indices = np.empty(0, dtype=np.int64)
                self._live_rows = None
                self._has_id = bool(meta and meta.get("valid_ids") is not None)
                self._x_name = str(meta["x_col"]) if meta else "X"
                self._y_name = str(meta["y_col"]) if meta else "Y"
                return
            self._has_id = meta.get("valid_ids") is not None
            self._x_name = str(meta["x_col"])
            self._y_name = str(meta["y_col"])
            pair_idx = record["pair_indices"]
            positions = record["positions"]
            spans = meta.get("source_spans")
            live_spans = current_spans(dataset.raw) if dataset is not None else None
            if dataset is not None and spans is not None and live_spans is not None and live_spans != spans:
                resolved, _ = _resolve_live_rows(dataset, meta, positions)
                # Keep rows sorted in current worksheet order even after sorting/reordering.
                order = sorted(
                    range(len(resolved)),
                    key=lambda k: (resolved[k] is None, resolved[k] if resolved[k] is not None else int(positions[k])),
                )
                self._pair_indices = pair_idx[order]
                self._live_rows = [resolved[k] for k in order]
            else:
                self._pair_indices = pair_idx
                self._live_rows = None
        finally:
            self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return int(len(self._pair_indices))

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return 4 if self._has_id else 3

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.TextAlignmentRole:
            if self._has_id and section == 1:
                return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            if self._has_id:
                headers = (
                    tr("marginal_scatter.header.Source row"),
                    tr("marginal_scatter.header.Row label"),
                    self._x_name,
                    self._y_name,
                )
            else:
                headers = (
                    tr("marginal_scatter.header.Source row"),
                    self._x_name,
                    self._y_name,
                )
            return headers[section] if 0 <= section < len(headers) else None
        return str(section + 1)

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable

    def pair_index_at(self, row: int) -> int | None:
        if not (0 <= row < len(self._pair_indices)):
            return None
        return int(self._pair_indices[row])

    def row_ids(self) -> list[str]:
        if self._meta is None or not self._has_id:
            return []
        ids = self._meta["valid_ids"]
        return [str(ids[int(p)]) for p in self._pair_indices.tolist()]

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or self._meta is None:
            return None
        row = index.row()
        col = index.column()
        if not (0 <= row < len(self._pair_indices)):
            return None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if self._has_id and col == 1:
                return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return None
        p_idx = int(self._pair_indices[row])
        if col == 0:
            if self._live_rows is not None:
                live = self._live_rows[row]
                return tr("marginal_scatter.row_removed") if live is None else str(live + 1)
            return str(int(self._meta["positions"][p_idx]) + 1)
        if self._has_id:
            if col == 1:
                return str(self._meta["valid_ids"][p_idx])
            val = float(self._meta["x"][p_idx] if col == 2 else self._meta["y"][p_idx])
            return format_display_value(0.0 if val == 0.0 else val)
        val = float(self._meta["x"][p_idx] if col == 1 else self._meta["y"][p_idx])
        return format_display_value(0.0 if val == 0.0 else val)


# == hit-testing & canvas highlight ====================================================================

def hit_bar(meta: dict, event) -> tuple[str, int] | None:
    """Return ``('X', bin_index)`` or ``('Y', bin_index)`` under pointer, or ``None``."""
    axes = event.inaxes
    if axes is None or event.xdata is None or event.ydata is None:
        return None
    if axes is meta.get("ax_hist_x"):
        scale = float(meta.get("x_disp_scale", 1.0))
        xv = float(event.xdata) / scale
        y0, y1 = sorted(axes.get_ylim())
        if not (y0 <= float(event.ydata) <= y1):
            return None
        edges = meta["x_bins"].edges
        if xv < float(edges[0]) or xv > float(edges[-1]):
            return None
        idx = int(np.searchsorted(edges, xv, side="right") - 1)
        idx = max(0, min(len(edges) - 2, idx))
        return ("X", idx)
    if axes is meta.get("ax_hist_y"):
        scale = float(meta.get("y_disp_scale", 1.0))
        yv = float(event.ydata) / scale
        x0, x1 = sorted(axes.get_xlim())
        if not (x0 <= float(event.xdata) <= x1):
            return None
        edges = meta["y_bins"].edges
        if yv < float(edges[0]) or yv > float(edges[-1]):
            return None
        idx = int(np.searchsorted(edges, yv, side="right") - 1)
        idx = max(0, min(len(edges) - 2, idx))
        return ("Y", idx)
    return None


def _clear_highlight(figure) -> None:
    for artist in getattr(figure, "_trama_marginal_highlights", ()):
        try:
            artist.remove()
        except Exception:
            pass
    figure._trama_marginal_highlights = ()
    figure._trama_marginal_highlight_points = None
    meta = getattr(figure, ATTR_DATA, None)
    if meta is not None:
        scatter = meta.get("scatter_artist")
        if scatter is not None:
            scatter.set_alpha(meta.get("base_scatter_alpha", 0.85))


def _apply_highlight(figure, selection: tuple[str, int] | None) -> None:
    _clear_highlight(figure)
    if selection is None:
        return
    meta = getattr(figure, ATTR_DATA, None)
    if not meta:
        return
    axis, bin_index = selection
    rec = bar_record(meta, axis, bin_index)
    if rec is None:
        return

    accent = theme.T["accent"]
    accent_edge = theme.T["accent"] if theme.STATE["dark"] else theme.T["accent_dark"]
    artists = []

    # 1. Highlight the selected bar in its marginal axes (if that marginal is visible)
    if axis == "X" and meta.get("ax_hist_x") is not None and bin_index < len(meta.get("x_bars", ())):
        patch = meta["x_bars"][bin_index]
        bx, by = float(patch.get_x()), float(patch.get_y())
        bw, bh = float(patch.get_width()), float(patch.get_height())
        if bh == 0.0:
            _, ylim_hi = meta["ax_hist_x"].get_ylim()
            bh = max(ylim_hi * 0.04, 1e-9)
        hl_bar = _BarHighlight(
            (bx, by), bw, bh,
            facecolor=to_rgba(accent, 0.32),
            edgecolor=accent_edge,
            linewidth=2.2,
            zorder=7,
        )
        meta["ax_hist_x"].add_patch(hl_bar)
        artists.append(hl_bar)
    elif axis == "Y" and meta.get("ax_hist_y") is not None and bin_index < len(meta.get("y_bars", ())):
        patch = meta["y_bars"][bin_index]
        bx, by = float(patch.get_x()), float(patch.get_y())
        bw, bh = float(patch.get_width()), float(patch.get_height())
        if bw == 0.0:
            _, xlim_hi = meta["ax_hist_y"].get_xlim()
            bw = max(xlim_hi * 0.04, 1e-9)
        hl_bar = _BarHighlight(
            (bx, by), bw, bh,
            facecolor=to_rgba(accent, 0.32),
            edgecolor=accent_edge,
            linewidth=2.2,
            zorder=7,
        )
        meta["ax_hist_y"].add_patch(hl_bar)
        artists.append(hl_bar)

    # 2. Highlight the real points of this bar in the central scatter plot
    pair_idx = rec["pair_indices"]
    ax_scatter = meta["ax_scatter"]
    if len(pair_idx):
        scatter = meta.get("scatter_artist")
        if scatter is not None:
            scatter.set_alpha(min(0.28, float(meta.get("base_scatter_alpha", 0.85)) * 0.35))
        if len(pair_idx) > MAX_HIGHLIGHT_POINTS:
            step = max(1, len(pair_idx) // MAX_HIGHLIGHT_POINTS)
            draw_idx = pair_idx[::step][:MAX_HIGHLIGHT_POINTS]
        else:
            draw_idx = pair_idx
        x_scale = float(meta.get("x_disp_scale", 1.0))
        y_scale = float(meta.get("y_disp_scale", 1.0))
        hx = meta["x"][draw_idx] * x_scale
        hy = meta["y"][draw_idx] * y_scale
        msize = max(6.5, (float(meta.get("point_size_pt2", 28.0)) ** 0.5) * 1.35)
        marker = meta.get("point_marker_code", "o")
        line = _PointHighlightLine(
            hx, hy,
            linestyle="none",
            marker=marker,
            markersize=msize,
            markerfacecolor=accent,
            markeredgecolor=accent_edge,
            markeredgewidth=1.25,
            zorder=8,
        )
        ax_scatter.add_line(line)
        artists.append(line)
        figure._trama_marginal_highlight_points = np.column_stack((meta["x"][pair_idx], meta["y"][pair_idx]))
    else:
        figure._trama_marginal_highlight_points = np.empty((0, 2), dtype=np.float64)

    figure._trama_marginal_highlights = tuple(artists)


# == session selection & navigation controller =========================================================

class MarginalScatterSelectionController:
    """Keep selected marginal bar per run during the session and navigate safely to worksheet rows."""

    def __init__(self, host=None):
        self.host = host
        self._selected: WeakKeyDictionary = WeakKeyDictionary()

    def _store(self, project) -> dict:
        store = self._selected.get(project)
        if store is None:
            store = self._selected[project] = {}
        return store

    @staticmethod
    def metadata(run) -> dict | None:
        result = getattr(run, "result", None)
        return getattr(getattr(result, "figure", None), ATTR_DATA, None) if result is not None else None

    def selected_bar(self, project, run) -> tuple[str, int] | None:
        if project is None or run is None:
            return None
        entry = self._selected.get(project, {}).get(run.uid)
        if entry is None:
            return None
        meta = self.metadata(run)
        if meta is None or entry.get("sig") != meta.get("snapshot_sig"):
            return None
        sel = entry.get("bar")
        if sel is None:
            return None
        axis, bin_index = sel
        bins_obj = meta["x_bins"] if axis == "X" else meta["y_bins"]
        if 0 <= bin_index < len(bins_obj.counts):
            return (axis, bin_index)
        return None

    def set_selected_bar(self, project, run, selection: tuple[str, int] | None) -> None:
        if project is None or run is None:
            return
        store = self._store(project)
        meta = self.metadata(run)
        if selection is None or meta is None:
            store.pop(run.uid, None)
        else:
            store[run.uid] = {"bar": (str(selection[0]), int(selection[1])), "sig": meta.get("snapshot_sig")}

    @staticmethod
    def source(project, run):
        if project is None or run is None or getattr(run, "source", None) is not None:
            return None, None
        title = getattr(run, "title", None)
        if title and title in project.tables:
            return title, project.tables[title]
        return None, None

    def show_rows(
        self,
        window,
        run,
        *,
        selection: tuple[str, int] | None = None,
        specific_pair_index: int | None = None,
    ) -> tuple[bool, str]:
        """Navigate to the live worksheet row(s) of a bar or specific valid pair, honoring reorder & filter."""
        def done(ok: bool, message: str):
            window.status(message)
            return ok, message

        meta = self.metadata(run)
        if meta is None:
            return done(False, tr("marginal_scatter.select.no_selection"))

        project = getattr(window, "project", None)
        title, dataset = self.source(project, run)
        if dataset is None:
            return done(False, tr("marginal_scatter.select.sheet_missing"))
        if getattr(run, "calculation_error", None) or (project is not None and project.frozen(run)):
            return done(False, tr("marginal_scatter.select.stale"))

        if specific_pair_index is not None:
            if not (0 <= specific_pair_index < len(meta["positions"])):
                return done(False, tr("marginal_scatter.select.no_selection"))
            positions = meta["positions"][specific_pair_index:specific_pair_index + 1]
            single_target = True
        else:
            if selection is None:
                return done(False, tr("marginal_scatter.select.no_selection"))
            rec = bar_record(meta, selection[0], selection[1])
            if rec is None or rec["n"] == 0:
                return done(False, tr("marginal_scatter.select.no_rows"))
            positions = rec["positions"]
            single_target = False

        # Verify columns still exist (row reordering changes spans, not data values; check values match via spans).
        live_frame = dataset.frame(mask_excluded=True)
        cols_needed = [meta["x_col"], meta["y_col"], *([meta["row_id_col"]] if meta["row_id_col"] else [])]
        if any(c not in live_frame.columns for c in cols_needed):
            return done(False, tr("marginal_scatter.select.stale"))

        resolved, reordered = _resolve_live_rows(dataset, meta, positions)
        if not reordered:
            # If spans didn't change, verify snapshot signature hasn't gone stale.
            if frame_snapshot_signature(
                live_frame, meta["x_col"], meta["y_col"], meta["row_id_col"]
            ) != meta["snapshot_sig"]:
                return done(False, tr("marginal_scatter.select.stale"))

        rows = sorted({int(r) for r in resolved if r is not None})
        if not rows:
            return done(False, tr("marginal_scatter.select.rows_missing", sheet=title))

        hidden = 0
        row_filter = getattr(window, "row_filter", None)
        if row_filter is not None and project is not None:
            mask = row_filter.active_mask(project, dataset)
            if mask is not None:
                visible = [r for r in rows if r < len(mask) and bool(mask[r])]
                hidden = len(rows) - len(visible)
                rows = visible

        if not rows:
            if single_target and resolved[0] is not None:
                return done(False, tr("marginal_scatter.select.row_hidden_one", row=resolved[0] + 1, sheet=title))
            return done(False, tr("marginal_scatter.select.rows_hidden", sheet=title))

        if getattr(window, "selected", None) != ("data", title) or getattr(window, "sheet", None) is None:
            window.show_sheet("data", title)
        sheet = getattr(window, "sheet", None)
        if sheet is None:
            return done(False, tr("marginal_scatter.select.sheet_missing"))

        model = sheet.model()
        width = max(1, model.columnCount())
        names = [str(c) for c in model.frame.columns]
        target = next(
            (names.index(c) for c in (meta["x_col"], meta["y_col"]) if c in names and not sheet.isColumnHidden(names.index(c))),
            0,
        )

        item_sel = QItemSelection()
        start = previous = rows[0]
        for row in rows[1:]:
            if row != previous + 1:
                item_sel.append(QItemSelectionRange(model.index(start, 0), model.index(previous, width - 1)))
                start = row
            previous = row
        item_sel.append(QItemSelectionRange(model.index(start, 0), model.index(previous, width - 1)))

        selector = sheet.selectionModel()
        selector.select(item_sel, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        current = model.index(rows[0], target)
        selector.setCurrentIndex(current, QItemSelectionModel.SelectionFlag.NoUpdate)
        sheet.scrollTo(current, QAbstractItemView.ScrollHint.PositionAtCenter)
        window.cell_changed(sheet.currentIndex())
        sheet.setFocus()

        if hidden:
            return done(True, tr("marginal_scatter.select.done_hidden", count=len(rows), sheet=title, hidden=hidden))
        if len(rows) == 1:
            return done(True, tr("marginal_scatter.select.done_one", row=rows[0] + 1, sheet=title))
        return done(True, tr("marginal_scatter.select.done", count=len(rows), sheet=title))


# == Escape key filter =================================================================================

class _EscapeClearFilter(QObject):
    def __init__(self, on_escape, parent=None):
        super().__init__(parent)
        self._on_escape = on_escape

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            if self._on_escape():
                event.accept()
                return True
        return super().eventFilter(watched, event)


# == graph page & result page wiring ===================================================================

def _bar_key(selection: tuple[str, int] | None) -> str:
    if selection is None:
        return ""
    return f"{selection[0]}:{int(selection[1])}"


def _parse_bar_key(key) -> tuple[str, int] | None:
    if not key or not isinstance(key, str) or ":" not in key:
        return None
    axis, idx_str = key.split(":", 1)
    if axis not in ("X", "Y"):
        return None
    try:
        return (axis, int(idx_str))
    except ValueError:
        return None


def attach_graph_interactions(window, page, canvas, run) -> None:
    """Click/keyboard bar selection, point highlighting, sheet-ordered row table, and Go to worksheet."""
    figure = canvas.figure
    meta = getattr(figure, ATTR_DATA, None)
    if not meta or not figure.axes:
        return

    overview = format_accessible_summary(meta)
    canvas.setAccessibleName(tr("marginal_scatter.a11y.name"))
    canvas.setAccessibleDescription(overview)
    canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    panel = QWidget(page)
    panel.setObjectName("marginalPanel")
    panel_layout = QVBoxLayout(panel)
    panel_layout.setContentsMargins(0, 2, 0, 0)
    panel_layout.setSpacing(4)

    controls_row = QHBoxLayout()
    controls_row.setContentsMargins(0, 0, 0, 0)
    controls_row.setSpacing(6)

    bar_lbl = QLabel(tr("marginal_scatter.select.label"))
    bar_combo = QComboBox()
    bar_combo.setObjectName("marginalBarSelector")
    bar_combo.setAccessibleName(tr("marginal_scatter.select.label"))
    bar_combo.setMinimumWidth(180)
    bar_combo.setMaximumWidth(280)
    bar_combo.addItem(tr("marginal_scatter.select.none"), "")
    for axis_key, bins_obj in (("X", meta["x_bins"]), ("Y", meta["y_bins"])):
        for idx in range(len(bins_obj.counts)):
            pct_str = format_number(float(bins_obj.shares[idx] * 100.0))
            caption = tr(
                "marginal_scatter.select.bar_item",
                axis=axis_key,
                index=idx + 1,
                interval=engine.format_interval(bins_obj.edges, idx),
                n=f"{int(bins_obj.counts[idx]):,}",
                pct=pct_str,
            )
            bar_combo.addItem(caption, _bar_key((axis_key, idx)))
    bar_lbl.setBuddy(bar_combo)

    banner = QLabel(tr("marginal_scatter.select.hint"))
    banner.setObjectName("infoBanner")
    banner.setWordWrap(True)
    banner.setTextFormat(Qt.TextFormat.PlainText)
    banner.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

    show_btn = QPushButton(tr("marginal_scatter.select.show_rows"))
    show_btn.setObjectName("marginalGoToSheetBtn")
    show_btn.setAutoDefault(False)

    clear_btn = QPushButton(tr("marginal_scatter.select.clear"))
    clear_btn.setObjectName("marginalClearSelectionBtn")
    clear_btn.setAutoDefault(False)

    controls_row.addWidget(bar_lbl)
    controls_row.addWidget(bar_combo, 1)
    controls_row.addWidget(show_btn)
    controls_row.addWidget(clear_btn)
    panel_layout.addLayout(controls_row)
    panel_layout.addWidget(banner)

    rows_model = SelectedBarRowsModel(panel)
    rows_table = QTableView(panel)
    rows_table.setObjectName("marginalBarRowsTable")
    rows_table.setModel(rows_model)
    rows_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    rows_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    rows_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    rows_table.setAlternatingRowColors(True)
    rows_table.verticalHeader().setVisible(False)
    rows_table.verticalHeader().setDefaultSectionSize(22)
    rows_table.horizontalHeader().setStretchLastSection(True)
    rows_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    rows_table.horizontalHeader().setDefaultSectionSize(110)
    rows_table.setMaximumHeight(118)
    rows_table.hide()
    panel_layout.addWidget(rows_table)

    page.add(panel, 0)
    page.marginal_panel = panel
    page.marginal_bar_combo = bar_combo
    page.marginal_banner = banner
    page.marginal_show_rows_btn = show_btn
    page.marginal_clear_btn = clear_btn
    page.marginal_rows_model = rows_model
    page.marginal_rows_table = rows_table

    controller: MarginalScatterSelectionController | None = getattr(window, "marginal_selection", None)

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

    def current() -> tuple[str, int] | None:
        if controller is not None:
            return controller.selected_bar(window.project, run)
        return page.marginal_selected_bar

    def select_bar(selection: tuple[str, int] | None, *, redraw: bool = True) -> None:
        page.marginal_selected_bar = selection
        if controller is not None:
            controller.set_selected_bar(window.project, run, selection)

        with QSignalBlocker(bar_combo):
            idx = bar_combo.findData(_bar_key(selection))
            bar_combo.setCurrentIndex(idx if idx >= 0 else 0)

        _apply_highlight(figure, selection)
        rec = bar_record(meta, selection[0], selection[1]) if selection is not None else None
        _title, dataset = (
            controller.source(window.project, run) if controller is not None else (None, None)
        )
        rows_model.bind(meta, rec, dataset=dataset)
        has_rows = bool(rec and rec["n"] > 0)
        rows_table.setVisible(has_rows)
        show_btn.setEnabled(has_rows)
        clear_btn.setEnabled(selection is not None)
        action = getattr(page, "marginal_show_rows_action", None)
        if action is not None:
            action.setEnabled(has_rows)

        if rec is None:
            banner.setText(tr("marginal_scatter.select.hint"))
            canvas.setAccessibleDescription(overview)
        elif rec["n"] == 0:
            text = tr(
                "marginal_scatter.select.summary_empty",
                axis=rec["axis"],
                index=rec["bin_index"] + 1,
                interval=rec["interval"],
            )
            banner.setText(text)
            canvas.setAccessibleDescription(text)
        else:
            text = tr(
                "marginal_scatter.select.summary",
                axis=rec["axis"],
                index=rec["bin_index"] + 1,
                interval=rec["interval"],
                n=f"{rec['n']:,}",
                share=format_number(rec["quota"]),
                pct=format_number(rec["percent"]),
            )
            banner.setText(text)
            canvas.setAccessibleDescription(text)

        if redraw:
            canvas.draw_idle()

    page.marginal_selected_bar = None
    page.marginal_select_bar = select_bar

    def go_to_sheet(*, specific_row: int | None = None) -> tuple[bool, str]:
        if controller is None:
            return False, ""
        pair_idx = None
        if specific_row is not None:
            pair_idx = rows_model.pair_index_at(specific_row)
        else:
            cur_idx = rows_table.currentIndex()
            if cur_idx.isValid() and rows_table.selectionModel() is not None and rows_table.selectionModel().hasSelection():
                pair_idx = rows_model.pair_index_at(cur_idx.row())
        ok, msg = controller.show_rows(
            window, run, selection=current(), specific_pair_index=pair_idx
        )
        if not ok and msg:
            banner.setText(msg)
        return ok, msg

    page.marginal_show_rows = go_to_sheet

    bar_combo.currentIndexChanged.connect(lambda _idx: select_bar(_parse_bar_key(bar_combo.currentData())))
    show_btn.clicked.connect(lambda _checked=False: go_to_sheet())
    clear_btn.clicked.connect(lambda _checked=False: select_bar(None))
    rows_table.doubleClicked.connect(lambda idx: go_to_sheet(specific_row=idx.row()) if idx.isValid() else None)

    action = getattr(page, "marginal_show_rows_action", None)
    if action is not None:
        action.triggered.connect(lambda _checked=False: go_to_sheet())

    def _clear_if_selected() -> bool:
        if current() is not None:
            select_bar(None)
            return True
        return False

    esc_filter = _EscapeClearFilter(_clear_if_selected, panel)
    bar_combo.installEventFilter(esc_filter)
    rows_table.installEventFilter(esc_filter)
    panel.installEventFilter(esc_filter)
    page._marginal_esc_filter = esc_filter

    def on_press(event) -> None:
        if event.button != 1 or not active() or getattr(window, "inspector", None) is not None:
            return
        hit = hit_bar(meta, event)
        canvas.setFocus()
        if hit is not None:
            QTimer.singleShot(0, page, lambda target=hit: select_bar(target) if active() else None)
            if getattr(event, "dblclick", False):
                QTimer.singleShot(0, page, lambda: go_to_sheet() if active() else None)
        elif event.inaxes in (meta.get("ax_hist_x"), meta.get("ax_hist_y")):
            QTimer.singleShot(0, page, lambda: select_bar(None) if active() else None)

    def on_key(event) -> None:
        if not active():
            return
        if event.key == "escape" and current() is not None:
            QTimer.singleShot(0, page, lambda: select_bar(None) if active() else None)
        elif event.key == "enter" and current() is not None:
            QTimer.singleShot(0, page, lambda: go_to_sheet() if active() else None)

    def on_theme_changed() -> None:
        if current() is not None:
            _apply_highlight(figure, current())
            canvas.draw_idle()

    cids = (
        canvas.mpl_connect("button_press_event", on_press),
        canvas.mpl_connect("key_press_event", on_key),
    )
    callbacks = canvas.figure._canvas_callbacks
    for cid in cids:
        canvas.destroyed.connect(lambda _obj=None, cid=cid: callbacks.disconnect(cid))

    theme.SIGNALS.changed.connect(on_theme_changed)

    def _disconnect_theme(_obj=None):
        try:
            theme.SIGNALS.changed.disconnect(on_theme_changed)
        except (RuntimeError, TypeError):
            pass

    page.destroyed.connect(_disconnect_theme)

    initial_sel = controller.selected_bar(window.project, run) if controller is not None else None
    select_bar(initial_sel, redraw=False)


def attach_result_interactions(window, page, results, run) -> None:
    """Selecting a row in X bins, Y bins or Valid pairs enables Go to worksheet (and double-click jumps)."""
    meta = MarginalScatterSelectionController.metadata(run)
    if not meta:
        return
    keys = list(run.result.tables)
    controller: MarginalScatterSelectionController | None = getattr(window, "marginal_selection", None)
    if controller is None:
        return

    tab_map: dict[int, str] = {}
    for sheet in (X_BINS_SHEET, Y_BINS_SHEET, PAIRS_SHEET):
        if sheet in keys:
            tab_map[keys.index(sheet)] = sheet

    def current_target() -> tuple[tuple[str, int] | None, int | None]:
        tab_idx = results.tabs.currentIndex()
        sheet = tab_map.get(tab_idx)
        if sheet is None:
            return None, None
        view = results.tabs.widget(tab_idx)
        idx = view.currentIndex() if view is not None and hasattr(view, "currentIndex") else None
        if idx is None or not idx.isValid():
            return None, None
        row = idx.row()
        if sheet == X_BINS_SHEET and 0 <= row < len(meta["x_bins"].counts):
            return ("X", row), None
        if sheet == Y_BINS_SHEET and 0 <= row < len(meta["y_bins"].counts):
            return ("Y", row), None
        if sheet == PAIRS_SHEET and 0 <= row < len(meta["positions"]):
            return None, row
        return None, None

    def sync(*_args) -> None:
        sel, pair_idx = current_target()
        enabled = False
        if pair_idx is not None:
            enabled = True
        elif sel is not None:
            rec = bar_record(meta, sel[0], sel[1])
            enabled = bool(rec and rec["n"] > 0)
            controller.set_selected_bar(window.project, run, sel)
        action = getattr(page, "marginal_show_rows_action", None)
        if action is not None:
            action.setEnabled(enabled)

    def navigate() -> None:
        sel, pair_idx = current_target()
        controller.show_rows(window, run, selection=sel, specific_pair_index=pair_idx)

    action = getattr(page, "marginal_show_rows_action", None)
    if action is not None:
        action.triggered.connect(lambda _checked=False: navigate())

    for tab_idx, sheet in tab_map.items():
        view = results.tabs.widget(tab_idx)
        if view is None:
            continue
        if hasattr(view, "selectionModel") and view.selectionModel() is not None:
            view.selectionModel().currentChanged.connect(sync)
        if hasattr(view, "doubleClicked"):
            view.doubleClicked.connect(lambda _index: navigate())

    results.tabs.currentChanged.connect(sync)
    sync()
