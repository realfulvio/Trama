"""Selectable vector examples for the K-means evaluation plots."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

from analisi import kmeans_options as km
from .strings import qt


class PlotExample(QAbstractButton):
    _examples = {
        km.WSS_PLOT: ("WSS", (0.90, 0.48, 0.24, 0.15, 0.11, 0.09)),
        km.SILHOUETTE_PLOT: ("Silhouette", (0.25, 0.58, 0.86, 0.79, 0.50, 0.42)),
        km.GAP_PLOT: ("Gap", (0.22, 0.80, 0.62, 0.50, 0.40, 0.32)),
    }

    def __init__(self, field, checkbox):
        super().__init__()
        self.checkbox = checkbox
        self.metric_label, self.values = self._examples[field]
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clicked.connect(checkbox.click)
        self.setAccessibleName(checkbox.text())
        self.setToolTip(qt("qt.kmeans_example"))
        checkbox.toggled.connect(self.update)

    def sizeHint(self):
        return QSize(130, 106)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        frame = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        accent = palette.color(QPalette.ColorRole.Link)
        border = accent if self.checkbox.isChecked() else palette.color(QPalette.ColorRole.Mid)
        painter.setPen(QPen(border, 1))
        painter.setBrush(palette.brush(QPalette.ColorRole.Base))
        painter.drawRoundedRect(frame, 4, 4)
        font = painter.font()
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1))
        painter.setFont(font)
        metrics = painter.fontMetrics()
        left, right = 12.0, frame.right() - 10
        top = metrics.height() + 8
        bottom = frame.bottom() - metrics.height() - 9
        painter.setPen(palette.color(QPalette.ColorRole.Text))
        painter.drawText(QPointF(left, top - 4), self.metric_label)
        painter.drawText(QRectF(left, bottom + 2, right - left, metrics.height() + 2),
                         Qt.AlignmentFlag.AlignCenter, qt("qt.kmeans_cluster_count"))
        painter.setPen(QPen(palette.color(QPalette.ColorRole.Mid), 1))
        painter.drawPolyline(QPolygonF([QPointF(left, top), QPointF(left, bottom), QPointF(right, bottom)]))
        points = [QPointF(left + 5 + i * (right - left - 10) / (len(self.values) - 1),
                          bottom - value * (bottom - top)) for i, value in enumerate(self.values)]
        painter.setPen(QPen(accent, 1.5))
        painter.drawPolyline(QPolygonF(points))
        painter.setBrush(accent)
        for point in points:
            if self.metric_label == "Gap":
                for dy in (-4, 4):
                    painter.drawLine(point + QPointF(-2, dy), point + QPointF(2, dy))
                painter.drawLine(point + QPointF(0, -4), point + QPointF(0, 4))
            painter.drawEllipse(point, 2, 2)
