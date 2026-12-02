"""Resolution-independent previews using the same vector tiles as the plot."""
from functools import lru_cache

from matplotlib.path import Path
from PySide6.QtCore import Qt, QPoint, QRect, QRectF
from PySide6.QtGui import QBrush, QIconEngine, QPainter, QPainterPath, QPen, QPixmap

from analisi.bar_tiles import tile_path
from analisi.grouped_bar_style import PATTERNS


@lru_cache(maxsize=24)
def _ink(name):
    hatch = PATTERNS[name]
    source = Path.hatch(hatch) if hatch else tile_path(name)
    span = 48 if hatch else 8
    scale = span if hatch else 1
    result = QPainterPath()
    result.setFillRule(Qt.FillRule.WindingFill)
    for coords, code in source.iter_segments(curves=True):
        points = coords.copy()
        points[::2] *= scale
        points[1::2] = span - points[1::2] * scale
        if code == Path.MOVETO:
            result.moveTo(*points)
        elif code == Path.LINETO:
            result.lineTo(*points)
        elif code == Path.CURVE3:
            result.quadTo(*points)
        elif code == Path.CURVE4:
            result.cubicTo(*points)
        elif code == Path.CLOSEPOLY:
            result.closeSubpath()
    return result, span


class PatternSwatch(QIconEngine):
    def __init__(self, name, paper, ink, border=None, border_width=0.75):
        super().__init__()
        self.name, self.paper, self.ink = name, paper, ink
        self.border = ink if border is None else border
        self.border_width = border_width

    def clone(self):
        return PatternSwatch(self.name, self.paper, self.ink, self.border, self.border_width)

    def pixmap(self, size, mode, state):
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(self, size, mode, state, scale):
        image = QPixmap(size * scale)
        image.setDevicePixelRatio(scale)
        image.fill(Qt.GlobalColor.transparent)
        with QPainter(image) as painter:
            self.paint(painter, QRect(QPoint(), size), mode, state)
        return image

    def paint(self, painter, rect, mode, state):
        painter.save()
        painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
        painter.fillRect(rect, self.paper)
        painter.translate(rect.topLeft())
        if self.name != "none":
            path, span = _ink(self.name)
            painter.setBrush(QBrush(self.ink))
            painter.setPen(QPen(self.ink, 0.8) if PATTERNS[self.name] else Qt.PenStyle.NoPen)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, bool(PATTERNS[self.name]))
            for y in range(0, rect.height(), span):
                for x in range(0, rect.width(), span):
                    painter.save()
                    painter.translate(x, y)
                    painter.drawPath(path)
                    painter.restore()
        if self.border_width > 0:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(self.border, self.border_width))
            inset = self.border_width / 2
            painter.drawRect(QRectF(0, 0, rect.width(), rect.height()).adjusted(inset, inset, -inset, -inset))
        painter.restore()
