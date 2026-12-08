"""Editable Y coefficients for the selected XY series."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

from analisi.i18n import ui
from analisi.processing import _number
from analisi.worksheet_series import series_columns, series_labels
from analisi.xy_transform import Y_COEFFICIENTS


class SeriesCoefficients(QTableWidget):
    def __init__(self, saved):
        super().__init__(0, 2)
        self._edited = dict(saved) if isinstance(saved, dict) else {}
        self._groups = []
        self.setAccessibleName(ui(Y_COEFFICIENTS))
        self.setHorizontalHeaderLabels([ui("Series"), ui("Y coefficient")])
        self.verticalHeader().hide()
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.setMaximumHeight(148)
        self.setTabKeyNavigation(False)

    def sync(self, frame, selected, default):
        groups = series_columns(frame, selected, recognize_replicates=True)
        if groups == self._groups:
            return
        self._edited.update(self._texts())
        self._groups = groups
        self.setRowCount(len(groups))
        for row, (group, label) in enumerate(zip(groups, series_labels(groups), strict=True)):
            name = QTableWidgetItem(label)
            name.setFlags(name.flags() & ~Qt.ItemFlag.ItemIsEditable)
            name.setToolTip(label)
            self.setItem(row, 0, name)
            value = next((self._edited[column] for column in group if column in self._edited), default)
            coefficient = QTableWidgetItem(str(value))
            coefficient.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.setItem(row, 1, coefficient)

    def _texts(self):
        return {name: self.item(row, 1).text() for row, group in enumerate(self._groups) for name in group}

    def values(self):
        return {name: _number(value, Y_COEFFICIENTS) for name, value in self._texts().items()}
