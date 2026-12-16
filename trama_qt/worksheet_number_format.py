"""Change → Number format… on Qt worksheets and result tables: display only, one undoable step."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout,
                               QGroupBox, QLabel, QLineEdit, QRadioButton, QSpinBox, QVBoxLayout)

from analisi.i18n import tr
from analisi.worksheet_number_format import ADAPTIVE, AUTOMATIC, MODES, FormatDraft, edit_text, mode_label

from .models import display
from .strings import qt
from .theme import fit_dialog, keep_on_screen

QT_MODES = (*MODES, ADAPTIVE)


class NumberFormatDialog(QDialog):
    """Choose a display precision and notation for the selected columns.

    ``choice`` is ``("apply", spec)`` after OK, ``("reset", None)`` after Reset and ``None`` after Cancel or Esc,
    which leave the sheet untouched."""

    def __init__(self, parent, target, *, decimal_only=False):
        super().__init__(parent)
        self.target = target
        self.draft = FormatDraft(target.spec)
        self.choice = None
        if decimal_only:
            self.draft.set_mode(ADAPTIVE)
        self.setWindowTitle(qt("qt.decimal_format").rstrip("…") if decimal_only else tr("number_format.title"))
        if hasattr(parent, "show_shortcuts"):
            QShortcut(QKeySequence("F1"), self, parent.show_shortcuts)
        layout = QVBoxLayout(self)
        self.changing = QLabel(target.changing_text())
        self.changing.setTextFormat(Qt.TextFormat.PlainText)
        self.changing.setWordWrap(True)
        self.changing.setObjectName("numberFormatColumns")
        layout.addWidget(self.changing)
        self.unchanged = QLabel(target.unchanged_text())
        self.unchanged.setTextFormat(Qt.TextFormat.PlainText)
        self.unchanged.setWordWrap(True)
        self.unchanged.setObjectName("muted")
        self.unchanged.setVisible(bool(target.unchanged))
        layout.addWidget(self.unchanged)

        modes = QGroupBox(qt("qt.adaptive") if decimal_only else tr("number_format.mode"))
        modes_layout = QVBoxLayout(modes)
        self.modes = QButtonGroup(self)
        self.mode_buttons = {}
        grid = QGridLayout()
        modes_layout.addLayout(grid)
        for number, mode in enumerate(QT_MODES):
            button = QRadioButton(qt("qt.adaptive") if mode == ADAPTIVE else mode_label(mode))
            self.modes.addButton(button, number)
            self.mode_buttons[mode] = button
            button.setHidden(decimal_only)
            grid.addWidget(button, number // 2, number % 2)
        form = QFormLayout()
        self.digits_label = QLabel()
        self.digits = QSpinBox()
        self.digits.setAccessibleName(tr("number_format.digits_automatic"))
        form.addRow(self.digits_label, self.digits)
        modes_layout.addLayout(form)
        self.note = QLabel(qt("qt.number_auto"))
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        modes_layout.addWidget(self.note)
        self.expand = QCheckBox(qt("qt.decimals_expand"))
        self.expand.setChecked(self.draft.expand)
        modes_layout.addWidget(self.expand)
        layout.addWidget(modes)

        self.exponent = QGroupBox(qt("qt.exponent"))
        exponent_grid = QGridLayout(self.exponent)
        self.always = QRadioButton(qt("qt.exponent_always"))
        self.above = QRadioButton(qt("qt.exponent_limit"))
        self.threshold = QSpinBox()
        self.threshold.setAccessibleName(self.above.text())
        self.threshold.setRange(1, 15)
        self.threshold.setValue(self.draft.threshold or 7)
        exponent_grid.addWidget(self.always, 0, 0)
        exponent_grid.addWidget(self.above, 0, 1)
        exponent_grid.addWidget(self.threshold, 0, 2)
        (self.above if self.draft.threshold else self.always).setChecked(True)
        layout.addWidget(self.exponent)

        preview = QGroupBox(tr("number_format.preview"))
        preview_form = QFormLayout(preview)
        self.stored = QLineEdit(edit_text(target.value))
        self.shown = QLineEdit()
        for field in (self.stored, self.shown):
            field.setReadOnly(True)
            field.setCursorPosition(0)
            field.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.shown.setObjectName("numberFormatPreview")
        preview_form.addRow(tr("number_format.stored"), self.stored)
        preview_form.addRow(tr("number_format.shown"), self.shown)
        if target.sample:
            sample = QLabel(tr("number_format.sample"))
            sample.setObjectName("muted")
            sample.setWordWrap(True)
            preview_form.addRow(sample)
        layout.addWidget(preview)
        explanation = QLabel(tr("number_format.display_only"))
        explanation.setObjectName("muted")
        explanation.setWordWrap(True)
        layout.addWidget(explanation)

        buttons = QDialogButtonBox()
        self.ok = buttons.addButton(tr("number_format.apply"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.reset = buttons.addButton(tr("number_format.reset"), QDialogButtonBox.ButtonRole.ResetRole)
        self.reset.setToolTip(tr("number_format.reset_tip"))
        self.reset.setEnabled(target.has_format)
        self.cancel = buttons.addButton(tr("number_format.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        self.cancel.setAutoDefault(False)
        if hasattr(parent, "show_shortcuts"):
            help_button = buttons.addButton(qt("qt.toolbar_help"), QDialogButtonBox.ButtonRole.HelpRole)
            help_button.setAutoDefault(False)
            help_button.setToolTip(qt("qt.shortcuts") + " (F1)")
            buttons.helpRequested.connect(parent.show_shortcuts)
        self.ok.setDefault(True)
        self.reset.setAutoDefault(False)
        self.ok.clicked.connect(self.confirm)
        self.reset.clicked.connect(self.restore)
        self.cancel.clicked.connect(self.reject)
        layout.addWidget(buttons)

        self.mode_buttons[self.draft.mode].setChecked(True)
        self.modes.idClicked.connect(lambda number: self.set_mode(QT_MODES[number]))
        self.digits.valueChanged.connect(self.set_digits)
        self.expand.toggled.connect(self._adaptive_options)
        self.always.toggled.connect(self._adaptive_options)
        self.threshold.valueChanged.connect(self._adaptive_options)
        self._refresh()
        fit_dialog(self, 530, self.sizeHint().height())
        if decimal_only:
            self.digits.setFocus()
            self.digits.selectAll()

    def _adaptive_options(self):
        self.draft.threshold = 0 if self.always.isChecked() else self.threshold.value()
        self.draft.expand = self.expand.isChecked()
        self._refresh(digits=False)

    def set_mode(self, mode):
        self.draft.set_mode(mode)
        self.mode_buttons[mode].setChecked(True)
        self._refresh()
        # The adaptive controls change the minimum height and can push OK below the taskbar.
        self.layout().activate()
        fit_dialog(self, self.width(), max(self.sizeHint().height(), self.layout().totalHeightForWidth(self.width())))
        if self.isVisible():
            QTimer.singleShot(0, self, lambda: keep_on_screen(self))

    def set_digits(self, digits):
        if self.draft.mode != AUTOMATIC and self.draft.range()[0] <= digits <= self.draft.range()[1]:
            self.draft.set_digits(digits)
            self._refresh(digits=False)

    def _refresh(self, *, digits=True):
        automatic = self.draft.mode == AUTOMATIC
        adaptive = self.draft.mode == ADAPTIVE
        self.expand.setVisible(adaptive)
        self.exponent.setVisible(adaptive)
        self.threshold.setEnabled(not self.always.isChecked())
        if adaptive:
            label = qt("qt.decimals_min") if self.draft.expand else tr("number_format.digits_fixed")
        else:
            label = self.draft.digits_label()
        self.digits_label.setText(label)
        self.digits.setAccessibleName(label)
        if digits:
            self.digits.blockSignals(True)
            low, high = self.draft.range()
            self.digits.setRange(low, high)
            self.digits.setValue(self.draft.digits)
            self.digits.blockSignals(False)
        self.digits.setEnabled(not automatic)
        self.note.setVisible(automatic)
        self.shown.setText(display(self.target.value) if automatic else self.draft.preview(self.target.value))
        self.shown.setCursorPosition(0)

    def confirm(self):
        self.choice = ("apply", self.draft.spec())
        self.accept()

    def restore(self):
        self.choice = ("reset", None)
        self.accept()
