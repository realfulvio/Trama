"""Stroke and cap presets for grouped error bars."""
from PySide6.QtCore import QLineF, QSignalBlocker, Qt
from PySide6.QtGui import QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QComboBox

from analisi.grouped_bar_style import DEFAULT_CAP_LENGTHS
from analisi.i18n import tr


class IntervalCapChoice(QComboBox):
    # The grouped renderer draws an eight-point cap when the length is inherited.
    lengths = DEFAULT_CAP_LENGTHS

    def __init__(self, length_field, preview, store_choice=None):
        super().__init__()
        self.length_field = length_field
        self.store_choice = store_choice
        self.preview = preview
        self.dashed = False
        for dashed in (False, True):
            for length, label in zip(self.lengths, ("none", "short", "normal"), strict=True):
                text = self.caption(dashed, tr("grouped.cap." + label))
                self.addItem(self.sample(dashed, length), text)
        self.setAccessibleName(tr("grouped.cap.style"))
        self.setToolTip(tr("grouped.cap.hint"))
        self.activated.connect(self.choose)
        length_field.textChanged.connect(self.refresh)
        self.refresh()

    @staticmethod
    def caption(dashed, end):
        return tr("graph.line.dashed" if dashed else "graph.line.solid").capitalize() + " · " + end

    def sample(self, dashed, length):
        pix = QPixmap(48, 48)
        pix.setDevicePixelRatio(2)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        color = self.palette().color(QPalette.ColorRole.Text)
        pen = QPen(color, 1.5, Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine)
        painter.setPen(pen)
        painter.drawLine(QLineF(12, 3, 12, 21))
        if length:
            painter.drawLine(QLineF(12 - length, 3, 12 + length, 3))
        painter.end()
        return QIcon(pix)

    def refresh(self, *_):
        text = self.length_field.text().strip()
        try:
            length = float(text.replace(",", ".")) if text else 8
        except ValueError:
            length = None
        with QSignalBlocker(self):
            if length not in self.lengths and length is not None and 0 < length <= 72:
                if self.count() == 6:
                    for dashed in (False, True):
                        label = self.caption(dashed, tr("grouped.cap.custom"))
                        self.addItem(self.itemIcon(5 if dashed else 2), label)
                self.setCurrentIndex(7 if self.dashed else 6)
                return
            while self.count() > 6:
                self.removeItem(6)
            if length in self.lengths:
                self.setCurrentIndex(3 * self.dashed + self.lengths.index(length))
            else:
                self.setCurrentIndex(-1)

    def choose(self, index):
        if index < 0:
            return
        if index < 6:
            self.dashed = index >= 3
            self.length_field.setText(str(self.lengths[index % 3]))
        else:
            self.dashed = index == 7
        self.refresh()
        if self.store_choice is not None:
            self.store_choice(index >= 6)
        self.preview()
