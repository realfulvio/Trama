"""Classic Qt parts of the Meta-regression (REML) dialog: the list fields, the notes and the field behaviour.

Three pages: Studies and moderators, Model, Profile and graph. The two list fields (reference levels and fixed
moderator values) are plain multi-line texts of ``Column = value`` entries; the profile variable can only be one of
the numeric moderators that are ticked.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPlainTextEdit

from analisi import meta_regression as engine
from analisi.i18n import tr, translate_message, ui

from .strings import qt


class MultilineText(QPlainTextEdit):
    """A short multi-line text whose value is the text itself."""

    def __init__(self, saved):
        super().__init__("" if saved is None else str(saved))
        self.setTabChangesFocus(True)
        self.setFixedHeight(4 * self.fontMetrics().lineSpacing() + 12)

    def values(self):
        return self.toPlainText().strip()


def _note(text, name="muted"):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    label.setObjectName(name)
    return label


def _picked(box):
    return [box.item(i).text() for i in range(box.count()) if box.item(i).checkState() == Qt.CheckState.Checked]


def attach(dialog, pages):
    """Notes, the SE caption that follows the measure and a profile variable limited to the numeric moderators."""
    measure = dialog.controls[engine.MEASURE][1]
    numeric = dialog.controls[engine.NUMERIC][1]
    profile = dialog.controls[engine.PROFILE][1]
    heading = dialog.rows[engine.SE][0]
    variables = pages["variables"]
    variables.addRow(_note(tr("metareg.note.data")))
    ratio_note = _note(tr("metareg.note.ratio"), "infoBanner")
    variables.addRow(ratio_note)
    variables.addRow(_note(tr("metareg.note.reference")))
    pages["options"].addRow(_note(tr("metareg.note.model")))
    pages["profile"].addRow(_note(tr("metareg.note.profile")))

    def refresh_measure(*_):
        ratio = measure.currentData() == engine.RATIO
        heading.setText(tr(engine.RATIO_SE_KEY) if ratio else tr(engine.LABEL_KEYS[engine.SE]))
        ratio_note.setVisible(ratio)

    def refresh_profile(*_):
        current = profile.currentData()
        profile.blockSignals(True)
        profile.clear()
        profile.addItem(qt("qt.none"), "")
        for name in _picked(numeric):
            profile.addItem(name, name)
        position = profile.findData(current)
        profile.setCurrentIndex(max(position, 0))
        profile.blockSignals(False)

    for name, (_kind, control) in dialog.controls.items():  # a correction clears the banner that named the field
        signal = (control.textChanged if isinstance(control, QPlainTextEdit) else
                  control.itemChanged if hasattr(control, "itemChanged") else
                  control.toggled if hasattr(control, "toggled") else
                  control.currentIndexChanged if hasattr(control, "currentIndexChanged") else
                  control.textChanged)
        signal.connect(lambda *_, field=name: dialog.clear_field_error(field))
    measure.currentIndexChanged.connect(refresh_measure)
    numeric.itemChanged.connect(refresh_profile)
    refresh_measure()
    refresh_profile()


def message(error):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text
    convert = {"field": caption, "other": caption}
    shown = translate_message(error, engine.ERROR_PREFIX, convert=convert)
    if shown == str(error):
        shown = translate_message(error, "meta.error.", convert=convert)
    return ui(shown) if shown == str(error) else shown
