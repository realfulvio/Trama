"""Classic Qt parts of the Lin's CCC dialog: notes, live hints and the field behaviour.

Two pages: Methods (X, Y, optional row identifier) and Interval and graph. The level shows with either interval,
resamples and seed only with the bootstrap; the hidden fields are saved in the recipe as typed, so a reopened
analysis comes back exactly as it was. The same column in X and Y is refused before any worker starts; two
different columns with identical values only get a note.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from analisi import lin_ccc as engine
from analisi.cohen_kappa_options import read_typed
from analisi.i18n import localized_count, tr, translate_message, ui
from analisi.lin_ccc_text import ERROR_PREFIX

KEEP_HIDDEN = engine.TYPED_FIELDS  # saved even while their row is hidden


def _note(text, name="muted"):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    label.setObjectName(name)
    return label


def read_option(name, control):
    """The value of a field kept while hidden: a typed number, or the text when it does not parse."""
    return read_typed(control.text())


def attach(dialog, pages):
    """Interval visibility, the notes of each page and the live hint on identical columns."""
    interval = dialog.controls[engine.INTERVAL][1]
    x, y = (dialog.controls[name][1] for name in (engine.X, engine.Y))
    variables = pages["variables"]
    variables.addRow(_note(tr("lin.note.data")))
    variables.addRow(_note(tr("lin.note.concordance")))
    hint = _note("", "infoBanner")
    variables.addRow(hint)
    interval_note = _note("")
    pages["options"].addRow(interval_note)
    dialog.lin_hint = hint

    def refresh_hint(*_):
        lines = [tr("lin.hint." + key, **values)
                 for key, values in engine.hints(dialog.data, {engine.X: x.currentData(), engine.Y: y.currentData()})]
        hint.setText("\n".join(lines))
        hint.setVisible(bool(lines))

    def refresh(*_):
        dialog._set_field_visibility(engine.visibility(interval.currentData()))
        interval_note.setText(tr("lin.note.interval." + str(interval.currentData())))
        if dialog.error_field in dialog.hidden:
            dialog.clear_field_error(dialog.error_field)

    for name, (_kind, control) in dialog.controls.items():  # a correction clears the banner that named the field
        signal = (control.toggled if hasattr(control, "toggled") else
                  control.currentIndexChanged if hasattr(control, "currentIndexChanged") else
                  control.textChanged if hasattr(control, "textChanged") else None)
        if signal is not None:
            signal.connect(lambda *_, field=name: dialog.clear_field_error(field))
    for control in (x, y):  # X and Y name each other in the "same column" message
        control.currentIndexChanged.connect(lambda *_: dialog.clear_field_error(engine.X))
        control.currentIndexChanged.connect(lambda *_: dialog.clear_field_error(engine.Y))
        control.currentIndexChanged.connect(refresh_hint)
    interval.currentIndexChanged.connect(refresh)
    refresh_hint()
    refresh()


def message(error):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    shown = translate_message(error, ERROR_PREFIX, convert={"field": caption, "other": caption, "limit": localized_count,
                                                          "count": localized_count, "high": localized_count})
    return ui(shown) if shown == str(error) else shown
