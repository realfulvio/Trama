"""Continuous preview for long tables. Only pages in the viewport are painted."""
from math import ceil

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPageLayout, QPainter, QPalette
from PySide6.QtWidgets import QAbstractScrollArea


class TablePreview(QAbstractScrollArea):
    """Use the same page draw functions and point coordinates as the printer.

    Qt's native preview records the entire document synchronously on every
    update. For a table with thousands of pages we need only the page breaks
    and the few blocks that are visible. The printer itself stays idle.
    """

    paintRequested = Signal(object)
    previewChanged = Signal()
    failed = Signal(object)
    _GAP = 12

    def __init__(self, printer, parent):
        super().__init__(parent)
        self._printer = printer
        self._pages = ()
        self._paper = QRectF()
        self._area = QRectF()
        self._zoom = self._scale = 1.0
        self._stride = 1
        self._padding = self._height = 0
        self._updating = False
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.verticalScrollBar().valueChanged.connect(self._scrolled)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._pages:
            self.updatePreview()

    def updatePreview(self):
        self.paintRequested.emit(self._printer)

    def setPages(self, pages):
        layout = self._printer.pageLayout()
        paper = layout.fullRect(QPageLayout.Unit.Point)
        area = layout.paintRect(QPageLayout.Unit.Point)
        # A completed plan extends the initial block. Keep the page a user
        # selected while the rest was being paginated.
        page = self.currentPage() if (paper, area) == (self._paper, self._area) else 1
        self._paper, self._area, self._pages = paper, area, pages
        self._adjust(page)

    def clear(self):
        self._pages = ()

    def pageCount(self):
        return len(self._pages)

    def currentPage(self):
        middle = self.verticalScrollBar().value() + self._height // 2 - self._padding
        return max(1, min(self.pageCount(), 1 + middle // self._stride))

    def setCurrentPage(self, number):
        number = max(1, min(number, self.pageCount()))
        center = self._padding + (number - .5) * self._stride
        self.verticalScrollBar().setValue(round(center - self._height / 2))

    def _scrolled(self):
        if not self._updating:
            self.previewChanged.emit()

    def _adjust(self, page):
        if not self._pages:
            return
        self._updating = True
        try:
            w, h = self.viewport().width(), self.viewport().height()
            self._scale = self._zoom * min(max(1, w - 2 * self._GAP) / self._paper.width(),
                                           max(1, h - 2 * self._GAP) / self._paper.height())
            self._stride = ceil(self._scale * self._paper.height()) + 2 * self._GAP
            # Even at minimum zoom the first and last pages must be selectable.
            self._height = h
            self._padding = max(0, (h - self._stride + 1) // 2)
            height = self._stride * self.pageCount() + 2 * self._padding
            width = ceil(self._scale * self._paper.width()) + 2 * self._GAP
            for bar, extent, visible in ((self.horizontalScrollBar(), width, w),
                                         (self.verticalScrollBar(), height, h)):
                bar.setPageStep(visible)
                bar.setSingleStep(max(1, visible // 12))
                bar.setRange(0, max(0, extent - visible))
            self.setCurrentPage(page)
            self.viewport().update()
        finally:
            self._updating = False
        self.previewChanged.emit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._adjust(self.currentPage())

    def zoomIn(self):
        self._zoom = min(self._zoom * 1.1, 16.)
        self._adjust(self.currentPage())

    def zoomOut(self):
        self._zoom = max(self._zoom / 1.1, 0.25)
        self._adjust(self.currentPage())

    def fitInView(self):
        self._zoom = 1.
        self._adjust(self.currentPage())

    def paintEvent(self, event):
        painter = QPainter(self.viewport())
        try:
            painter.fillRect(event.rect(), self.palette().brush(QPalette.ColorRole.Dark))
            y = self.verticalScrollBar().value() - self._padding
            left = max(self._GAP, (self.viewport().width() - self._scale * self._paper.width()) / 2)
            x = left - self.horizontalScrollBar().value()
            first = max(0, (y + event.rect().top()) // self._stride)
            stop = min(self.pageCount(), 1 + (y + event.rect().bottom()) // self._stride)
            for index in range(first, stop):
                painter.save()
                try:
                    painter.translate(x, index * self._stride + self._GAP - y)
                    painter.scale(self._scale, self._scale)
                    painter.fillRect(self._paper, Qt.GlobalColor.white)
                    painter.translate(self._area.topLeft())
                    w, h = self._area.width(), self._area.height()
                    painter.setClipRect(QRectF(0, 0, w, h))
                    self._pages[index](painter, w, h)
                finally:
                    painter.restore()
        except (RuntimeError, ValueError, OSError) as exc:
            self.failed.emit(exc)
        finally:
            painter.end()
