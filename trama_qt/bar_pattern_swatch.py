"""Resolution-independent previews using the same vector tiles as the plot."""
from functools import lru_cache

from matplotlib.path import Path
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QBrush, QColor, QIcon, QIconEngine, QPainter, QPainterPath, QPen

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
    def __init__(self, name, paper, ink):
        super().__init__()
        self.name, self.paper, self.ink = name, paper, ink

    def clone(self):
        return PatternSwatch(self.name, self.paper, self.ink)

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
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(self.ink, 0.75))
        painter.drawRect(QRectF(0.5, 0.5, rect.width()-1, rect.height()-1))
        painter.restore()
