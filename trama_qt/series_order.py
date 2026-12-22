"""Visual drawing-order dialog for native series: samples, block drag and isolated preview."""
from copy import deepcopy
import json
from typing import NamedTuple
import uuid

from PySide6.QtCore import QMimeData, QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QDrag, QFont, QFontMetrics, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog, QDialogButtonBox, QFrame, QGroupBox,
                               QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QScrollArea, QSizePolicy, QStyle, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from analisi.category_graphs import PERCENT_STACKED, STACKED_PLACEMENTS, grouped_graph_metadata

from . import theme
from .series_order_preview import (SeriesOrderPreview, capture_preview_model, neutral_sample, render_preview,
                                   render_samples)
from .strings import qt
from .theme import fit_dialog


MIME_TYPE = "application/x-trama-series-order"
ROW_HEIGHT = 56
AXIS_ROLE = int(Qt.ItemDataRole.UserRole) + 1
ROLE_TEXT = int(Qt.ItemDataRole.UserRole) + 2


class SeriesOrderEntry(NamedTuple):
    key: str
    name: str


def _entry_key(item):
    return getattr(item, "key", getattr(item, "name", str(item)))


def _entry_name(item):
    return getattr(item, "name", getattr(item, "label", _entry_key(item)))


def _blocks(keys, selected):
    selected = set(selected)
    blocks = []
    start = None
    for index, key in enumerate(keys):
        if key in selected and start is None:
            start = index
        elif key not in selected and start is not None:
            blocks.append((start, index - 1))
            start = None
    if start is not None:
        blocks.append((start, len(keys) - 1))
    return blocks


def move_blocks(keys, selected, step):
    """Move every contiguous selected block by one position without reversing it."""
    order = list(keys)
    blocks = _blocks(order, selected)
    if step < 0:
        for start, end in blocks:
            if start > 0:
                order[start - 1:end + 1] = [*order[start:end + 1], order[start - 1]]
    elif step > 0:
        for start, end in reversed(blocks):
            if end < len(order) - 1:
                order[start:end + 2] = [order[end + 1], *order[start:end + 1]]
    return order


def compact_selection(keys, selected, edge):
    order = list(keys)
    chosen = set(selected)
    picked = [key for key in order if key in chosen]
    rest = [key for key in order if key not in chosen]
    return picked + rest if edge == 0 else rest + picked


class SeriesOrderDelegate(QStyledItemDelegate):
    """Paint the real sample, the full name and readable axis/depth badges inside each row."""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    def sizeHint(self, option, index):
        return QSize(240, ROW_HEIGHT)

    def paint(self, painter, option, index):
        owner = self.owner
        row = index.row()
        key = index.data(Qt.ItemDataRole.UserRole)
        name = index.data(Qt.ItemDataRole.DisplayRole) or ""
        rect = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        focused = bool(option.state & QStyle.StateFlag.State_HasFocus)
        painter.save()
        try:
            if selected:
                painter.fillRect(rect, theme.color("tint"))
            elif hover:
                painter.fillRect(rect, theme.color("hover"))
            else:
                painter.fillRect(rect, theme.color("panel"))
            if selected and focused:
                pen = QPen(theme.color("accent"))
                pen.setWidthF(1.0)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(rect.adjusted(1, 1, -1, -1))

            sample_rect = QRectF(rect.left() + 7, rect.top() + (rect.height() - 24) / 2.0, 46, 24)
            image = owner.sample_for(key)
            if image is not None and not image.isNull():
                ratio = image.devicePixelRatio() or 1.0
                logical_w, logical_h = image.width() / ratio, image.height() / ratio
                scale = min(1.0, sample_rect.width() / logical_w, sample_rect.height() / logical_h)
                target_w, target_h = max(1.0, logical_w * scale), max(1.0, logical_h * scale)
                target = QRectF(sample_rect.center().x() - target_w / 2.0,
                                sample_rect.center().y() - target_h / 2.0, target_w, target_h)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                painter.drawImage(target, image)

            text_left = rect.left() + 60
            text_right = rect.right() - 8
            available = max(20, text_right - text_left)
            name_font = QFont(option.font)
            name_font.setBold(selected and focused)
            painter.setFont(name_font)
            metrics = QFontMetrics(name_font)
            elided = metrics.elidedText(name, Qt.TextElideMode.ElideMiddle, available)
            painter.setPen(theme.color("text"))
            painter.drawText(QRectF(text_left, rect.top() + 5, available, rect.height() / 2.0 - 4),
                             int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), elided)

            axis_text, role_text = owner.row_meta(key, row)
            badge_font = QFont(option.font)
            badge_font.setPointSizeF(max(7.0, badge_font.pointSizeF() - 1.6))
            painter.setFont(badge_font)
            metrics = QFontMetrics(badge_font)
            x = float(text_left)
            y = rect.top() + rect.height() / 2.0 + 3
            height = 18.0
            for text, primary_badge in ((role_text, True), (axis_text, False)):
                if not text:
                    continue
                width = metrics.horizontalAdvance(text) + 12
                if x + width > text_right:
                    width = max(18.0, text_right - x)
                badge = QRectF(x, y, min(width, text_right - x), height)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(theme.color("accent" if primary_badge and selected else "panel2"))
                painter.drawRoundedRect(badge, 4.0, 4.0)
                painter.setPen(theme.color("on_accent" if primary_badge and selected else "text2"))
                painter.drawText(badge, int(Qt.AlignmentFlag.AlignCenter),
                                 metrics.elidedText(text, Qt.TextElideMode.ElideRight, max(10, int(badge.width() - 8))))
                x += badge.width() + 5
                if x >= text_right:
                    break
        finally:
            painter.restore()


class SeriesOrderList(QListWidget):
    """Extended selection, block drag/drop with insertion line, Alt navigation and autoscroll."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setDragEnabled(False)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.setDropIndicatorShown(False)
        self.setTabKeyNavigation(False)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setItemDelegate(SeriesOrderDelegate(owner))
        self._press_pos = QPoint()
        self._press_row = -1
        self._drag_active = False
        self._drag_cancel_requested = False
        self._drag_keys = []
        self._drag_source_group = None
        self._drop_gap = None
        self._drop_indicator_y = None
        self._last_drag_pos = None
        self._autoscroll = QTimer(self)
        self._autoscroll.setInterval(20)
        self._autoscroll.timeout.connect(self._autoscroll_step)

    # -- selection helpers ------------------------------------------------------------------------
    def setCurrentRow(self, row):
        """Select only the requested row, as a plain click without modifiers does."""
        self.clearSelection()
        super().setCurrentRow(row)

    def selected_rows(self):
        rows = sorted(index.row() for index in self.selectionModel().selectedRows())
        if not rows and self.currentRow() >= 0:
            rows = [self.currentRow()]
        return rows

    def selected_keys(self):
        rows = self.selected_rows()
        if not rows:
            return []
        order = [self.item(row).data(Qt.ItemDataRole.UserRole) for row in range(self.count())]
        return [order[row] for row in rows if 0 <= row < len(order)]

    def is_dragging(self):
        return self._drag_active

    @property
    def drop_gap(self):
        return self._drop_gap

    @property
    def drop_indicator_y(self):
        return self._drop_indicator_y

    # -- focus / keyboard -------------------------------------------------------------------------
    def keyPressEvent(self, event):
        alt = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
        key = event.key()
        if alt and key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Home, Qt.Key.Key_End):
            if key == Qt.Key.Key_Up:
                self.owner.move(-1)
            elif key == Qt.Key.Key_Down:
                self.owner.move(1)
            elif key == Qt.Key.Key_Home:
                self.owner.move_to_edge(0)
            else:
                self.owner.move_to_edge(1)
            event.accept()
            return
        if key == Qt.Key.Key_Escape and self._drag_active:
            self.cancel_drag()
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.ignore()
            return
        super().keyPressEvent(event)

    # -- mouse / drag -----------------------------------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            index = self.indexAt(self._press_pos)
            self._press_row = index.row() if index.isValid() else -1
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._press_row >= 0 and not self._drag_active:
            distance = (event.position().toPoint() - self._press_pos).manhattanLength()
            if distance >= QApplication.startDragDistance():
                self._start_drag()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._press_row = -1
        super().mouseReleaseEvent(event)

    def _drag_pixmap(self, keys):
        width, height = 260, 36
        pixmap = QPixmap(width, height)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(QPen(theme.color("accent"), 1.0))
            painter.setBrush(theme.color("panel"))
            painter.drawRoundedRect(QRectF(0.5, 0.5, width - 1, height - 1), 5.0, 5.0)
            names = []
            for row in range(self.count()):
                item = self.item(row)
                if item.data(Qt.ItemDataRole.UserRole) in keys:
                    names.append(item.text())
            label = qt("qt.series_order_drag_count", count=len(keys))
            if names:
                label += " — " + names[0]
                if len(names) > 1:
                    label += " …"
            painter.setPen(theme.color("text"))
            font = painter.font()
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(QRectF(10, 0, width - 20, height), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                             QFontMetrics(font).elidedText(label, Qt.TextElideMode.ElideRight, width - 20))
        finally:
            painter.end()
        return pixmap

    def _start_drag(self):
        rows = self.selected_rows()
        if self._press_row not in rows:
            rows = [self._press_row] if self._press_row >= 0 else rows
            self.clearSelection()
            if self._press_row >= 0:
                self.item(self._press_row).setSelected(True)
                self.setCurrentRow(self._press_row)
        if not rows:
            return
        keys = []
        for row in rows:
            item = self.item(row)
            if item is not None:
                keys.append(item.data(Qt.ItemDataRole.UserRole))
        keys = [key for key in self.owner.current_keys() if key in set(keys)]
        if not keys:
            return
        self._drag_keys = keys
        self._drag_source_group = self.owner.group_token(self.owner.current_index)
        self._drag_active = True
        self._drag_cancel_requested = False
        self._drop_gap = None
        self._drop_indicator_y = None
        self._last_drag_pos = None
        self.owner.set_dragging(True)
        mime = QMimeData()
        mime.setData(MIME_TYPE, json.dumps({
            "dialog": self.owner.dialog_token, "group": self._drag_source_group, "keys": keys,
        }).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(self._drag_pixmap(keys))
        drag.setHotSpot(QPoint(18, 18))
        self._autoscroll.start()
        try:
            drag.exec(Qt.DropAction.MoveAction, Qt.DropAction.MoveAction)
        finally:
            self._autoscroll.stop()
            self._drag_active = False
            self._drag_keys = []
            self._drag_source_group = None
            self._drop_gap = None
            self._drop_indicator_y = None
            self._last_drag_pos = None
            self.owner.set_dragging(False)
            self.owner.set_drop_state(None, None)
            self.viewport().update()
            self.setFocus()

    def _event_pos(self, event):
        pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
        if self.viewport().rect().contains(pos):
            return pos
        return self.viewport().mapFrom(self, pos)

    def _remaining_rows(self, keys=None):
        rows = self.selected_rows()
        if keys is not None:
            order = [self.item(row).data(Qt.ItemDataRole.UserRole) for row in range(self.count())]
            wanted = set(keys)
            rows = [row for row, key in enumerate(order) if key in wanted]
        return [row for row in range(self.count()) if row not in set(rows)]

    def _gap_at(self, pos):
        remaining = self._remaining_rows(self._drag_keys if self._drag_keys else None)
        if not remaining:
            return 0
        gap = 0
        for row in remaining:
            rect = self.visualItemRect(self.item(row))
            if pos.y() >= rect.center().y():
                gap += 1
            else:
                break
        return gap

    def _indicator_y(self, gap):
        remaining = self._remaining_rows(self._drag_keys if self._drag_keys else None)
        if not remaining:
            return 4
        viewport = self.viewport().rect()
        if gap >= len(remaining):
            rect = self.visualItemRect(self.item(remaining[-1]))
            y = rect.bottom() + 1
        else:
            rect = self.visualItemRect(self.item(remaining[gap]))
            y = rect.top()
        return max(0, min(viewport.height() - 1, y))

    def _update_drop_preview(self, pos, *, force_gap=None):
        gap = self._gap_at(pos) if force_gap is None else force_gap
        self._last_drag_pos = pos
        self._drop_gap = gap
        self._drop_indicator_y = self._indicator_y(gap)
        self.owner.set_drop_state(gap, self._drop_indicator_y)
        self.viewport().update()

    def _autoscroll_step(self):
        if not self._drag_active or self._last_drag_pos is None:
            return
        pos = self._last_drag_pos
        viewport = self.viewport().rect()
        bar = self.verticalScrollBar()
        if pos.y() < 26 and bar.value() > bar.minimum():
            bar.setValue(max(bar.minimum(), bar.value() - 48))
        elif pos.y() > viewport.height() - 26 and bar.value() < bar.maximum():
            bar.setValue(min(bar.maximum(), bar.value() + 48))
        if self._drop_gap is not None:
            self._drop_gap = self._gap_at(pos)
            self._drop_indicator_y = self._indicator_y(self._drop_gap)
            self.owner.set_drop_state(self._drop_gap, self._drop_indicator_y)
            self.viewport().update()

    def _valid_mime(self, mime):
        if not mime.hasFormat(MIME_TYPE):
            return None
        try:
            payload = json.loads(bytes(mime.data(MIME_TYPE)).decode("utf-8"))
        except (UnicodeDecodeError, ValueError, TypeError):
            return None
        if (not isinstance(payload, dict) or payload.get("dialog") != self.owner.dialog_token
                or payload.get("group") != self.owner.group_token(self.owner.current_index)
                or not isinstance(payload.get("keys"), list) or not payload["keys"]):
            return None
        current = set(self.owner.current_keys())
        if any(key not in current for key in payload["keys"]):
            return None
        return payload

    def dragEnterEvent(self, event):
        self._drag_cancel_requested = False
        payload = self._valid_mime(event.mimeData())
        if payload is None:
            event.ignore()
            return
        self._drag_active = True
        if not self._drag_keys:
            self._drag_keys = list(payload["keys"])
        self._update_drop_preview(self._event_pos(event))
        event.setDropAction(Qt.DropAction.MoveAction)
        event.accept()
        self._autoscroll.start()

    def dragMoveEvent(self, event):
        payload = self._valid_mime(event.mimeData())
        if self._drag_cancel_requested or payload is None:
            event.ignore()
            return
        self._drag_active = True
        if not self._drag_keys:
            self._drag_keys = list(payload["keys"])
        self._update_drop_preview(self._event_pos(event))
        event.setDropAction(Qt.DropAction.MoveAction)
        event.accept()
        self._autoscroll.start()

    def dragLeaveEvent(self, event):
        self._autoscroll.stop()
        self._drop_gap = None
        self._drop_indicator_y = None
        self.owner.set_drop_state(None, None)
        self.viewport().update()
        event.accept()

    def dropEvent(self, event):
        self._autoscroll.stop()
        payload = None if self._drag_cancel_requested else self._valid_mime(event.mimeData())
        pos = self._event_pos(event)
        if payload is None or not self.viewport().rect().contains(pos):
            self._drop_gap = None
            self._drop_indicator_y = None
            self.owner.set_drop_state(None, None)
            self.viewport().update()
            event.ignore()
            return
        gap = self._gap_at(pos)
        self._drop_gap = None
        self._drop_indicator_y = None
        self._drag_active = False
        self._drag_keys = []
        self.owner.set_drop_state(None, None)
        self.viewport().update()
        changed = self.owner.drop_selected_at(gap, source_keys=payload["keys"],
                                              source_group=payload["group"])
        if changed:
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:
            event.ignore()

    def cancel_drag(self):
        if not self._drag_active:
            return
        self._drag_cancel_requested = True
        self._autoscroll.stop()
        self._drop_gap = None
        self._drop_indicator_y = None
        self._drag_active = False
        self.owner.set_drop_state(None, None)
        self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._drop_indicator_y is None or not self._drag_active:
            return
        painter = QPainter(self.viewport())
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            width = self.viewport().width()
            y = float(self._drop_indicator_y)
            pen = QPen(theme.color("accent"))
            pen.setWidthF(3.0)
            painter.setPen(pen)
            painter.drawLine(QPoint(6, int(y)), QPoint(max(6, width - 6), int(y)))
            painter.setBrush(theme.color("accent"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(2, y - 4, 9, 9))
        finally:
            painter.end()


class SeriesOrderDialog(QDialog):
    """Keep the drawing order of each axes in a separate list, with visual samples and preview."""

    PREVIEW_DELAY_MS = 130
    WIDE_LAYOUT = 900

    def __init__(self, parent, groups, defaults, primary, *, grouped=False, preview_options=None, preview_style=None):
        super().__init__(parent)
        self.setWindowTitle(qt("qt.series_drawing_order"))
        self.axes_groups = [(axes, list(items)) for axes, items in groups]
        self.groups = [list(items) for _, items in groups]
        self.defaults = [list(items) for _, items in defaults]
        self.primary = primary
        self.grouped = grouped
        self.preview_options = deepcopy(preview_options or {})
        self.preview_style = deepcopy(preview_style or {})
        self.dialog_token = uuid.uuid4().hex
        self.order = None
        self.use_default = False
        self.figure = None
        for axes, _items in self.axes_groups:
            if getattr(axes, "figure", None) is not None:
                self.figure = axes.figure
                break
        self._wide_layout = None
        self._theme_connected = False
        self._dragging = False
        self._drop_gap = None
        self._drop_indicator_y = None
        self.sample_images = {}
        self.sample_descriptions = {}
        self.unsupported_samples = set()
        self.preview_state = None
        self.preview_order_by_axis = {}
        self.preview_images = {}
        self.preview_generation = 0
        self.preview_render_count = 0
        self.preview_message = ""

        self._dpr = max(1.0, float(QApplication.primaryScreen().devicePixelRatio()
                                   if QApplication.primaryScreen() is not None else 1.0))
        self.preview_model = capture_preview_model(
            self.figure, self.axes_groups, grouped=grouped, primary=primary,
            options=self.preview_options, style=self.preview_style,
        )
        entries = []
        for _axes, items in self.axes_groups:
            for item in items:
                entries.append((_entry_key(item), _entry_name(item), grouped))
        fallbacks = {}
        for group in self.preview_model.groups:
            for series in group.series:
                if series.fallback_proxy is not None:
                    fallbacks[series.key] = series.fallback_proxy
        samples = render_samples(self.figure, entries, fallbacks, dpr=self._dpr)
        self.sample_images = samples["images"]
        self.sample_descriptions = samples["descriptions"]
        self.unsupported_samples = set(samples["unsupported"])
        self.sample_background = samples["background"]

        self._build_ui()
        self._connect_signals()
        theme.SIGNALS.changed.connect(self._theme_changed)
        self._theme_connected = True
        self.refresh_list()
        fit_dialog(self, 1040, 690)
        self._reflow(force=True)
        self._refresh_preview_now()
        self._update_buttons()
        QTimer.singleShot(0, self._initial_focus)

    # -- construction -----------------------------------------------------------------------------
    def _initial_focus(self):
        if self.isVisible() and self.list.count():
            self.list.setFocus(Qt.FocusReason.OtherFocusReason)
            if self.list.currentRow() < 0:
                self.list.setCurrentRow(0)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        hint_key = "qt.series_order_hint_dual" if len(self.axes_groups) > 1 else "qt.series_order_hint"
        self.hint = QLabel(qt("qt.grouped_series_order_hint" if self.grouped else hint_key))
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(6)
        self.axis = QComboBox()
        self.axis.setAccessibleName(qt("qt.series_order_axis"))
        for index, (axes, _items) in enumerate(self.axes_groups):
            self.axis.addItem(qt("qt.series_order_left" if axes is self.primary else "qt.series_order_right"))
        self.axis.setVisible(len(self.axes_groups) > 1)
        body_layout.addWidget(self.axis)

        list_row = QHBoxLayout()
        list_row.setSpacing(8)
        self.list = SeriesOrderList(self)
        self.list.setAccessibleName(qt("qt.grouped_series_order_list" if self.grouped else "qt.series_order_list"))
        self.list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        list_row.addWidget(self.list, 1)

        controls = QVBoxLayout()
        controls.setSpacing(6)
        grouped_update = "qt.series_order_up" if self.grouped else "qt.series_order_back"
        grouped_front = "qt.series_order_down" if self.grouped else "qt.series_order_front"
        self.top = self.first = self.to_top = QPushButton(qt("qt.series_order_top"))
        self.back = QPushButton(qt(grouped_update))
        self.front = QPushButton(qt(grouped_front))
        self.bottom = self.last = self.to_bottom = QPushButton(qt("qt.series_order_bottom"))
        self.top.setToolTip(qt("qt.series_order_top_tooltip"))
        self.back.setToolTip(qt("qt.series_order_back_tooltip"))
        self.front.setToolTip(qt("qt.series_order_front_tooltip"))
        self.bottom.setToolTip(qt("qt.series_order_bottom_tooltip"))
        self.top.clicked.connect(lambda: self.move_to_edge(0))
        self.back.clicked.connect(lambda: self.move(-1))
        self.front.clicked.connect(lambda: self.move(1))
        self.bottom.clicked.connect(lambda: self.move_to_edge(1))
        for button in (self.top, self.back, self.front, self.bottom):
            button.setAutoDefault(False)
            controls.addWidget(button)
        controls.addStretch(1)
        list_row.addLayout(controls)
        body_layout.addLayout(list_row, 1)

        self.drag_hint = QLabel(qt("qt.series_order_drag_hint"))
        self.drag_hint.setObjectName("muted")
        self.drag_hint.setWordWrap(True)
        body_layout.addWidget(self.drag_hint)
        self.sample_hint = QLabel(qt("qt.series_order_sample_unsupported_hint"))
        self.sample_hint.setObjectName("muted")
        self.sample_hint.setWordWrap(True)
        self.sample_hint.setVisible(bool(self.unsupported_samples))
        body_layout.addWidget(self.sample_hint)

        self.fields_panel = QWidget()
        panel_layout = QVBoxLayout(self.fields_panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.addWidget(body)
        self.fields_scroll = QScrollArea()
        self.fields_scroll.setObjectName("seriesOrderFieldsScroll")
        self.fields_scroll.setWidgetResizable(True)
        self.fields_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.fields_scroll.setWidget(self.fields_panel)

        self.preview_group = QGroupBox(qt("qt.series_order_preview_title"))
        preview_layout = QVBoxLayout(self.preview_group)
        preview_layout.setContentsMargins(6, 6, 6, 6)
        self.preview_scroll = QScrollArea()
        self.preview_scroll.setObjectName("seriesOrderPreviewScroll")
        self.preview_scroll.setWidgetResizable(True)
        self.preview_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.preview_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.preview = SeriesOrderPreview()
        self.preview.setAccessibleName(qt("qt.series_order_preview_title"))
        self.preview_scroll.setWidget(self.preview)
        preview_layout.addWidget(self.preview_scroll, 1)
        self.preview_note = QLabel()
        self.preview_note.setObjectName("muted")
        self.preview_note.setWordWrap(True)
        self.preview_note.setVisible(False)
        preview_layout.addWidget(self.preview_note)

        self.content = QWidget()
        self.content_layout = QGridLayout(self.content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setHorizontalSpacing(10)
        self.content_layout.setVerticalSpacing(10)
        layout.addWidget(self.content, 1)

        self.problem = QLabel()
        self.problem.setObjectName("errorBanner")
        self.problem.setWordWrap(True)
        self.problem.setVisible(False)
        layout.addWidget(self.problem)

        buttons = QDialogButtonBox()
        self.reset_button = buttons.addButton(qt("qt.series_order_reset"), QDialogButtonBox.ButtonRole.ResetRole)
        self.reset_button.setToolTip(qt("qt.series_order_reset_tooltip"))
        self.apply_button = buttons.addButton(qt("qt.series_order_apply"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.cancel_button = buttons.addButton(qt("qt.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        self.apply = self.apply_button
        self.cancel = self.cancel_button
        self.reset_button.clicked.connect(self.reset)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.apply_button.setAutoDefault(True)
        self.apply_button.setDefault(True)
        if hasattr(self.parent(), "show_shortcuts"):
            self._shortcut = QShortcut(QKeySequence("F1"), self, self.parent().show_shortcuts)

    def _connect_signals(self):
        self.axis.currentIndexChanged.connect(self.refresh_list)
        self.list.currentRowChanged.connect(self._selection_changed)
        self.list.itemSelectionChanged.connect(self._selection_changed)
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(self.PREVIEW_DELAY_MS)
        self._preview_timer.timeout.connect(self._refresh_preview_now)

    # -- data helpers -----------------------------------------------------------------------------
    @property
    def current_index(self):
        return max(0, self.axis.currentIndex()) if self.axes_groups else 0

    def current_items(self):
        return self.groups[self.current_index] if self.groups else []

    def current_keys(self):
        return [_entry_key(item) for item in self.current_items()]

    def group_token(self, index):
        if index < 0 or index >= len(self.axes_groups):
            return ""
        return f"{self.dialog_token}:{index}"

    def drag_mime(self, keys):
        mime = QMimeData()
        mime.setData(MIME_TYPE, json.dumps({
            "dialog": self.dialog_token, "group": self.group_token(self.current_index), "keys": list(keys),
        }).encode("utf-8"))
        return mime

    def _sample_for(self, key):
        return self.sample_images.get(key)

    def sample_for(self, key):
        return self._sample_for(key)

    def _axis_text(self, group_index):
        if len(self.axes_groups) <= 1:
            return qt("qt.series_order_axis")
        if group_index < len(self.axes_groups):
            axes = self.axes_groups[group_index][0]
            return qt("qt.series_order_left" if axes is self.primary else "qt.series_order_right")
        return qt("qt.series_order_axis_n", number=group_index + 1)

    def _grouped_layout(self):
        try:
            axes, _items = self.axes_groups[self.current_index]
            metadata = grouped_graph_metadata(axes) or {}
            return metadata.get("layout") or ""
        except (IndexError, AttributeError):
            return ""

    def _role_text(self, group_index, row):
        count = len(self.groups[group_index]) if group_index < len(self.groups) else 0
        if count <= 0:
            return ""
        background, foreground = qt("qt.series_order_background"), qt("qt.series_order_foreground")
        if self.grouped:
            layout = self._grouped_layout()
            stacked = layout in STACKED_PLACEMENTS or layout == PERCENT_STACKED
            base = (qt("qt.series_order_stack", number=row + 1) if stacked
                    else qt("qt.series_order_slot", number=row + 1))
            if count == 1:
                edge = f"{background} · {foreground}"
            elif row == 0:
                edge = background
            elif row == count - 1:
                edge = foreground
            else:
                edge = ""
            return f"{base} · {edge}" if edge else base
        if count == 1:
            return f"{background} · {foreground}"
        if row == 0:
            return background
        if row == count - 1:
            return foreground
        return qt("qt.series_order_level", number=row + 1)

    def row_meta(self, key, row):
        group_index = self.current_index
        return self._axis_text(group_index), self._role_text(group_index, row)

    def row_accessible_text(self, key, row, name=None):
        item = self.list.item(row) if row < self.list.count() else None
        name = name if name is not None else (item.text() if item is not None else key)
        axis_text, role_text = self.row_meta(key, row)
        return f"{name}, {axis_text}, {role_text}"

    def row_tooltip(self, key, row, name):
        axis_text, role_text = self.row_meta(key, row)
        tip = f"{name}\n{axis_text} · {role_text}"
        if key in self.unsupported_samples:
            tip += "\n" + qt("qt.series_order_sample_unsupported")
        else:
            tip += "\n" + qt("qt.series_order_sample_tooltip", name=name)
        return tip

    # -- list population and selection ------------------------------------------------------------
    def _populate_list(self, select_keys=(), current_key=None, *, reset_scroll=False):
        scroll = 0 if reset_scroll else self.list.verticalScrollBar().value()
        items = self.current_items()
        self.list.blockSignals(True)
        try:
            self.list.clear()
            selected = set(select_keys)
            current_row = -1
            for row, item in enumerate(items):
                key, name = _entry_key(item), _entry_name(item)
                widget_item = QListWidgetItem(name)
                widget_item.setData(Qt.ItemDataRole.UserRole, key)
                widget_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                                     | Qt.ItemFlag.ItemIsDragEnabled)
                widget_item.setData(Qt.ItemDataRole.AccessibleTextRole, self.row_accessible_text(key, row, name))
                widget_item.setData(Qt.ItemDataRole.ToolTipRole, self.row_tooltip(key, row, name))
                self.list.addItem(widget_item)
                if key == current_key:
                    current_row = row
                if key in selected:
                    widget_item.setSelected(True)
            if current_row < 0 and selected and items:
                current_row = next((row for row, item in enumerate(items) if _entry_key(item) in selected), 0)
            if items:
                if current_row < 0:
                    current_row = 0
                self.list.setCurrentRow(current_row)
                if not selected:
                    self.list.item(current_row).setSelected(True)
                else:
                    # setCurrentRow may have replaced a multi-selection: restore every chosen row.
                    for row, item in enumerate(items):
                        self.list.item(row).setSelected(_entry_key(item) in selected)
                self.list.scrollToItem(self.list.item(current_row), QAbstractItemView.ScrollHint.EnsureVisible)
        finally:
            self.list.blockSignals(False)
        if not reset_scroll:
            self.list.verticalScrollBar().setValue(scroll)
        else:
            self.list.scrollToTop()
        self._update_buttons()
        self.list.viewport().update()

    def refresh_list(self, *_args):
        """Show the current axis draft; switching axes keeps every group's draft order."""
        if not self.axes_groups:
            self._populate_list()
            self._update_preview_meta()
            return
        self._populate_list(reset_scroll=True)
        self.preview.set_active(self.current_index)
        self._update_preview_meta()
        if self.preview_state is not None:
            self.preview_state["active"] = self.current_index
        if self.isVisible():
            self.list.setFocus(Qt.FocusReason.OtherFocusReason)

    def _selection_changed(self, *_args):
        self._update_buttons()
        self.list.viewport().update()

    def _update_preview_meta(self):
        self.preview_order_by_axis = {index: [_entry_key(item) for item in group]
                                      for index, group in enumerate(self.groups)}

    def _update_buttons(self):
        items = self.current_items()
        count = len(items)
        keys = [_entry_key(item) for item in items]
        rows = self.list.selected_rows() if self.list.count() == count else []
        selected = [keys[row] for row in rows if 0 <= row < count]
        if not selected and self.list.currentRow() >= 0 and self.list.currentRow() < count:
            selected = [keys[self.list.currentRow()]]
        back_ok = front_ok = top_ok = bottom_ok = False
        if selected:
            blocks = _blocks(keys, selected)
            up = any(start > 0 for start, _end in blocks)
            down = any(end < count - 1 for _start, end in blocks)
            back_ok = up and move_blocks(keys, selected, -1) != keys
            front_ok = down and move_blocks(keys, selected, 1) != keys
            top_ok = compact_selection(keys, selected, 0) != keys
            bottom_ok = compact_selection(keys, selected, 1) != keys
        self.back.setEnabled(bool(back_ok and not self._dragging))
        self.front.setEnabled(bool(front_ok and not self._dragging))
        self.top.setEnabled(bool(top_ok and not self._dragging))
        self.bottom.setEnabled(bool(bottom_ok and not self._dragging))
        self.axis.setEnabled(not self._dragging)
        self.reset_button.setEnabled(not self._dragging)
        self.apply_button.setEnabled(not self._dragging)

    # -- order mutations --------------------------------------------------------------------------
    def _replace_current(self, new_keys, *, select_keys=(), current_key=None, reset_scroll=False,
                         current_index=None):
        group_index = self.current_index if current_index is None else current_index
        items = self.groups[group_index]
        by_key = {_entry_key(item): item for item in items}
        if len(new_keys) != len(items) or set(new_keys) != set(by_key):
            return False
        if new_keys == [_entry_key(item) for item in items]:
            return False
        self.groups[group_index] = [by_key[key] for key in new_keys]
        self.use_default = False
        if group_index == self.current_index:
            self._populate_list(select_keys=select_keys, current_key=current_key, reset_scroll=reset_scroll)
        self._order_changed()
        return True

    def _order_changed(self):
        self._update_preview_meta()
        self._update_buttons()
        self._schedule_preview()

    def move(self, step):
        keys = self.current_keys()
        selected = self.list.selected_keys()
        if not selected and self.list.currentRow() >= 0:
            selected = [keys[self.list.currentRow()]]
        selected = [key for key in keys if key in set(selected)]
        if not selected:
            return False
        new_keys = move_blocks(keys, selected, step)
        if new_keys == keys:
            return False
        changed_rows = [new_keys.index(key) for key in selected]
        current_key = selected[0] if selected else None
        return self._replace_current(new_keys, select_keys=selected, current_key=current_key)

    def move_to_edge(self, edge):
        keys = self.current_keys()
        selected = self.list.selected_keys()
        if not selected and self.list.currentRow() >= 0:
            selected = [keys[self.list.currentRow()]]
        selected = [key for key in keys if key in set(selected)]
        if not selected:
            return False
        new_keys = compact_selection(keys, selected, int(edge))
        if new_keys == keys:
            return False
        current_key = selected[0]
        return self._replace_current(new_keys, select_keys=selected, current_key=current_key)

    def drop_selected_at(self, gap, source_keys=None, source_group=None):
        if source_group is not None and source_group != self.group_token(self.current_index):
            return False
        keys = self.current_keys()
        source = list(source_keys) if source_keys is not None else self.list.selected_keys()
        source = [key for key in keys if key in set(source)]
        if not source:
            return False
        remaining = [key for key in keys if key not in set(source)]
        if not isinstance(gap, int) or gap < 0 or gap > len(remaining):
            return False
        new_keys = remaining[:gap] + source + remaining[gap:]
        if new_keys == keys:
            return False
        current_key = source[0]
        return self._replace_current(new_keys, select_keys=source, current_key=current_key)

    def reset(self):
        self.use_default = True
        self.groups = [list(items) for items in self.defaults]
        self.refresh_list()
        self._order_changed()

    # -- drag state from the list -----------------------------------------------------------------
    def set_dragging(self, active):
        self._dragging = bool(active)
        self._update_buttons()

    def set_drop_state(self, gap, y):
        self._drop_gap = gap
        self._drop_indicator_y = y

    def cancel_drag(self):
        if self._dragging:
            self.list.cancel_drag()

    # -- preview ----------------------------------------------------------------------------------
    def _schedule_preview(self):
        if hasattr(self, "_preview_timer"):
            self._preview_timer.start()

    def flush_preview(self):
        if hasattr(self, "_preview_timer"):
            self._preview_timer.stop()
        self._refresh_preview_now()

    def _refresh_preview_now(self):
        self.preview_generation += 1
        self.preview_render_count += 1
        orders = [[_entry_key(item) for item in group] for group in self.groups]
        try:
            images, state = render_preview(self.preview_model, orders, dpr=self._dpr)
        except Exception:  # noqa: BLE001 - never show a modal error for a preview failure.
            return
        labels = []
        for axes, items in self.axes_groups:
            if len(self.axes_groups) <= 1:
                labels.append("")
            else:
                labels.append(qt("qt.series_order_left" if axes is self.primary else "qt.series_order_right"))
        captions = [(labels[group["index"]], image) for group, (_, image) in zip(state["groups"], images)]
        if not captions:
            message = qt("qt.series_order_preview_empty")
            self.preview.set_content([], message)
            self.preview_message = message
            self.preview_note.setVisible(False)
            self.preview_state = {"groups": [], "notes": [], "exact": True, "orders": {}, "dpr": self._dpr}
            self.preview_images = {}
            return
        self.preview_message = ""
        self.preview.set_content(captions)
        self.preview.set_active(self.current_index)
        self.preview_images = {group["index"]: image for group, (_, image) in zip(state["groups"], images)}
        note_keys = list(state.get("notes", ()))
        note = " ".join(qt(key) for key in note_keys)
        self.preview_note.setText(note)
        self.preview_note.setVisible(bool(note))
        self.preview_state = {
            **state,
            "orders": {str(index): list(keys) for index, keys in self.preview_order_by_axis.items()},
            "active": self.current_index,
            "generation": self.preview_generation,
            "renders": self.preview_render_count,
        }

    def _theme_changed(self, *_args):
        if not self.isVisible():
            return
        for key in self.unsupported_samples:
            self.sample_images[key] = neutral_sample(self.sample_background, self._dpr)
        self.list.viewport().update()
        self.preview.update()

    # -- dialog events ----------------------------------------------------------------------------
    def rowCount(self):
        return len(self.groups)

    def closeEvent(self, event):
        if self._dragging:
            self.cancel_drag()
        super().closeEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow()

    def _reflow(self, *, force=False):
        wide = self.size().width() >= self.WIDE_LAYOUT
        if not force and wide == self._wide_layout:
            return
        self._wide_layout = wide
        for widget in (self.fields_scroll, self.preview_group):
            self.content_layout.removeWidget(widget)
        if wide:
            self.content_layout.addWidget(self.fields_scroll, 0, 0)
            self.content_layout.addWidget(self.preview_group, 0, 1)
            self.content_layout.setColumnStretch(0, 3)
            self.content_layout.setColumnStretch(1, 2)
            self.content_layout.setRowStretch(0, 1)
            self.content_layout.setRowStretch(1, 0)
            self.preview_group.setMinimumWidth(280)
        else:
            self.content_layout.addWidget(self.fields_scroll, 0, 0)
            self.content_layout.addWidget(self.preview_group, 1, 0)
            self.content_layout.setColumnStretch(0, 1)
            self.content_layout.setColumnStretch(1, 0)
            self.content_layout.setRowStretch(0, 1)
            self.content_layout.setRowStretch(1, 1)
            self.preview_group.setMinimumWidth(0)

    def keyPressEvent(self, event):
        alt = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
        key = event.key()
        if key == Qt.Key.Key_Escape and self._dragging:
            self.cancel_drag()
            event.accept()
            return
        if alt and key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Home, Qt.Key.Key_End):
            if key == Qt.Key.Key_Up:
                self.move(-1)
            elif key == Qt.Key.Key_Down:
                self.move(1)
            elif key == Qt.Key.Key_Home:
                self.move_to_edge(0)
            else:
                self.move_to_edge(1)
            event.accept()
            return
        super().keyPressEvent(event)

    def accept(self):
        self.order = [] if self.use_default else [key for group in self.groups for key in map(_entry_key, group)]
        if hasattr(self, "_preview_timer"):
            self._preview_timer.stop()
        super().accept()

    def reject(self):
        if hasattr(self, "_preview_timer"):
            self._preview_timer.stop()
        if self._dragging:
            self.cancel_drag()
        super().reject()

    def done(self, result):
        if hasattr(self, "_preview_timer"):
            self._preview_timer.stop()
        if self._theme_connected:
            try:
                theme.SIGNALS.changed.disconnect(self._theme_changed)
            except (RuntimeError, TypeError):
                pass
            self._theme_connected = False
        try:
            self.preview.set_content([])
        except RuntimeError:
            pass
        self.sample_images.clear()
        super().done(result)
