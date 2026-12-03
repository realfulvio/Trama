"""Titles, column headers and fixed cell values of the Quantile regression tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the headers and the fixed words, and copies worksheet text (levels, labels,
column names) literally. A quantile column ``Q(0.25)`` shows ``Q(0,25)`` in Italian.
"""
import re

from . import quantile_regression as engine
from .i18n import active_language, localized_count as number, tr, translate_message, ui

TITLES = (engine.COEFFICIENTS, engine.MODEL_FIT, engine.FITTED, engine.PREDICTOR_TABLE, engine.BOOTSTRAP_TABLE,
          engine.NOTES, engine.PREDICTIONS, engine.MAPPING, engine.GRAPH_PROFILE, engine.GRAPH_DATA)
_WORDS = (engine.OK, engine.USED, engine.PREDICTED_ONLY, engine.EXCLUDED, engine.MISSING_VALUE, engine.UNSEEN_LEVEL,
          engine.INVALID_VALUE, engine.YES, engine.NO, engine.UNIQUE, engine.NOT_UNIQUE)
_ITEMS = ("Replicates requested", "Valid replicates", "Discarded: missing level", "Discarded: design without full rank",
          "Discarded: solver", "Minimum valid replicates", "Random seed", "Confidence level (%)")
# Fixed words a cell can hold, by the column that holds them.
_CELLS = {
    "Role": {"X axis": "qr.role.x_axis", "Fixed": "qr.role.fixed"},
    "Type": {"Categorical": "qr.type.categorical", "Continuous": "qr.type.continuous"},
    "Source": {"Recipe": "qr.source.recipe", "Default": "qr.source.default"},
    "Term": {"Intercept": "qr.value.Intercept"},
    "Status": {word: f"qr.value.{word}" for word in _WORDS},
    "Solution": {word: f"qr.value.{word}" for word in _WORDS},
    "Crossing": {word: f"qr.value.{word}" for word in _WORDS},
    "Item": {word: f"qr.value.{word}" for word in _ITEMS},
    "Backend": {word: f"qr.value.{word}" for word in (engine.SIMPLEX, engine.INTERIOR)},
}
# Cells that hold a sentence with worksheet text inside, or a fixed sentence.
_SENTENCES = {"Reason": "qr.reason.", "Note": "qr.note."}
_QUANTILE = re.compile(r"Q\((\d+(?:\.\d+)?(?:e-\d+)?)\)\Z")


def caption(title):
    return tr(f"qr.table.{title}") if title in TITLES else str(title)


def headers(frame):
    """Display names for the columns of ``frame`` that have one; predictor columns keep their worksheet name."""
    found = {}
    for name in frame.columns:
        if not isinstance(name, str):
            continue
        key = f"qr.header.{name}"
        if tr(key) != key:
            found[name] = tr(key)
        elif _QUANTILE.match(name):
            found[name] = name.replace(".", ",")
    return found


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
                                                              if isinstance(value, str) and value in words else value)})
    for column, prefix in _SENTENCES.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, prefix=prefix: _sentence(value, prefix) if isinstance(value, str) and value
                else value)})
    return shown


def _sentence(value, prefix):
    """A cell can hold two sentences (the range of the profile and the crossing): each is translated."""
    shown = translate_message(value, prefix)
    if shown != value or prefix != "qr.note.":
        return shown
    parts = re.split(r"(?<=\.) (?=[A-Z])", value)
    if len(parts) < 2:
        return shown
    return " ".join(translate_message(part, prefix) for part in parts)


def translate_error(error):
    """An engine message in the active language; worksheet names inside it are copied literally. The checks shared
    with Multinomial logistic regression raise that analysis's messages."""
    convert = {"limit": number, "count": number, "parameters": number, "rows": number, "replicates": number,
               "reason": lambda text: translate_message(text, "qr.solver."),
               "quantile": lambda text: text.replace(".", ",") if active_language() == "it" else text}
    text = str(error)
    shown = translate_message(text, "qr.error.", convert)
    if shown == text:
        shown = translate_message(text, "mnl.error.", convert)
    return shown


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
