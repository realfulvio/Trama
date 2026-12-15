"""Side-by-side read-only source worksheet docked next to an XY graph in Classic Qt."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass

import matplotlib.patheffects as path_effects
import numpy as np
from PySide6.QtCore import QEvent, QItemSelectionModel, QModelIndex, QObject, Qt, QTimer
from PySide6.QtGui import QAction, QFont, QFontMetrics, QGuiApplication, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableView,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from analisi.axis_breaks import STATE_ATTR as AXIS_BREAKS_STATE
from analisi.grid_data import clipboard_decimal_mark, copy_block
from analisi.point_style import INDICATOR_COLOR, INDICATOR_GID, point_map
from analisi.reporting import ScreenOnlyLine
from analisi.worksheet_row_identity import current_spans, token_at
from analisi.replicate_traces import METHOD as REPLICATE_TRACES
from analisi.xy_errors import XY_ERRORS
from analisi.xy_series import SERIES_SOURCES, XY_METHOD, XY_NAME_ATTR, XY_SOURCE_ATTR

from . import theme
from .legend import legend_at
from .models import WorksheetModel, display
from .sheet import WorksheetEditorDelegate, WorksheetHeading, _setup, fit_rows, selection_box
from .strings import qt
from .xy_point_explorer import _artists

HIGHLIGHT_GID = f"{INDICATOR_GID}:xy-source"


class SpanIndex:
    """Fast O(log spans) mapping between 0-based worksheet rows and stable row tokens."""

    def __init__(self, spans):
        self.spans = tuple(spans or ())
        self.ends = []
        self.by_origin = {}
        offset = 0
        for origin, first, count in self.spans:
            self.ends.append(offset + count)
            self.by_origin.setdefault(origin, []).append((first, first + count, offset))
            offset += count
        self.length = offset
        self._starts_by_origin = {}
        for origin, entries in self.by_origin.items():
            entries.sort(key=lambda item: item[0])
            self._starts_by_origin[origin] = [item[0] for item in entries]

    def token_at_row(self, row_0based):
        if not (0 <= row_0based < self.length):
            return None
        idx = bisect_right(self.ends, row_0based)
        origin, first, _count = self.spans[idx]
        prev_end = self.ends[idx - 1] if idx else 0
        return f"{origin}:{first + (row_0based - prev_end)}"

    def row_of_token(self, token):
        if not isinstance(token, str) or ":" not in token:
            return None
        origin, ordinal_str = token.split(":", 1)
        try:
            ordinal = int(ordinal_str)
        except ValueError:
            return None
        starts = self._starts_by_origin.get(origin)
        if not starts:
            return None
        idx = bisect_right(starts, ordinal) - 1
        if idx < 0:
            return None
        first, end, offset = self.by_origin[origin][idx]
        if first <= ordinal < end:
            return offset + (ordinal - first)
        return None


@dataclass
class SeriesIndex:
    """Cached index over one XY series artist and its PointMap."""

    artist: object
    pmap: object
    name: str
    side: str
    span_index: SpanIndex
    contiguous_rows: bool
    row_to_pos: dict | None
    order: np.ndarray
    x_sorted: np.ndarray

    @classmethod
    def from_artist(cls, artist, primary, fallback_sheet, span_cache):
        pmap = point_map(artist)
        spans = pmap.row_spans
        span_key = id(spans)
        span_index = span_cache.get(span_key)
        if span_index is None:
            span_index = span_cache[span_key] = SpanIndex(spans)
        rows = pmap.rows
        n = len(rows)
        contiguous = bool(n and rows[0] == 1 and rows[-1] == n and np.array_equal(rows, np.arange(1, n + 1, dtype=rows.dtype)))
        row_to_pos = None if contiguous else {int(row): idx for idx, row in enumerate(rows)}

        valid = pmap.drawn & np.isfinite(pmap.x) & np.isfinite(pmap.y)
        axes = artist.axes
        if axes.get_xscale() == "log":
            valid &= pmap.x > 0
        if axes.get_yscale() == "log":
            valid &= pmap.y > 0
        positions = np.flatnonzero(valid)
        order = positions[np.argsort(pmap.x[positions], kind="stable")]
        name = getattr(artist, XY_NAME_ATTR, None) or str(artist.get_gid() or fallback_sheet or "")
        side = "Y" if axes is primary else "Y2"
        return cls(
            artist=artist,
            pmap=pmap,
            name=name,
            side=side,
            span_index=span_index,
            contiguous_rows=contiguous,
            row_to_pos=row_to_pos,
            order=order,
            x_sorted=pmap.x[order],
        )

    def is_visible_series(self):
        return bool(
            self.artist.get_visible()
            and (
                self.artist.get_marker() not in ("None", "none", "", " ", None)
                or self.artist.get_linestyle() not in ("None", "none", "", " ", None)
            )
        )

    def is_plotted_at(self, pos):
        if not (0 <= pos < len(self.pmap)):
            return False
        if not self.pmap.drawn[pos]:
            return False
        x = float(self.pmap.x[pos])
        y = float(self.pmap.y[pos])
        if not (np.isfinite(x) and np.isfinite(y)):
            return False
        axes = self.artist.axes
        if axes.get_xscale() == "log" and x <= 0:
            return False
        if axes.get_yscale() == "log" and y <= 0:
            return False
        return True

    def pos_for_token(self, token):
        snap_row_0 = self.span_index.row_of_token(token)
        if snap_row_0 is None:
            return None
        if self.contiguous_rows:
            return snap_row_0 if 0 <= snap_row_0 < len(self.pmap) else None
        return self.row_to_pos.get(snap_row_0 + 1)

    def token_for_pos(self, pos):
        if not (0 <= pos < len(self.pmap)):
            return None
        snap_row_1 = int(self.pmap.rows[pos])
        return self.span_index.token_at_row(snap_row_1 - 1)

    def hits_at(self, x, y, tolerance):
        axes = self.artist.axes
        if not axes.bbox.contains(x, y) or not len(self.order):
            return []
        transform = axes.transData
        low, high = sorted(transform.inverted().transform([(x - tolerance, y), (x + tolerance, y)])[:, 0])
        lo = self.x_sorted.searchsorted(low)
        hi = self.x_sorted.searchsorted(high, side="right")
        if hi <= lo:
            return []
        positions = self.order[lo:hi]
        pixel = transform.transform(np.column_stack((self.x_sorted[lo:hi], self.pmap.y[positions])))
        left, bottom, right, top = axes.bbox.extents
        clipped = ((pixel[:, 0] < left) | (pixel[:, 0] > right) | (pixel[:, 1] < bottom) | (pixel[:, 1] > top))
        distance = (pixel[:, 0] - x) ** 2 + (pixel[:, 1] - y) ** 2
        distance[clipped] = np.inf
        inside = np.flatnonzero(distance <= tolerance ** 2)
        hits = [(float(distance[idx]), int(positions[idx])) for idx in inside]
        hits.sort(key=lambda item: int(self.pmap.rows[item[1]]))
        return hits


@dataclass(frozen=True)
class XYSourceResolution:
    ok: bool
    title: str | None = None
    dataset: object | None = None
    artists: tuple = ()
    reason_code: str = ""
    reason_text: str = ""


def resolve_xy_source(project, run, figure) -> XYSourceResolution:
    """Resolve the single source worksheet and identifiable XY point artists for ``run``."""
    if (project is None or run is None or run.method not in (XY_METHOD, XY_ERRORS, REPLICATE_TRACES) or figure is None
            or not figure.axes):
        return XYSourceResolution(False, reason_code="unavailable", reason_text=qt("qt.xy_source_unavailable"))

    if run.source is not None:
        upstream = next((other for other in project.runs if other.uid == run.source.analysis_id), None)
        sheet_label = upstream.name if upstream is not None else run.source.table
        return XYSourceResolution(
            False,
            reason_code="result_source",
            reason_text=qt("qt.xy_source_result", sheet=sheet_label),
        )

    primary = figure.axes[0]
    if primary.get_xscale() not in {"linear", "log"} or getattr(primary, AXIS_BREAKS_STATE, None):
        return XYSourceResolution(False, reason_code="unavailable", reason_text=qt("qt.xy_source_unavailable"))

    if isinstance(run.options, dict) and SERIES_SOURCES in run.options:
        entries = run.options.get(SERIES_SOURCES) or ()
        declared_sheets = set()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            sid = entry.get("sheet_id")
            sname = entry.get("sheet_name") or run.title
            declared_sheets.add(("uid", sid) if sid else ("name", sname))
        if len(declared_sheets) > 1:
            return XYSourceResolution(False, reason_code="ambiguous", reason_text=qt("qt.xy_source_ambiguous"))

    artists = tuple(_artists(figure))
    if not artists:
        return XYSourceResolution(False, reason_code="no_points", reason_text=qt("qt.xy_source_no_points"))

    resolved_sheets = []
    for artist in artists:
        pmap = point_map(artist)
        if pmap is None or pmap.row_spans is None:
            return XYSourceResolution(False, reason_code="no_row_ids", reason_text=qt("qt.xy_source_no_row_ids"))
        source_attr = getattr(artist, XY_SOURCE_ATTR, None)
        if not source_attr:
            return XYSourceResolution(False, reason_code="no_row_ids", reason_text=qt("qt.xy_source_no_row_ids"))
        sheet_uid, sheet_name, _column_id = source_attr
        if sheet_uid:
            found = next(((t, ds) for t, ds in project.tables.items() if ds.uid == sheet_uid), None)
            if found is None:
                return XYSourceResolution(
                    False,
                    reason_code="missing_sheet",
                    reason_text=qt("qt.xy_source_missing_sheet", sheet=sheet_name or run.title or "?"),
                )
        else:
            candidate_title = sheet_name or run.title
            dataset = project.tables.get(candidate_title)
            if dataset is None:
                return XYSourceResolution(
                    False,
                    reason_code="missing_sheet",
                    reason_text=qt("qt.xy_source_missing_sheet", sheet=candidate_title or "?"),
                )
            found = (candidate_title, dataset)
        resolved_sheets.append(found)

    unique_ids = {id(ds): (t, ds) for t, ds in resolved_sheets}
    if len(unique_ids) > 1:
        return XYSourceResolution(False, reason_code="ambiguous", reason_text=qt("qt.xy_source_ambiguous"))

    title, dataset = next(iter(unique_ids.values()))
    if current_spans(dataset.raw) is None:
        return XYSourceResolution(False, reason_code="no_row_ids", reason_text=qt("qt.xy_source_no_row_ids"))
    return XYSourceResolution(True, title=title, dataset=dataset, artists=artists)


class _SourceHighlightLine(ScreenOnlyLine):
    """Screen-only point highlight that never appears in exports, layouts, or saved styles."""

    def __init__(self, series_name, side):
        super().__init__(
            [],
            [],
            linestyle="None",
            marker="o",
            markersize=14,
            markerfacecolor="none",
            markeredgecolor=INDICATOR_COLOR,
            markeredgewidth=2.2,
            zorder=1000,
            gid=HIGHLIGHT_GID,
            label="_nolegend_",
        )
        self._xy_series_name = series_name
        self._xy_series_side = side
        self.set_path_effects([path_effects.withStroke(linewidth=4.4, foreground="white")])
        self.set_in_layout(False)
        self.set_clip_on(True)
        self.set_visible(False)

    def draw(self, renderer):
        figure = self.get_figure(root=True)
        canvas = figure.canvas if figure is not None else None
        if canvas is not None and not canvas.is_saving():
            super().draw(renderer)


class _SourceRowHeader(QHeaderView):
    """Read-only numbered row header matching Classic Worksheet visuals without edit drags or menus."""

    def __init__(self, view):
        super().__init__(Qt.Orientation.Vertical, view)
        self.view = view
        self.setSectionsClickable(True)
        self.setMinimumWidth(36)
        self.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)

    def paintSection(self, painter, rect, row):
        selection = self.view.selectionModel()
        if selection is None or not selection.rowIntersectsSelection(row, QModelIndex()):
            super().paintSection(painter, rect, row)
            return
        painter.save()
        painter.fillRect(rect, theme.color("tint"))
        painter.fillRect(rect.right() - 1, rect.top(), 2, rect.height(), theme.color("accent"))
        painter.setPen(theme.color("border"))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        font = self.font()
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(theme.color("text"))
        caption = self.model().headerData(row, Qt.Orientation.Vertical, Qt.ItemDataRole.DisplayRole)
        painter.drawText(rect.adjusted(1, 0, -2, 0), Qt.AlignmentFlag.AlignCenter, str(caption))
        painter.restore()


class _ReadOnlySourceView(QTableView):
    """Read-only worksheet table for side-by-side graph inspection."""

    def __init__(self, model, host, parent=None):
        super().__init__(parent)
        self.host = host
        self.formula_columns = ()
        self.formula_target = None
        self._hidden_mask = None
        self._custom_height_rows = set()
        self._title_settings = None
        self._title_columns = ()
        self._hidden_row_titles = set()

        heading = WorksheetHeading(self)
        self.setHorizontalHeader(heading)
        self.setVerticalHeader(_SourceRowHeader(self))
        self.setModel(model)
        _setup(self)
        self.setObjectName("xySourceSheetTable")
        self.setItemDelegate(WorksheetEditorDelegate(self))
        fit_rows(self)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setTabKeyNavigation(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        model.modelReset.connect(self.apply_heading_format)
        model.headerDataChanged.connect(lambda *_: heading.updateGeometry())
        self.apply_heading_format()

        copy_action = QAction(self)
        copy_action.setShortcut(QKeySequence.StandardKey.Copy)
        copy_action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        copy_action.triggered.connect(self.copy_selected_row)
        self.addAction(copy_action)

    def apply_appearance(self, preference, zoom):
        family, size = preference
        base = size if size is not None else 9.5
        font = theme.table_font(base * zoom / 100)
        if family:
            font.setFamily(family)
        previous = self.font().pointSizeF()
        ratio = font.pointSizeF() / previous if previous > 0 else 1.0
        self.setFont(font)
        heading = self.horizontalHeader()
        heading.setFont(font)
        self.verticalHeader().setFont(font)
        self.model().refresh_text(scale=zoom / 100)
        widths = [self.columnWidth(column) for column in range(heading.count())]
        heading.setDefaultSectionSize(round(112 * font.pointSizeF() / 9.5))
        for column, width in enumerate(widths):
            self.setColumnWidth(column, round(width * ratio))
        self.apply_row_heights(zoom)
        heading.updateGeometry()
        heading.viewport().update()

    def apply_row_heights(self, zoom=100):
        header = self.verticalHeader()
        model = self.model()
        if model is None:
            return
        fit_rows(self)
        default_height = header.defaultSectionSize()
        data_rows = len(model.frame)
        wanted = {
            row: max(18, round(height * zoom / 100))
            for row, height in model.dataset.row_heights.items()
            if 0 <= row < data_rows
        }
        for row in self._custom_height_rows - wanted.keys():
            if row < model.rowCount():
                header.resizeSection(row, default_height)
        for row, height in wanted.items():
            header.resizeSection(row, height)
        self._custom_height_rows = set(wanted)

    def apply_heading_format(self):
        model = self.model()
        settings = model.dataset.worksheet_titles
        structure = tuple(model.column_tokens)
        changed = settings != self._title_settings or structure != self._title_columns
        heading = self.horizontalHeader()
        hidden = {
            column for column, (_, _, band, _) in enumerate(model.bands) if band == "Row titles" and not settings.show_rows
        }
        for column in self._hidden_row_titles - hidden:
            if column < model.columnCount():
                self.setColumnHidden(column, False)
        for column in hidden:
            self.setColumnHidden(column, True)
        self._hidden_row_titles = hidden
        self._title_columns = structure
        for column, (first, stop, band, _) in enumerate(model.bands):
            if changed and settings.automatic_widths and not self.isColumnHidden(column):
                span = stop - first
                minimum = 76 if band == "Row titles" else 73 if span > 1 else 92 if model.roles else 105
                font = heading.font()
                font.setBold(True)
                metrics = QFontMetrics(font)
                title_width = max(
                    metrics.horizontalAdvance(text) for text in (model.band_label(first), model.group_title(first))
                ) + 16
                sub_width = metrics.horizontalAdvance(model.subcolumn_label(column)) + 16
                self.setColumnWidth(column, max(minimum, min(248, max(title_width // span, sub_width))))
        self._title_settings = settings
        heading.viewport().update()

    def set_row_filter_mask(self, visible_mask, data_rows):
        total_model_rows = self.model().rowCount()
        new_hidden = None if visible_mask is None else np.asarray(~np.asarray(visible_mask, dtype=bool), dtype=bool)
        if new_hidden is not None and len(new_hidden) != data_rows:
            new_hidden = new_hidden[:data_rows]
        prev = self._hidden_mask
        if prev is None and new_hidden is None and not self.verticalHeader().hiddenSectionCount():
            return
        vh = self.verticalHeader()
        self.setUpdatesEnabled(False)
        vh.blockSignals(True)
        try:
            if new_hidden is None:
                if prev is not None:
                    for row in np.flatnonzero(prev[:total_model_rows]):
                        self.setRowHidden(int(row), False)
                elif vh.hiddenSectionCount():
                    for row in range(total_model_rows):
                        if self.isRowHidden(row):
                            self.setRowHidden(row, False)
                self._hidden_mask = None
            elif prev is None:
                for row in np.flatnonzero(new_hidden):
                    self.setRowHidden(int(row), True)
                self._hidden_mask = new_hidden.copy()
            else:
                common = min(len(prev), data_rows)
                diff = prev[:common] ^ new_hidden[:common]
                for row in np.flatnonzero(diff):
                    idx = int(row)
                    self.setRowHidden(idx, bool(new_hidden[idx]))
                if len(prev) > data_rows:
                    for row in np.flatnonzero(prev[data_rows:total_model_rows]):
                        self.setRowHidden(int(row) + data_rows, False)
                elif len(prev) < data_rows:
                    for row in np.flatnonzero(new_hidden[common:data_rows]):
                        self.setRowHidden(int(row) + common, True)
                self._hidden_mask = new_hidden.copy()
        finally:
            vh.blockSignals(False)
            self.setUpdatesEnabled(True)
        vh.updateGeometry()
        self.updateGeometries()

    def copy_selected_row(self):
        box = selection_box(self)
        model = self.model()
        if box is None or model is None or not len(model.frame.columns):
            return
        top, left, bottom, right = box
        right = min(right, len(model.frame.columns) - 1)
        if right < left:
            return
        visible_rows = (
            [row for row in range(top, bottom + 1) if not self.isRowHidden(row)]
            if self.verticalHeader().hiddenSectionCount()
            else None
        )
        if visible_rows is not None and not visible_rows:
            return
        try:
            text = copy_block(
                model.frame,
                (top, left, bottom, right),
                model.excluded,
                decimal_mark=clipboard_decimal_mark(),
                visible_rows=visible_rows,
            )
        except ValueError:
            return
        QGuiApplication.clipboard().setText(text)


class XYSourceDockController(QObject):
    """Coordinates bidirectional selection between an XY graph and its docked read-only source worksheet."""

    def __init__(self, window, page, splitter: QSplitter, preview: QWidget, canvas, run):
        super().__init__(page)
        self.window = window
        self.page = page
        self.splitter = splitter
        self.preview = preview
        self.canvas = canvas
        self.run = run
        self.project = window.project
        self.explorer = getattr(page, "xy_explorer", None)

        self.is_open = False
        self.can_open = False
        self.unavailable_reason = ""
        self.title = None
        self.dataset = None
        self.row_state = ""
        self.overlap_candidates = []

        self._series: list[SeriesIndex] = []
        self._highlights: list[_SourceHighlightLine] = []
        self._live_span_index: SpanIndex | None = None
        self._selected_token: str | None = None
        self._syncing = False
        self._released = False
        self._last_orientation = None
        self._series_signature = ()
        self._dataset_signature = None
        self._excluded_rows = set()

        self.model: WorksheetModel | None = None
        self.table: _ReadOnlySourceView | None = None

        self.pane = QFrame()
        self.pane.setObjectName("xySourcePane")
        self.pane_layout = QVBoxLayout(self.pane)
        self.pane_layout.setContentsMargins(0, 0, 0, 0)
        self.pane_layout.setSpacing(0)

        self.header = QFrame()
        self.header.setObjectName("xySourceHeader")
        header_row = QHBoxLayout(self.header)
        header_row.setContentsMargins(8, 4, 6, 4)
        header_row.setSpacing(6)

        self.sheet_title_label = QLabel("")
        self.sheet_title_label.setObjectName("sectionTitle")
        self.sheet_title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.sheet_title_label.setWordWrap(True)
        header_row.addWidget(self.sheet_title_label, 1)

        self.open_sheet_button = QPushButton(qt("qt.xy_source_open_sheet"))
        self.open_sheet_button.setObjectName("xySourceOpenButton")
        self.open_sheet_button.setAutoDefault(False)
        self.open_sheet_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.open_sheet_button.setIcon(theme.classic_icon("table"))
        self.open_sheet_button.clicked.connect(self.open_source_sheet)
        header_row.addWidget(self.open_sheet_button)

        self.close_button = QToolButton()
        self.close_button.setObjectName("xySourceCloseButton")
        self.close_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.close_button.setIcon(theme.icon("x"))
        self.close_button.setAccessibleName(qt("qt.xy_source_close"))
        self.close_button.setToolTip(qt("qt.xy_source_close"))
        self.close_button.clicked.connect(self.close_panel)
        header_row.addWidget(self.close_button)

        self.pane_layout.addWidget(self.header)

        self.status_label = QLabel(qt("qt.xy_source_hint"))
        self.status_label.setObjectName("infoBanner")
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        self.pane_layout.addWidget(self.status_label)

        self.table_container = QVBoxLayout()
        self.table_container.setContentsMargins(0, 0, 0, 0)
        self.pane_layout.addLayout(self.table_container, 1)

        self.pane.hide()
        self.splitter.setObjectName("xySourceSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(4)
        self.splitter.addWidget(self.pane)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.installEventFilter(self)

        self._mpl_cids = {
            event_name: self.canvas.mpl_connect(event_name, handler)
            for event_name, handler in (
                ("button_press_event", self._on_canvas_press),
                ("draw_event", self._on_canvas_draw),
            )
        }
        self._theme_connected = True
        theme.SIGNALS.changed.connect(self._on_theme_changed)

        self._connect_explorer()
        self._refresh_availability()
        self._restore_session_state()

    def _connect_explorer(self):
        if self.explorer is None:
            return
        self.explorer.observationChosen.connect(self._on_explorer_chosen)
        self.explorer.overlapPrompted.connect(self._on_explorer_overlap)
        self.explorer.selectionCleared.connect(self._on_explorer_cleared)

    def _on_theme_changed(self):
        if self._released:
            return
        self.open_sheet_button.setIcon(theme.classic_icon("table"))
        self.close_button.setIcon(theme.icon("x"))
        if self.table is not None:
            self.table.viewport().update()
            self.table.horizontalHeader().viewport().update()
            self.table.verticalHeader().viewport().update()

    def _session_store(self):
        session = getattr(self.window, "sessions", None)
        if session is None or session.active is None:
            return None
        return session.active.xy_source_states

    def _save_session_state(self):
        store = self._session_store()
        if store is None or self.run is None:
            return
        if self.is_open:
            store[self.run.uid] = {"open": True, "selected_token": self._selected_token}
        else:
            store.pop(self.run.uid, None)

    def _restore_session_state(self):
        store = self._session_store()
        saved = store.get(self.run.uid) if (store is not None and self.run is not None) else None
        if not saved or not saved.get("open"):
            return
        if not self.can_open:
            store.pop(self.run.uid, None)
            return
        self._selected_token = saved.get("selected_token")
        self.open_panel(True, focus=False, restore=True)

    def _refresh_availability(self):
        res = resolve_xy_source(self.project, self.run, self.canvas.figure)
        self.can_open = res.ok
        self.unavailable_reason = "" if res.ok else res.reason_text
        self.title = res.title
        self.dataset = res.dataset
        banner = getattr(self.page, "xy_source_banner", None)
        if banner is not None:
            banner.setText(self.unavailable_reason)
            banner.setVisible(bool(self.unavailable_reason and res.reason_code != "no_points"))
        if res.ok and res.dataset is not None:
            self.sheet_title_label.setText(res.title or "")
            self._live_span_index = SpanIndex(current_spans(res.dataset.raw))
        else:
            self._live_span_index = None
        return res

    def _ensure_table(self):
        if self.table is not None or self.dataset is None:
            return
        self.model = WorksheetModel(self.dataset, lambda *_args: None, read_only=True, parent=self.pane)
        self.table = _ReadOnlySourceView(self.model, self.window, parent=self.pane)
        self.table.apply_appearance(self.window.table_font, self.window.table_zoom)
        self.table_container.addWidget(self.table)
        self.table.selectionModel().currentChanged.connect(self._on_table_current_changed)
        QWidget.setTabOrder(self.open_sheet_button, self.close_button)
        QWidget.setTabOrder(self.close_button, self.table)
        self._dataset_signature = self._make_dataset_signature()
        self._excluded_rows = {r for r, _ in self.dataset.excluded}
        self._apply_row_filter()

    def _make_dataset_signature(self):
        if self.dataset is None:
            return None
        return (
            id(self.dataset),
            getattr(self.project, "revision", None),
            len(self.dataset.raw),
            tuple(self.dataset.raw.columns),
            current_spans(self.dataset.raw),
            frozenset(self.dataset.excluded),
        )

    def _apply_row_filter(self):
        if self.table is None or self.dataset is None:
            return
        mask = self.window.row_filter.active_mask(self.project, self.dataset)
        self.table.set_row_filter_mask(mask, len(self.dataset.raw))

    def _build_series_and_highlights(self, force=False):
        figure = self.canvas.figure
        if not self.can_open or figure is None or not figure.axes:
            self._clear_highlights(remove=True)
            self._series.clear()
            self._series_signature = ()
            return False
        artists = _artists(figure)
        signature = tuple(
            (
                id(artist),
                artist.get_visible(),
                artist.get_marker(),
                artist.get_linestyle(),
                artist.axes.get_xscale(),
                artist.axes.get_yscale(),
            )
            for artist in artists
        )
        if not force and signature == self._series_signature and self._series:
            return False
        self._clear_highlights(remove=True)
        self._series_signature = signature
        primary = figure.axes[0]
        span_cache = {}
        self._series = [SeriesIndex.from_artist(artist, primary, self.title or "", span_cache) for artist in artists]
        self._highlights = []
        for s in self._series:
            ring = _SourceHighlightLine(s.name, s.side)
            s.artist.axes.add_artist(ring)
            self._highlights.append(ring)
        return True

    def _clear_highlights(self, *, remove=False):
        for ring in self._highlights:
            if remove:
                try:
                    ring.remove()
                except (ValueError, NotImplementedError):
                    pass
            else:
                ring.set_data([], [])
                ring.set_visible(False)
        if remove:
            self._highlights.clear()

    def open_panel(self, value: bool, *, focus=False, restore=False):
        if self._released:
            return
        if value:
            res = self._refresh_availability()
            if not res.ok:
                self.is_open = False
                self.pane.hide()
                self._clear_highlights(remove=True)
                self._save_session_state()
                self.window.status(res.reason_text)
                self.window.update_actions()
                return
            self._ensure_table()
            self._build_series_and_highlights(force=not self._series)
            self.is_open = True
            self.pane.show()
            self._last_orientation = None
            self._update_orientation()
            if restore:
                self._resolve_previous_selection()
            elif self._selected_token is not None:
                self._resolve_previous_selection()
            else:
                self._sync_from_explorer_initial()
            if focus and self.table is not None:
                self.table.setFocus()
        else:
            self.is_open = False
            self._selected_token = None
            self.overlap_candidates = []
            self.row_state = ""
            self._clear_highlights(remove=True)
            self._series.clear()
            self._series_signature = ()
            if self.table is not None:
                self._syncing = True
                try:
                    self.table.clearSelection()
                    self.table.setCurrentIndex(QModelIndex())
                finally:
                    self._syncing = False
            self.pane.hide()
            self.preview.setMinimumSize(0, 0)
            self.canvas.draw_idle()
            if focus:
                self.canvas.setFocus()
        self._save_session_state()
        self.window.update_actions()

    def close_panel(self):
        self.open_panel(False, focus=True)

    def _sync_from_explorer_initial(self):
        if self.explorer is None or self.explorer.isHidden():
            self._set_idle_status()
            return
        current = self.explorer.table.currentIndex()
        if current.isValid() and current.row() < self.explorer.model.rowCount():
            item, pos = self.explorer.model.observation(current.row())
            self._select_from_graph_observation(item, int(pos))
        else:
            self._set_idle_status()

    def _set_idle_status(self):
        self.row_state = ""
        self.status_label.setText(qt("qt.xy_source_hint"))

    def _resolve_previous_selection(self):
        if not self.is_open or self._selected_token is None or self._live_span_index is None:
            self._set_idle_status()
            return
        row = self._live_span_index.row_of_token(self._selected_token)
        if row is None or self.table is None or not (0 <= row < len(self.dataset.raw)):
            self._selected_token = None
            self.row_state = "assente"
            self._syncing = True
            try:
                if self.table is not None:
                    self.table.clearSelection()
                    self.table.setCurrentIndex(QModelIndex())
            finally:
                self._syncing = False
            self._clear_highlights()
            self.status_label.setText(qt("qt.xy_source_selection_removed"))
            self.canvas.draw_idle()
            self._save_session_state()
            return
        self._select_table_row(row, reveal=True)
        self._highlight_row(row, self._selected_token)

    def refresh_from_project(self):
        """Synchronize the docked panel when project data, sheet titles, filters, or appearances change."""
        if self._released:
            return
        res = self._refresh_availability()
        if not res.ok:
            if self.is_open:
                self.open_panel(False)
            else:
                self.window.update_actions()
            return
        if self.table is not None:
            sig = self._make_dataset_signature()
            if sig != self._dataset_signature:
                self._dataset_signature = sig
                self._excluded_rows = {r for r, _ in self.dataset.excluded}
                self._syncing = True
                try:
                    self.model.reload()
                    self.table.apply_heading_format()
                    self.table.apply_row_heights(self.window.table_zoom)
                finally:
                    self._syncing = False
            self._apply_row_filter()
        if self.is_open:
            rebuilt = self._build_series_and_highlights(force=True)
            if self._selected_token is not None:
                self._resolve_previous_selection()
            elif rebuilt and self.row_state not in {"assente", "sovrapposizione", "nascosta_da_filtro"}:
                self._set_idle_status()
            self._update_orientation()
        self.window.update_actions()

    def apply_table_appearance(self):
        if self.table is not None:
            self.table.apply_appearance(self.window.table_font, self.window.table_zoom)
            if self.is_open:
                self._last_orientation = None
                self._update_orientation()

    def eventFilter(self, watched, event):
        if watched is self.splitter and event.type() == QEvent.Type.Resize and self.is_open:
            QTimer.singleShot(0, self, self._update_orientation)
        return super().eventFilter(watched, event)

    def _effective_minimum_widths(self):
        figure = self.canvas.figure
        preview_min = max(self.preview.minimumWidth(), self.preview.minimumSizeHint().width(), self.canvas.minimumWidth())
        has_right_or_legend = bool(figure is not None and (len(figure.axes) > 1 or (figure.axes and figure.axes[0].get_legend() is not None)))
        graph_min_w = max(preview_min, 420 if has_right_or_legend else 380)

        if self.table is None or self.model is None:
            return graph_min_w, 360
        col_widths = [
            self.table.columnWidth(c)
            for c in range(self.model.columnCount())
            if not self.table.isColumnHidden(c)
        ]
        shown_sum = sum(col_widths[: min(len(col_widths), 4)])
        if len(col_widths) > 4:
            shown_sum += min(120, sum(col_widths[4:]))
        vh_w = max(36, self.table.verticalHeader().sizeHint().width())
        sb_w = self.table.verticalScrollBar().sizeHint().width()
        table_min_w = max(320, min(520, shown_sum + vh_w + sb_w + 12))
        return graph_min_w, table_min_w

    def _update_orientation(self):
        if self._released or not self.is_open or self.splitter is None:
            return
        available_w = self.splitter.width()
        available_h = self.splitter.height()
        if available_w <= 0:
            return
        graph_min_w, table_min_w = self._effective_minimum_widths()
        handle = max(0, self.splitter.handleWidth())
        horizontal = available_w >= (graph_min_w + table_min_w + handle)
        target_orientation = Qt.Orientation.Horizontal if horizontal else Qt.Orientation.Vertical
        if horizontal:
            self.preview.setMinimumSize(0, 0)
            self.pane.setMinimumSize(220, 0)
        else:
            self.preview.setMinimumSize(0, 160)
            self.pane.setMinimumSize(0, 140)
        if self._last_orientation != target_orientation:
            self._last_orientation = target_orientation
            self.splitter.setOrientation(target_orientation)
            if horizontal:
                left = max(graph_min_w, int(available_w * 0.58))
                right = max(table_min_w, available_w - left - handle)
                if left + right + handle > available_w:
                    left = max(240, available_w - right - handle)
                self.splitter.setSizes([left, right])
            elif available_h > 0:
                top = max(160, int(available_h * 0.55))
                bottom = max(140, available_h - top - handle)
                self.splitter.setSizes([top, bottom])

    def _row_label(self, row):
        if self.model is None or not (0 <= row < len(self.model.frame)):
            return str(row + 1)
        for col in range(len(self.model.frame.columns)):
            if not self.table.isColumnHidden(col):
                text = display(self.model.frame.iat[row, col])
                if text:
                    return text
        return str(row + 1)

    def _select_table_row(self, row, *, reveal=True):
        if self.table is None or self.model is None or not (0 <= row < len(self.model.frame)):
            return
        self._syncing = True
        try:
            col = next((c for c in range(self.model.columnCount()) if not self.table.isColumnHidden(c)), 0)
            idx = self.model.index(row, col)
            selection = self.table.selectionModel()
            selection.select(idx, QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows)
            selection.setCurrentIndex(idx, QItemSelectionModel.SelectionFlag.NoUpdate)
            if reveal:
                self.table.scrollTo(idx, QAbstractItemView.ScrollHint.PositionAtCenter)
        finally:
            self._syncing = False

    def _highlight_row(self, row, token):
        if self._released or not self.is_open or self.dataset is None or self.table is None:
            return
        if self.table.isRowHidden(row):
            self._clear_highlights()
            self.row_state = "nascosta_da_filtro"
            self.status_label.setText(qt("qt.xy_points_filtered"))
            self.canvas.draw_idle()
            return

        matched = []
        offscreen = False
        for s, ring in zip(self._series, self._highlights):
            if not s.is_visible_series():
                ring.set_data([], [])
                ring.set_visible(False)
                continue
            pos = s.pos_for_token(token)
            if pos is not None and s.is_plotted_at(pos):
                x = float(s.pmap.x[pos])
                y = float(s.pmap.y[pos])
                marker = s.artist.get_marker()
                base_size = float(s.artist.get_markersize()) if marker not in ("None", "none", "", " ", None) else 6.0
                ring.set_markersize(max(11.0, base_size + 9.0))
                ring.set_data([x], [y])
                ring.set_visible(True)
                matched.append((s.name, x, y))
                axes = s.artist.axes
                x0, x1 = sorted(axes.get_xlim())
                y0, y1 = sorted(axes.get_ylim())
                if not (x0 <= x <= x1 and y0 <= y <= y1):
                    offscreen = True
            else:
                ring.set_data([], [])
                ring.set_visible(False)

        label = self._row_label(row)
        if matched:
            self.row_state = "tracciata"
            series_names = ", ".join(name for name, _, _ in matched)
            if offscreen:
                text = qt(
                    "qt.xy_source_row_offscreen",
                    row=row + 1,
                    label=label,
                    count=len(matched),
                    series=series_names,
                )
            elif len(matched) == 1:
                text = qt("qt.xy_source_row_highlighted_one", row=row + 1, label=label, series=series_names)
            else:
                text = qt(
                    "qt.xy_source_row_highlighted_many",
                    row=row + 1,
                    label=label,
                    count=len(matched),
                    series=series_names,
                )
            self.status_label.setText(text)
        else:
            self.row_state = "non_tracciata"
            has_excluded = row in self._excluded_rows
            if has_excluded:
                self.status_label.setText(qt("qt.xy_source_row_excluded", row=row + 1, label=label))
            elif not any(s.is_visible_series() for s in self._series):
                self.status_label.setText(qt("qt.xy_source_row_hidden_series", row=row + 1, label=label))
            else:
                self.status_label.setText(qt("qt.xy_source_row_unplotted", row=row + 1, label=label))
        self.canvas.draw_idle()

    def highlighted_points(self):
        """Return currently visible highlighted points in visible series order as ``[{"serie", "x", "y"}, ...]``."""
        points = []
        for s, ring in zip(self._series, self._highlights):
            if not ring.get_visible():
                continue
            xdata = ring.get_xdata()
            ydata = ring.get_ydata()
            for x, y in zip(xdata, ydata):
                points.append({"serie": s.name, "x": float(x), "y": float(y)})
        return points

    def selected_row_index(self):
        if self.table is None:
            return None
        selection = self.table.selectionModel()
        if selection is None or not selection.hasSelection():
            return None
        current = self.table.currentIndex()
        return current.row() if current.isValid() and 0 <= current.row() < len(self.dataset.raw) else None

    def selected_row_id(self):
        row = self.selected_row_index()
        return self._row_label(row) if row is not None else None

    def _on_table_current_changed(self, current, _previous):
        if self._syncing or self._released or not self.is_open:
            return
        if not current.isValid() or self.dataset is None or self._live_span_index is None:
            return
        row = current.row()
        if not (0 <= row < len(self.dataset.raw)):
            return
        self._syncing = True
        try:
            self.overlap_candidates = []
            token = self._live_span_index.token_at_row(row)
            self._selected_token = token
            self._save_session_state()
            self._highlight_row(row, token)
        finally:
            self._syncing = False

    def _can_pick_canvas(self, event):
        window = self.window
        return (
            not self._released
            and self.is_open
            and event.button == 1
            and not event.dblclick
            and window.page is self.page
            and window.job is None
            and window.gallery is None
            and not window.table_move.active
            and not window.xy_region_active()
            and not (window.plot_tools and window.plot_tools.mode)
            and not (window.drawing.controller and window.drawing.controller.mode)
            and not (window.insets.controller and window.insets.controller.mode)
            and not self.canvas.widgetlock.locked()
            and legend_at(event) is None
        )

    def _on_canvas_press(self, event):
        if not self._can_pick_canvas(event) or getattr(event, "_trama_xy_handled", False):
            return
        if self.explorer is not None and not self.explorer.isHidden():
            return
        if event.x is None or event.y is None or event.inaxes is None:
            return
        tolerance = 8 * self.canvas.device_pixel_ratio
        hits = []
        for s_idx, s in enumerate(self._series):
            if not s.is_visible_series():
                continue
            for dist_sq, pos in s.hits_at(event.x, event.y, tolerance):
                hits.append((dist_sq, s_idx, s, pos))
        if not hits:
            return
        event._trama_xy_handled = True

        ordered = sorted(hits, key=lambda h: (h[1], int(h[2].pmap.rows[h[3]])))
        seen = set()
        unique = []
        for dist_sq, s_idx, s, pos in ordered:
            token = s.token_for_pos(pos)
            key = token if token is not None else int(s.pmap.rows[pos])
            if key not in seen:
                seen.add(key)
                unique.append((dist_sq, s_idx, s, pos))

        if len(unique) > 1:
            closest = min(hits, key=lambda h: h[0])
            target_x = float(closest[2].pmap.x[closest[3]])
            self.overlap_candidates = [(s, pos) for _, _, s, pos in unique]
            if self.explorer is not None:
                self.explorer.open_panel(True)
                self.window.actions["inspect_xy_points"].setChecked(True)
                explorer_hits = []
                for _, _, s, pos in unique:
                    matched_series = next((es for es in self.explorer.series if es.artist is s.artist), None)
                    if matched_series is not None:
                        explorer_hits.append((matched_series, pos))
                if explorer_hits:
                    self.explorer.show_overlap(target_x, explorer_hits, focus_table=True)
                    return
            self._handle_overlap_prompt(self.overlap_candidates, target_x)
            return

        _, _, s, pos = unique[0]
        self._select_from_graph_observation(s, pos)

    def _handle_overlap_prompt(self, candidates, x=None):
        if self._syncing or self._released or not self.is_open:
            return
        self._syncing = True
        try:
            self.overlap_candidates = list(candidates)
            self._selected_token = None
            self.row_state = "sovrapposizione"
            if self.table is not None:
                self.table.clearSelection()
                self.table.setCurrentIndex(QModelIndex())
            self._clear_highlights()
            self.status_label.setText(
                qt("qt.xy_points_overlap", count=len(candidates), x=display(x) if x is not None else "")
            )
            self._save_session_state()
            self.canvas.draw_idle()
        finally:
            self._syncing = False

    def _on_explorer_overlap(self, candidates):
        if self._released or not self.is_open:
            return
        x = self.explorer.x if self.explorer is not None else None
        self._handle_overlap_prompt(candidates, x)

    def _on_explorer_chosen(self, series, pos):
        if self._released or not self.is_open:
            return
        self._select_from_graph_observation(series, pos)

    def _on_explorer_cleared(self):
        if self._syncing or self._released or not self.is_open:
            return
        self._syncing = True
        try:
            self.overlap_candidates = []
            self._selected_token = None
            if self.table is not None:
                self.table.clearSelection()
                self.table.setCurrentIndex(QModelIndex())
            self._clear_highlights()
            self._set_idle_status()
            self._save_session_state()
            self.canvas.draw_idle()
        finally:
            self._syncing = False

    def _select_from_graph_observation(self, series, pos):
        if self._syncing or self._released or not self.is_open:
            return
        if self.dataset is None or self._live_span_index is None:
            return
        pmap = point_map(series.artist)
        if pmap is None or pmap.row_spans is None or not (0 <= pos < len(pmap)):
            return
        token = token_at(pmap.row_spans, int(pmap.rows[pos]))
        live_row = self._live_span_index.row_of_token(token) if token is not None else None
        self._syncing = True
        try:
            if live_row is None or not (0 <= live_row < len(self.dataset.raw)):
                self._selected_token = None
                self.row_state = "assente"
                if self.table is not None:
                    self.table.clearSelection()
                    self.table.setCurrentIndex(QModelIndex())
                self._clear_highlights()
                self.status_label.setText(qt("qt.xy_source_row_missing"))
                self._save_session_state()
                self.canvas.draw_idle()
                return
            if self.table is not None and self.table.isRowHidden(live_row):
                self._selected_token = None
                self.row_state = "nascosta_da_filtro"
                self.table.clearSelection()
                self.table.setCurrentIndex(QModelIndex())
                self._clear_highlights()
                self.status_label.setText(qt("qt.xy_points_filtered"))
                self._save_session_state()
                self.canvas.draw_idle()
                return
            self._selected_token = token
            self._save_session_state()
            self._select_table_row(live_row, reveal=True)
            self._highlight_row(live_row, token)
        finally:
            self._syncing = False

    def _on_canvas_draw(self, _event):
        if self._released or not self.is_open or self.canvas.is_saving():
            return
        if self._build_series_and_highlights(force=False) and self._selected_token is not None:
            self._resolve_previous_selection()

    def open_source_sheet(self):
        if self._released or not self.title or self.title not in self.project.tables:
            return
        row = self.selected_row_index()
        title = self.title
        self.window.open_sheet(("data", title))
        if row is not None and self.window.selected == ("data", title) and self.window.sheet is not None:
            sheet = self.window.sheet
            if not sheet.isRowHidden(row) and row < len(sheet.model().frame):
                model = sheet.model()
                col = next((c for c in range(model.columnCount()) if not sheet.isColumnHidden(c)), 0)
                sheet.select_block(
                    row,
                    0,
                    row,
                    max(0, len(model.frame.columns) - 1),
                    current_row=row,
                    current_col=col,
                )
                sheet.scrollTo(model.index(row, col), QAbstractItemView.ScrollHint.PositionAtCenter)
                self.window.cell_changed(sheet.currentIndex())
                sheet.setFocus()

    def release(self):
        if self._released:
            return
        self._released = True
        for cid in self._mpl_cids.values():
            self.canvas.mpl_disconnect(cid)
        self._mpl_cids.clear()
        if self._theme_connected:
            try:
                theme.SIGNALS.changed.disconnect(self._on_theme_changed)
            except (RuntimeError, TypeError):
                pass
            self._theme_connected = False
        if self.explorer is not None:
            for signal, slot in (
                (self.explorer.observationChosen, self._on_explorer_chosen),
                (self.explorer.overlapPrompted, self._on_explorer_overlap),
                (self.explorer.selectionCleared, self._on_explorer_cleared),
            ):
                try:
                    signal.disconnect(slot)
                except (RuntimeError, TypeError):
                    pass
        self._clear_highlights(remove=True)
        self._series.clear()
        if self.table is not None:
            self.table.setModel(None)
            self.table = None
        self.model = None
