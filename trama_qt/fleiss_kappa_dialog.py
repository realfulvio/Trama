"""Classic Qt parts of the Fleiss' kappa dialog: format switch, notes, live hints and the field behaviour.

Two pages: Ratings, Interval and graph. The input format chooses which ticked list is shown (rater columns or
category count columns); the hidden list keeps its ticks and order, and both are saved in the recipe, so a reopened
analysis comes back exactly as it was. An information banner (never an error) points out two ticked columns with the
same values in every row and rater columns that look like counts per category.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from analisi import fleiss_kappa as engine
from analisi.cohen_kappa_options import read_typed
from analisi.fleiss_kappa_text import ERROR_PREFIX
from analisi.i18n import localized_count, tr, translate_message, ui

from .cochran_q_dialog import ConditionOrder

KEEP_HIDDEN = (engine.RATERS, engine.CATEGORIES, *engine.TYPED_FIELDS, engine.GRAPH_KIND)  # saved even while hidden


def _note(text, name="muted"):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    label.setObjectName(name)
    return label


def read_option(name, control):
    """The value of a field kept while hidden: ticked columns, a combo choice, or a bootstrap field as typed."""
    if isinstance(control, ConditionOrder):
        return control.values()
    if hasattr(control, "currentData"):
        return control.currentData()
    return read_typed(control.text())


def attach(dialog, pages):
    """Format, interval and per-category visibility, the notes of each page and the live hints."""
    fmt, interval, per_category, show_graph = (
        dialog.controls[name][1]
        for name in (engine.INPUT, engine.INTERVAL, engine.PER_CATEGORY, engine.SHOW_GRAPH))
    raters, categories = (dialog.controls[name][1] for name in (engine.RATERS, engine.CATEGORIES))
    variables = pages["variables"]
    note = _note("")
    variables.addRow(note)
    hint = _note("", "infoBanner")
    variables.addRow(hint)
    pages["options"].addRow(_note(tr("fleiss.note.interval")))
    dialog.fleiss_hint = hint

    def refresh_hint(*_):
        try:
            options = dialog.options()
        except Exception:  # a half-typed bootstrap field never hides the hint
            options = {engine.INPUT: fmt.currentData(), engine.RATERS: raters.values(),
                       engine.CATEGORIES: categories.values()}
        lines = [tr("fleiss.hint." + key, **values) for key, values in engine.hints(dialog.data, options)]
        hint.setText("\n".join(lines))
        hint.setVisible(bool(lines))

    def refresh(*_):
        dialog._set_field_visibility(engine.visibility(
            fmt.currentData(), interval.currentData(), per_category.isChecked(), show_graph.isChecked()))
        note.setText(tr("fleiss.note.counts" if fmt.currentData() == engine.BY_COUNT else "fleiss.note.raters"))
        if dialog.error_field in dialog.hidden:
            dialog.clear_field_error(dialog.error_field)
        refresh_hint()

    for name, (_kind, control) in dialog.controls.items():  # a correction clears the banner that named the field
        signal = (control.changed if isinstance(control, ConditionOrder) else
                  control.toggled if hasattr(control, "toggled") else
                  control.currentIndexChanged if hasattr(control, "currentIndexChanged") else
                  control.textChanged if hasattr(control, "textChanged") else None)
        if signal is not None:
            signal.connect(lambda *_, field=name: dialog.clear_field_error(field))
    fmt.currentIndexChanged.connect(refresh)
    interval.currentIndexChanged.connect(refresh)
    per_category.toggled.connect(refresh)
    show_graph.toggled.connect(refresh)
    raters.changed.connect(refresh_hint)
    categories.changed.connect(refresh_hint)
    refresh()


def message(error):
    """An engine message in the active language; field names inside it become the dialog captions."""
    caption = lambda text: tr(engine.LABEL_KEYS[text]) if text in engine.LABEL_KEYS else text  # noqa: E731
    shown = translate_message(error, ERROR_PREFIX, convert={"field": caption, "other": caption, "limit": localized_count,
                                                          "count": localized_count, "high": localized_count})
    return ui(shown) if shown == str(error) else shown
