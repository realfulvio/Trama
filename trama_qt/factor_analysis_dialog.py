"""Classic Qt parts of the Exploratory factor analysis dialog: notes, live hints and the field behaviour.

Three pages: Variables (the columns and the optional row identifier), Model (factors, rotation, Promax power,
Varimax tolerance, scores, scree plot) and Parallel analysis (off by default; simulations, percentile, seed). The
tolerance shows with Varimax and Promax, the power with Promax, the simulation settings with the parallel analysis;
each is saved in the recipe as typed even while hidden, so a reopened analysis comes back exactly as it was. Every
check that needs no estimate (columns, complete rows, constant columns, rank, degrees of freedom, the ranges and the
work of the simulation) runs in the dialog before any worker starts.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from analisi import factor_analysis as engine
from analisi.cohen_kappa_options import read_typed
from analisi.factor_analysis_text import ERROR_PREFIX
from analisi.i18n import localized_count, tr, translate_message, ui

KEEP_HIDDEN = (engine.TOLERANCE, engine.POWER, engine.SIMULATIONS, engine.PERCENTILE,
               engine.SEED)  # saved even while their rows are hidden
PAGE = "parallel"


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


def _checked(control):
    return [control.item(i).text() for i in range(control.count())
            if control.item(i).checkState() == Qt.CheckState.Checked]


def attach(dialog, pages):
    """Field visibility, the notes of each page and the live hint on the factors the variables allow."""
    rotation = dialog.controls[engine.ROTATION][1]
    variables = dialog.controls[engine.VARIABLES][1]
    factors = dialog.controls[engine.FACTORS][1]
    parallel = dialog.controls[engine.PARALLEL][1]
    pages["variables"].addRow(_note(tr("efa.note.data")))
    pages[PAGE].addRow(_note(tr("efa.note.parallel")))
    model = pages["options"]
    model.addRow(_note(tr("efa.note.model")))
    rotation_note = _note("")
    model.addRow(rotation_note)
    model.addRow(_note(tr("efa.note.order")))
    hint = _note("", "infoBanner")
    model.addRow(hint)
    dialog.efa_hint = hint

    def refresh_hint(*_):
        options = {engine.VARIABLES: _checked(variables), engine.FACTORS: read_typed(factors.text())}
        lines = [tr("efa.hint." + key, **values) for key, values in engine.hints(dialog.data, options)]
        hint.setText("\n".join(lines))
        hint.setVisible(bool(lines))

    def refresh(*_):
        dialog._set_field_visibility(engine.visibility(rotation.currentData(), parallel.isChecked()))
        rotation_note.setText(tr("efa.note.rotation." + str(rotation.currentData())))
        if dialog.error_field in dialog.hidden:
            dialog.clear_field_error(dialog.error_field)

    for name, (_kind, control) in dialog.controls.items():  # a correction clears the banner that named the field
        signal = (control.toggled if hasattr(control, "toggled") else
                  control.currentIndexChanged if hasattr(control, "currentIndexChanged") else
                  control.itemChanged if hasattr(control, "itemChanged") else
                  control.textChanged if hasattr(control, "textChanged") else None)
        if signal is not None:
            signal.connect(lambda *_, field=name: dialog.clear_field_error(field))
    variables.itemChanged.connect(lambda *_: dialog.clear_field_error(engine.FACTORS))
    variables.itemChanged.connect(refresh_hint)
    factors.textChanged.connect(refresh_hint)
    rotation.currentIndexChanged.connect(refresh)
    parallel.toggled.connect(refresh)
    refresh_hint()
    refresh()


def message(error):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    counts = {name: localized_count for name in ("limit", "count", "high", "rows", "most", "simulations")}
    shown = translate_message(error, ERROR_PREFIX, convert={"field": caption, **counts})
    return ui(shown) if shown == str(error) else shown
