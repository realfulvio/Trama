"""Draw a figure at the size and pixel density of its preview area."""

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy

from .gallery_thumbs import figure_image
from .strings import qt


class GraphPreview(QLabel):
    def __init__(self, minimum_height):
        super().__init__()
        self.setMinimumHeight(minimum_height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self._figure = None
        self._rendered_size = None
        self._redraw = QTimer(self, interval=40, singleShot=True)
        self._redraw.timeout.connect(self._refresh)

    def sizeHint(self):
        return QSize(300, self.minimumHeight())

    def minimumSizeHint(self):
        return QSize(0, self.minimumHeight())

    def set_figure(self, figure):
        self.clear()
        self._render(figure)
        self._figure = figure

    def clear(self):
        self._forget_figure()
        super().clear()

    def setText(self, text):
        self._forget_figure()
        super().setText(text)

    def _forget_figure(self):
        self._figure = None
        self._rendered_size = None
        self._redraw.stop()

    def event(self, event):
        handled = super().event(event)
        if event.type() in (QEvent.Type.Resize, QEvent.Type.DevicePixelRatioChange) and self._figure is not None:
            self._redraw.start()
        return handled

    def _render(self, figure):
        size = self.contentsRect().size()
        ratio = self.devicePixelRatioF()
        render_size = (max(1, round(size.width() * ratio)), max(1, round(size.height() * ratio)), ratio)
        if render_size == self._rendered_size:
            return
        pixmap = QPixmap.fromImage(figure_image(figure, *render_size[:2]))
        pixmap.setDevicePixelRatio(ratio)
        self.setPixmap(pixmap)
        self._rendered_size = render_size

    def _refresh(self):
        try:
            self._render(self._figure)
        except (ValueError, RuntimeError, OSError):
            self.setText(qt("qt.layout_graph_no_preview"))
