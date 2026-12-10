"""Move an observation label on a graph without changing its source coordinates."""

from dataclasses import dataclass

from matplotlib.transforms import ScaledTranslation
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication

from analisi.graph_legend import visible_legends
from analisi.observation_labels import MAX_OFFSET, find_series_record, label_layers, label_statuses, offset_of, with_offset


@dataclass
class _Drag:
    origin: tuple
    text: object
    transform: object
    series: str
    point_map: object
    vertex: int
    records: list
    status: object
    offset: tuple
    started: bool = False
    background: object = None
    renderer: object = None


class LabelDrag(QObject):
    def __init__(self, canvas, *, records, allowed, commit):
        super().__init__(canvas)
        self.canvas = canvas
        self.records = records
        self.allowed = allowed
        self.commit = commit
        self.drag = None
        canvas.installEventFilter(self)

    def cancel(self):
        drag, self.drag = self.drag, None
        if drag is not None and drag.started:
            drag.text.set_transform(drag.transform)
            self.canvas.unsetCursor()
            self.canvas.draw_idle()

    def _begin(self, event):
        if not self.allowed():
            return False
        figure = self.canvas.figure
        layers = label_layers(figure)
        renderer = getattr(self.canvas, "renderer", None)
        if not layers or renderer is None:
            return False
        x, y = self.canvas.mouseEventCoords(event.position())
        if any(legend.get_window_extent(renderer).contains(x, y) for legend in visible_legends(figure)):
            return False
        for layer in sorted(reversed(layers), key=lambda item: (item.axes.get_zorder(), item.get_zorder()), reverse=True):
            hit = layer.label_at(renderer, x, y)
            if hit is None:
                continue
            text, points, vertex = hit
            records = self.records()
            index = find_series_record(records, layer.series_key)
            statuses = label_statuses(figure)
            if points is None or index is None or index >= len(statuses):
                return False
            status = statuses[index]
            offset = offset_of(records[index], status, points, vertex)
            self.drag = _Drag((x, y), text, text.get_transform(), layer.series_key, points, vertex,
                              records, status, offset)
            self.canvas.setFocus(Qt.FocusReason.MouseFocusReason)
            return True
        return False

    def _position(self, event):
        drag = self.drag
        x, y = self.canvas.mouseEventCoords(event.position())
        dx, dy = x - drag.origin[0], y - drag.origin[1]
        figure = self.canvas.figure
        distance = QApplication.startDragDistance() * self.canvas.device_pixel_ratio
        if not drag.started and abs(dx) + abs(dy) < distance:
            return drag.offset
        if not drag.started:
            drag.started = True
            self.canvas.setCursor(Qt.CursorShape.ClosedHandCursor)
        return tuple(max(-MAX_OFFSET, min(MAX_OFFSET, initial + pixels * 72 / figure.dpi))
                     for initial, pixels in zip(drag.offset, (dx, dy), strict=True))

    def _preview(self, position):
        drag, canvas = self.drag, self.canvas
        figure = canvas.figure
        if drag.background is None or canvas.get_renderer() is not drag.renderer:
            drag.text.set_visible(False)
            try:
                canvas.draw()
                drag.background = canvas.copy_from_bbox(figure.bbox)
                drag.renderer = canvas.get_renderer()
            finally:
                drag.text.set_visible(True)
        dx, dy = (new - previous for new, previous in zip(position, drag.offset, strict=True))
        transform = ScaledTranslation(dx / 72, dy / 72, figure.dpi_scale_trans)
        drag.text.set_transform(drag.transform + transform)
        canvas.restore_region(drag.background)
        figure.draw_artist(drag.text)
        canvas.blit(figure.bbox)

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            return self._begin(event)
        if self.drag is None:
            return False
        if kind in (QEvent.Type.FocusOut, QEvent.Type.Hide, QEvent.Type.Resize, QEvent.Type.UngrabMouse):
            self.cancel()
        elif kind in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride) and event.key() == Qt.Key.Key_Escape:
            event.accept()
            if kind == QEvent.Type.KeyPress:
                self.cancel()
            return True
        elif kind == QEvent.Type.MouseMove:
            if not self.allowed():
                self.cancel()
                return False
            position = self._position(event)
            if self.drag.started:
                self._preview(position)
            return True
        elif kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            drag = self.drag
            position = self._position(event)
            self.cancel()
            if self.allowed() and position != drag.offset and self.records() == drag.records:
                self.commit(with_offset(drag.records, drag.status, drag.series, drag.point_map, drag.vertex, position))
            return True
        return False
