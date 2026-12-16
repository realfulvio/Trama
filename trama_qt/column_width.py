"""Keyboard equivalent of dragging column boundaries in the current table view."""

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel, QSpinBox, QVBoxLayout

from analisi.i18n import tr
from .strings import qt
from .theme import fit_dialog


class ColumnWidthDialog(QDialog):
    def __init__(self, parent, view, columns):
        super().__init__(parent)
        self.setWindowTitle(qt("qt.column_width").rstrip("…"))
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(qt("qt.width_count", count=len(columns))))
        form = QFormLayout()
        self.width_field = QSpinBox()
        header = view.horizontalHeader()
        self.width_field.setRange(header.minimumSectionSize(), header.maximumSectionSize())
        self.width_field.setSuffix(" px")
        current = view.currentIndex().column()
        self.width_field.setValue(view.columnWidth(current if current in columns else columns[0]))
        self.width_field.selectAll()
        form.addRow(qt("qt.width_field"), self.width_field)
        layout.addLayout(form)
        hint = QLabel(qt("qt.width_hint"))
        hint.setWordWrap(True)
        hint.setObjectName("infoBanner")
        layout.addWidget(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText(tr("language.ok"))
        ok.setDefault(True)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("setup.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)
        fit_dialog(self, 404, self.sizeHint().height())
