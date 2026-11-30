"""Titles, column headers and fixed cell values of the Multinomial logistic regression tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the headers and the fixed words, and copies worksheet text (class names, levels,
column names) literally.
"""
from . import multinomial_logit as engine
from .i18n import active_language, localized_count as number, tr, translate_message, ui

TITLES = (engine.COEFFICIENTS, engine.MODEL_FIT, engine.CLASSES, engine.PREDICTOR_TABLE, engine.CONFUSION,
          engine.MEASURES, engine.FITTED, engine.PREDICTIONS, engine.MAPPING, engine.GRAPH_PROFILE, engine.GRAPH_DATA)
# Fixed words a cell can hold, by the column that holds them.
_CELLS = {
    "Role": {"Class": "mnl.role.class", "Reference": "mnl.role.reference", "X axis": "mnl.role.x_axis",
             "Fixed": "mnl.role.fixed"},
    "Type": {"Categorical": "mnl.type.categorical", "Continuous": "mnl.type.continuous"},
    "Source": {"Recipe": "mnl.source.recipe", "Default": "mnl.source.default"},
    "Measure": {"Accuracy": "mnl.value.Accuracy", "Mean log-loss": "mnl.value.Mean log-loss",
                "Multiclass Brier score": "mnl.value.Multiclass Brier score"},
    "Data": {"Estimation data": "mnl.value.Estimation data"},
    "Term": {"Intercept": "mnl.value.Intercept"},
}
# Cells that hold a sentence with worksheet text inside.
_SENTENCES = {"Reason": "mnl.reason.", "Note": "mnl.note."}


def caption(title):
    return tr(f"mnl.table.{title}") if title in TITLES else str(title)


def headers(frame):
    """Display names for the columns of ``frame`` that have one; class probabilities (P(label)) stay as they are."""
    return {name: tr(f"mnl.header.{name}") for name in frame.columns
            if isinstance(name, str) and tr(f"mnl.header.{name}") != f"mnl.header.{name}"}


def labels(title, frame=None):
    """(caption, header names) of the table ``title``; ``frame`` is needed for the headers only."""
    if active_language() == "en" or title not in TITLES:
        return str(title), {}
    return caption(title), headers(frame) if frame is not None else {}


def cells(title, frame):
    """``frame`` with the fixed words and the sentences of its text columns translated."""
    if active_language() == "en" or title not in TITLES:
        return frame
    shown = frame
    for column, words in _CELLS.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(lambda value, words=words: tr(words[value])
                                                              if value in words else value)})
    for column, prefix in _SENTENCES.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, prefix=prefix: translate_message(value, prefix) if isinstance(value, str) and value
                else value)})
    return shown


def translate_error(error):
    """An engine message in the active language; worksheet names inside it are copied literally."""
    return translate_message(str(error), "mnl.error.", {"limit": number, "count": number, "parameters": number,
                                                        "minimum": number})


def describe_error(error, field=None):
    """The dialog banner for an error: translated, and naming the field it belongs to."""
    field = getattr(error, "field", field)
    message = translate_error(error)
    if not field:
        return message
    label = ui(field)
    named = message.lower()
    if field.lower() not in named and label.lower() not in named:
        message = f"{label}: {message}"
    return message
