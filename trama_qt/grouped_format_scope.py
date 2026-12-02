"""Choose which grouped data sets receive subsequent appearance edits."""
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QGridLayout, QLabel,
                               QListWidget, QListWidgetItem, QPushButton, QVBoxLayout)
from matplotlib.colors import to_hex
from analisi.i18n import tr
from .theme import fit_dialog


class ScopeSelector(QComboBox):
    scope_caption = ""

    def initStyleOption(self, option):
        super().initStyleOption(option)
        if self.scope_caption:
            option.currentText = self.scope_caption

    def show_scope(self, count):
        self.scope_caption = tr("grouped.scope.selected", count=count) if count > 1 else ""
        self.setAccessibleDescription(self.scope_caption)
        self.update()


class SeriesScopeDialog(QDialog):
    def __init__(self, parent, selected):
        super().__init__(parent)
        self.setWindowTitle(tr("grouped.scope.select"))
        layout = QVBoxLayout(self)
        self.series_list = QListWidget()
        self.series_list.setAccessibleName(self.windowTitle())
        layout.addWidget(self.series_list)
        for index, series in enumerate(parent.series):
            item = QListWidgetItem(series.name, self.series_list)
            item.setCheckState(Qt.CheckState.Checked if index in selected else Qt.CheckState.Unchecked)
            artist = series.artist
            if getattr(artist, "patches", None):
                color = artist.patches[0].get_facecolor()
            elif hasattr(artist, "get_color"):
                color = artist.get_color()
            else:
                colors = artist.get_facecolors() if hasattr(artist, "get_facecolors") else ()
                color = colors[0] if len(colors) else None
            if color is not None:
                pix = QPixmap(16, 16)
                pix.fill(QColor(to_hex(color, keep_alpha=True)))
                item.setIcon(QIcon(pix))
        grid = QGridLayout()
        layout.addLayout(grid)
        for i, key in enumerate(("all", "none", "even", "odd", "first", "second")):
            button = QPushButton(tr("grouped.scope." + key))
            button.setObjectName("scope_" + key)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _, k=key: self.select(k))
            grid.addWidget(button, i // 3, i % 3)
        self.count_label = QLabel()
        layout.addWidget(self.count_label)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("axis_guides.btn.cancel"))
        self.ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setDefault(True)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        if hasattr(parent.parent(), "show_shortcuts"):
            QShortcut(QKeySequence("F1"), self, parent.parent().show_shortcuts)
        self.series_list.itemChanged.connect(self.refresh)
        self.refresh()
        fit_dialog(self, 400, 370)

    def selected(self):
        return tuple(i for i in range(self.series_list.count())
                     if self.series_list.item(i).checkState() == Qt.CheckState.Checked)

    def refresh(self):
        n = len(self.selected())
        self.ok.setEnabled(n > 0)
        self.count_label.setText(tr("grouped.scope.count", count=n, total=self.series_list.count()))

    def select(self, key):
        n = self.series_list.count()
        half = (n + 1) // 2
        indexes = {"all": range(n), "none": (), "even": range(1, n, 2), "odd": range(0, n, 2),
                   "first": range(half), "second": range(half, n)}[key]
        with QSignalBlocker(self.series_list):
            for i in range(n):
                check = Qt.CheckState.Checked if i in indexes else Qt.CheckState.Unchecked
                self.series_list.item(i).setCheckState(check)
        self.refresh()
