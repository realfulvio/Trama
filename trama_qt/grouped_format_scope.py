"""Choose which grouped data sets receive subsequent appearance edits."""
from PySide6.QtCore import Qt, QSignalBlocker, QSize
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QPushButton, QToolButton, QVBoxLayout)
from matplotlib.colors import to_rgba
from matplotlib.patches import Rectangle
from analisi.bar_tiles import BarTile
from analisi.grouped_bar_style import PATTERNS
from analisi.i18n import tr
from analisi.presentation import graph_series
from .bar_pattern_swatch import PatternSwatch
from .theme import fit_dialog


def _series_icon(artist, individual_defaults):
    if getattr(artist, "patches", None):
        patch = artist.patches[0]
        if patch in individual_defaults:
            patch = Rectangle((0, 0), 1, 1, **individual_defaults[patch])
        hatch = patch.get_hatch()
        name = next((effect.name for effect in patch.get_path_effects() if isinstance(effect, BarTile)), None)
        if name is None:
            name = next((key for key, code in PATTERNS.items() if hatch and code == hatch), "none")
        return QIcon(PatternSwatch(name, QColor.fromRgbF(*patch.get_facecolor()),
                                   QColor.fromRgbF(*to_rgba(patch.get_hatchcolor())),
                                   QColor.fromRgbF(*patch.get_edgecolor()), patch.get_linewidth()))
    if hasattr(artist, "get_color"):
        color = artist.get_color()
    else:
        colors = artist.get_facecolors() if hasattr(artist, "get_facecolors") else ()
        if not len(colors):
            return QIcon()
        color = colors[0]
    pix = QPixmap(36, 14)
    pix.fill(QColor.fromRgbF(*to_rgba(color)))
    return QIcon(pix)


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
        shortcuts = QHBoxLayout()
        layout.addLayout(shortcuts)
        shortcuts.addWidget(QLabel(tr("grouped.scope.quick")))
        for key in ("all", "none", "even", "odd", "first", "second"):
            button = QToolButton()
            button.setText(tr("grouped.scope." + key))
            button.setAutoRaise(True)
            button.setObjectName("scope_" + key)
            button.clicked.connect(lambda _, k=key: self.select(k))
            shortcuts.addWidget(button)
        shortcuts.addStretch()
        self.series_list = QListWidget()
        self.series_list.setAccessibleName(self.windowTitle())
        self.series_list.setIconSize(QSize(36, 14))
        layout.addWidget(self.series_list, 1)
        preview = parent.preview_canvas
        current = ({s.key: s.artist for s in graph_series(preview.figure.axes[0])}
                   if preview is not None and preview.figure.axes else {})
        figure = preview.figure if current else parent.axes.figure
        defaults = dict(getattr(figure, "_tramastat_individual_bar_defaults", ()))
        for index, series in enumerate(parent.series):
            item = QListWidgetItem(series.name, self.series_list)
            item.setCheckState(Qt.CheckState.Checked if index in selected else Qt.CheckState.Unchecked)
            item.setIcon(_series_icon(current.get(series.key, series.artist), defaults))
        self.count_label = QLabel()
        layout.addWidget(self.count_label)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton(tr("axis_guides.btn.cancel"))
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.ok = QPushButton(tr("axis_guides.btn.ok"))
        self.ok.setDefault(True)
        self.ok.clicked.connect(self.accept)
        actions.addWidget(self.ok)
        layout.addLayout(actions)
        self.series_list.setCurrentRow(selected[0] if selected else 0)
        self.series_list.setFocus()
        if hasattr(parent.parent(), "show_shortcuts"):
            QShortcut(QKeySequence("F1"), self, parent.parent().show_shortcuts)
        self.series_list.itemChanged.connect(self.refresh)
        self.refresh()
        fit_dialog(self, 560, 320)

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
