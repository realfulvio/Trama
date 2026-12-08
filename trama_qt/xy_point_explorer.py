"""Read the displayed observations of a native XY chart in Classic Qt."""

from bisect import bisect_right
import csv
from dataclasses import dataclass
from io import StringIO

import numpy as np
from PySide6.QtCore import QAbstractTableModel, QPointF, Qt
from PySide6.QtGui import QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QHBoxLayout, QLabel, QPushButton,
                               QTableView, QVBoxLayout, QWidget)

from analisi.axis_breaks import STATE_ATTR as AXIS_BREAKS_STATE
from analisi.grid_data import clipboard_decimal_mark
from analisi.point_style import point_map
from analisi.worksheet_column_identity import current_ids
from analisi.worksheet_row_identity import current_spans, row_of, token_at
from analisi.xy_series import XY_NAME_ATTR, XY_SOURCE_ATTR

from . import theme
from .models import display
from .strings import qt


def _artists(figure):
    primary = figure.axes[0]
    lines = {line.get_gid(): line for axes in figure.axes for line in axes.lines
             if hasattr(line, XY_SOURCE_ATTR)}
    return [lines[key] for key in getattr(primary, "_tramastat_xy_order", ()) if key in lines]


def can_explore(figure):
    return bool(figure is not None and figure.axes
                and figure.axes[0].get_xscale() in {"linear", "log"}
                and not getattr(figure.axes[0], AXIS_BREAKS_STATE, None) and _artists(figure))


@dataclass
class Series:
    artist: object
    points: object
    name: str
    sheet: str
    sheet_id: str | None
    column_id: str | None
    side: str
    order: np.ndarray
    x: np.ndarray
    worksheet_values: tuple

    @classmethod
    def from_artist(cls, artist, primary, fallback):
        points = point_map(artist)
        valid = points.drawn & np.isfinite(points.x) & np.isfinite(points.y)
        if artist.axes.get_xscale() == "log":
            valid &= points.x > 0
        if artist.axes.get_yscale() == "log":
            valid &= points.y > 0
        positions = np.flatnonzero(valid)
        order = positions[np.argsort(points.x[positions], kind="stable")]
        uid, sheet, column_id = getattr(artist, XY_SOURCE_ATTR)
        worksheet_values = tuple(points.data[column].array
                                 if points.data is not None and column in points.data else None
                                 for column in points.recipe)
        return cls(artist, points, getattr(artist, XY_NAME_ATTR), sheet or fallback,
                   uid, column_id, "Y" if artist.axes is primary else "Y2", order, points.x[order], worksheet_values)

    def values_at(self, position):
        row = int(self.points.rows[position])
        x, y = self.worksheet_values
        # Matplotlib draws doubles. Keep the worksheet values for the table and clipboard,
        # including integers outside the range where a double can represent every integer.
        return (row, x[row - 1] if x is not None else self.points.x[position],
                y[row - 1] if y is not None else self.points.y[position])

    def nearest(self, x, y, tolerance):
        axes = self.artist.axes
        if not axes.bbox.contains(x, y):
            return None
        transform = axes.transData
        low, high = sorted(transform.inverted().transform([(x - tolerance, y), (x + tolerance, y)])[:, 0])
        lo = self.x.searchsorted(low)
        hi = self.x.searchsorted(high, side="right")
        if hi <= lo:
            return None
        positions = self.order[lo:hi]
        pixel = transform.transform(np.column_stack((self.x[lo:hi], self.points.y[positions])))
        left, bottom, right, top = axes.bbox.extents
        clipped = ((pixel[:, 0] < left) | (pixel[:, 0] > right)
                   | (pixel[:, 1] < bottom) | (pixel[:, 1] > top))
        distance = (pixel[:, 0] - x)**2 + (pixel[:, 1] - y)**2
        distance[clipped] = np.inf
        index = distance.argmin()
        if distance[index] <= tolerance**2:
            return float(distance[index]), float(self.x[lo + index])


class Observations(QAbstractTableModel):
    HEADERS = ("qt.xy_points_series", "qt.xy_points_sheet", "qt.xy_points_row", "qt.xy_points_axis", "X", "Y")
    RIGHT = int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def __init__(self, parent):
        super().__init__(parent)
        self.ranges = []
        self.ends = []

    def show_x(self, series, x):
        self.beginResetModel()
        self.ranges.clear()
        self.ends.clear()
        if x is not None:
            count = 0
            for item in series:
                start, stop = item.x.searchsorted(x, side="left"), item.x.searchsorted(x, side="right")
                if stop > start:
                    self.ranges.append((item, start))
                    count += stop - start
                    self.ends.append(count)
        self.endResetModel()

    def observation(self, row):
        chunk = bisect_right(self.ends, row)
        item, start = self.ranges[chunk]
        offset = row - (self.ends[chunk - 1] if chunk else 0)
        return item, item.order[start + offset]

    def values(self, row):
        item, pos = self.observation(row)
        source_row, x, y = item.values_at(pos)
        return item.name, item.sheet, source_row, item.side, x, y

    def rowCount(self, parent=None):
        return 0 if (parent is not None and parent.isValid()) or not self.ends else int(self.ends[-1])

    def columnCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.HEADERS)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return display(self.values(index.row())[index.column()])
        if role == Qt.ItemDataRole.TextAlignmentRole and index.column() in (2, 4, 5):
            return self.RIGHT

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal:
            if role == Qt.ItemDataRole.DisplayRole:
                name = self.HEADERS[section]
                return qt(name) if section < 4 else name
            if role == Qt.ItemDataRole.TextAlignmentRole and section in (2, 4, 5):
                return self.RIGHT


class CursorLine(QWidget):
    """Qt overlay on the screen. The Matplotlib figure and its exports never contain it."""

    def __init__(self, canvas):
        super().__init__(canvas)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.canvas = canvas
        self.x = None
        self.hide()

    def place(self, x):
        self.x = x
        self.setGeometry(self.canvas.rect())
        self.setVisible(x is not None)
        if x is not None:
            self.raise_()
            self.update()

    def paintEvent(self, _event):
        axes = self.canvas.figure.axes[0]
        if self.x is None:
            return
        left, bottom, right, top = axes.bbox.extents
        x, _ = axes.get_xaxis_transform().transform((self.x, 0.))
        if left <= x <= right:
            scale = self.canvas.device_pixel_ratio
            painter = QPainter(self)
            pen = QPen(theme.color("snap_guide"), 1, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawLine(QPointF(x / scale, self.height() - top / scale),
                             QPointF(x / scale, self.height() - bottom / scale))


class PointExplorer(QWidget):
    def __init__(self, window, page, canvas, run):
        super().__init__(page)
        self.setObjectName("xyPointExplorer")
        self.window, self.canvas, self.run = window, canvas, run
        self.model = Observations(self)
        self.line = CursorLine(canvas)
        self.chart_minimum = canvas.minimumHeight()
        self.series = []
        self.x = None
        self.locked = False
        self.callbacks = {}
        self.series_signature = ()
        self.source_sheet = None
        if run.source is not None:
            upstream = next((other for other in window.project.runs if other.uid == run.source.analysis_id), None)
            self.source_sheet = upstream.name if upstream is not None else run.source.table

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        self.hint = QLabel()
        self.hint.setObjectName("infoBanner")
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.table = QTableView()
        self.table.setObjectName("xyPointObservations")
        self.table.setAccessibleName(qt("qt.xy_points_action"))
        self.table.setModel(self.model)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(22)
        self.table.setMaximumHeight(101)
        self.table.setMinimumHeight(52)
        self.table.horizontalHeader().setStretchLastSection(True)
        for column, width in enumerate((82, 90, 43, 45, 70)):
            self.table.setColumnWidth(column, width)
        self.table.selectionModel().currentChanged.connect(self._selection)
        self.table.activated.connect(self._go)
        layout.addWidget(self.table)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.previous = self._button(buttons, "qt.xy_points_previous", lambda: self.step(-1), "arrow-left")
        self.next = self._button(buttons, "qt.xy_points_next", lambda: self.step(1), "arrow-right")
        buttons.addStretch(1)
        self.copy = self._button(buttons, "qt.xy_points_copy", self.copy_values)
        self.go = self._button(buttons, "qt.xy_points_go", self._go)
        self.shortcuts = []
        for parent in (self, canvas):
            shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), parent)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self.release_x)
            shortcut.setEnabled(False)
            self.shortcuts.append(shortcut)
        self.hide()

    def _button(self, layout, key, handler, icon=None):
        label = qt(key)
        button = QPushButton(label)
        if icon:
            button.setText("")
            button.setIcon(theme.icon(icon))
            button.setAccessibleName(label)
            button.setToolTip(label)
            button.setFixedWidth(36)
        button.clicked.connect(handler)
        layout.addWidget(button)
        return button

    def _visible_series(self):
        return [item for item in self.series if item.artist.get_visible()
                and (item.artist.get_marker() not in ("None", "none", "", " ", None)
                     or item.artist.get_linestyle() not in ("None", "none", "", " ", None))]

    def open_panel(self, value, *, focus=False):
        self.canvas.setMinimumHeight(100 if value else self.chart_minimum)
        if value:
            self._refresh_series()
            if not self.callbacks:
                self.callbacks = {
                    event: self.canvas.mpl_connect(event, handler) for event, handler in (
                        ("motion_notify_event", self._motion), ("button_press_event", self._press),
                        ("figure_leave_event", self._leave), ("draw_event", self._drawn))
                }
            self.show()
        else:
            self.disconnect()
            self.hide()
        for shortcut in self.shortcuts:
            shortcut.setEnabled(value)
        self.locked = False
        self._show_x(None, force=True)
        if focus:
            (self.next if value else self.canvas).setFocus()

    def disconnect(self):
        for callback in self.callbacks.values():
            self.canvas.mpl_disconnect(callback)
        self.callbacks.clear()
        self.series.clear()
        self.series_signature = ()

    def _refresh_series(self):
        figure = self.canvas.figure
        artists = _artists(figure) if can_explore(figure) else []
        signature = tuple((artist, artist.get_visible(), artist.get_marker(), artist.get_linestyle(),
                           artist.axes.get_xscale(), artist.axes.get_yscale()) for artist in artists)
        if signature == self.series_signature:
            return False
        self.series_signature = signature
        self.series = [Series.from_artist(artist, figure.axes[0], self.source_sheet or self.run.title)
                       for artist in artists]
        return True

    def _available(self):
        window = self.window
        return (not self.isHidden() and window.page is self.parentWidget() and window.job is None
                and window.gallery is None and not window.table_move.active
                and not (window.drawing.controller and window.drawing.controller.mode)
                and not (window.insets.controller and window.insets.controller.mode)
                and not self.canvas.widgetlock.locked())

    def _event_x(self, event):
        if event.x is None or event.y is None or event.inaxes is None:
            return None
        tolerance = 8 * self.canvas.device_pixel_ratio
        matches = [point for item in self._visible_series()
                   if (point := item.nearest(event.x, event.y, tolerance)) is not None]
        return min(matches, key=lambda match: match[0])[1] if matches else None

    def _motion(self, event):
        if self._available() and not self.locked and event.button is None:
            self._show_x(self._event_x(event))

    def _press(self, event):
        if event.button == 1 and not event.dblclick and self._available():
            x = self._event_x(event)
            if x is not None:
                self.locked = True
                self._show_x(x, force=True, select=True)

    def _leave(self, _event):
        if not self.locked:
            self._show_x(None)

    def _drawn(self, _event):
        if self.canvas.is_saving():
            return
        if self._refresh_series():
            self.locked = False
            self._show_x(None)
        else:
            self.line.place(self.x)

    def _show_x(self, x, *, force=False, select=False):
        if not force and x == self.x:
            return
        self.x = x
        series = self._visible_series()
        self.model.show_x(series, x)
        self.line.place(x)
        hint = "qt.xy_points_locked" if self.locked else "qt.xy_points_current"
        if x is None:
            hint = "qt.xy_points_hint" if any(len(item.x) for item in series) else "qt.xy_points_empty"
        self.hint.setText(qt(hint, x=display(x)))
        has_points = any(len(item.x) for item in series)
        self.previous.setEnabled(has_points)
        self.next.setEnabled(has_points)
        self.copy.setEnabled(bool(self.model.rowCount()))
        self.go.setEnabled(False)
        self.go.setToolTip("")
        if select and self.model.rowCount():
            self.table.setCurrentIndex(self.model.index(0, 0))

    def step(self, direction):
        candidates = []
        for series in self._visible_series():
            values = series.x
            if not len(values):
                continue
            if self.x is None:
                index = 0 if direction > 0 else len(values) - 1
            elif direction > 0:
                index = values.searchsorted(self.x, side="right")
            else:
                index = values.searchsorted(self.x, side="left") - 1
            if 0 <= index < len(values):
                candidates.append(values[index])
        if candidates:
            self.locked = True
            target = min(candidates) if direction > 0 else max(candidates)
            self._show_x(float(target), select=True)

    def release_x(self):
        if self.locked:
            self.locked = False
            self._show_x(None)
        else:
            self.window.toggle_xy_points()

    def _source(self):
        current = self.table.currentIndex()
        if not self.locked or not current.isValid():
            return None, ""
        if self.source_sheet is not None:
            return None, qt("qt.xy_points_result", sheet=self.source_sheet)
        item, pos = self.model.observation(current.row())
        project = self.window.project
        if item.sheet_id:
            found = next(((title, ds) for title, ds in project.tables.items() if ds.uid == item.sheet_id), None)
        else:
            dataset = project.tables.get(item.sheet)
            found = (item.sheet, dataset) if dataset is not None else None
        fallback = qt("qt.xy_points_unavailable")
        if found is None:
            return None, fallback
        title, dataset = found
        spans = item.points.row_spans
        token = token_at(spans, int(item.points.rows[pos])) if spans is not None else None
        row = row_of(current_spans(dataset.raw) or (), token) if token is not None else None
        if row is None:
            return None, fallback
        ids = current_ids(dataset.raw, dataset.formulas)
        name = next((name for name, token in ids.items() if token == item.column_id), None) if item.column_id else None
        if name is None:
            return None, fallback
        mask = self.window.row_filter.active_mask(project, dataset)
        if mask is not None and (row > len(mask) or not mask[row - 1]):
            return None, qt("qt.xy_points_filtered")
        return (title, row - 1, name), ""

    def _selection(self, *_):
        target, reason = self._source()
        self.go.setEnabled(target is not None)
        self.go.setToolTip(reason)
        self.go.setAccessibleDescription(reason)
        if reason:
            self.hint.setText(reason)
        elif self.locked:
            self.hint.setText(qt("qt.xy_points_locked", x=display(self.x)))

    def _go(self, *_):
        if not self._available():
            return
        target, reason = self._source()
        if target is None:
            if reason:
                self.window.status(reason)
            return
        title, row, name = target
        self.window.show_sheet("data", title)
        sheet = self.window.sheet
        model = sheet.model()
        column = model.frame.columns.get_loc(name)
        sheet.select_block(row, column, row, column)
        sheet.scrollTo(model.index(row, column), QAbstractItemView.ScrollHint.PositionAtCenter)
        self.window.cell_changed(sheet.currentIndex())
        sheet.setFocus()

    def copy_values(self):
        if not self.model.rowCount():
            return
        output = StringIO()
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow([self.model.headerData(i, Qt.Orientation.Horizontal)
                         for i in range(self.model.columnCount())])
        decimal_mark = clipboard_decimal_mark()
        for row in range(self.model.rowCount()):
            series, title, source_row, side, x, y = self.model.values(row)
            writer.writerow((series, title, source_row, side, display(x).replace(".", decimal_mark),
                             display(y).replace(".", decimal_mark)))
        QApplication.clipboard().setText(output.getvalue())
        self.window.status(qt("qt.xy_points_copied"))
