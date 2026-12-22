"""Titles, column headers and fixed cell values of the binary elastic net logistic regression tables, in the active
language.

The engine writes canonical English frames (what a copy, an export and a linked table read); the result view shows the
translation. Worksheet text (variable names, classes, labels, values quoted in a reason) is copied literally.
"""
import re

import pandas as pd

from . import enet_logit as engine
from .i18n import active_language, localized_count as number, tr, translate_message, ui

_CV = re.compile(r"Out-of-fold P\(event\) \(λ = (.+)\)\Z")
_PATH = re.compile(r"Coefficient · (.+)\Z", re.DOTALL)
_WORD_ITEMS = frozenset({"Scale of the predictors", "Lambda choice", "Fold assignment", "Fit status",
                         "External predictions"})
_CELLS = {
    "Status": {word: f"elogit.value.{word}" for word in engine.WORDS},
    "Selection": {word: f"elogit.value.{word}" for word in engine.WORDS},
    "Fit": {engine.ALL_ROWS: f"elogit.value.{engine.ALL_ROWS}"},
    "Term": {engine.INTERCEPT: f"elogit.value.{engine.INTERCEPT}"},
    "Item": {item: f"elogit.item.{item}" for item in engine.ITEMS},
}
_SENTENCES = {"Reason": "elogit.reason.", "Note": "elogit.note."}
# The captions of this dialog: a field name shared with other analyses (Folds, Seed) keeps the wording shown here.
_FIELDS = {engine.RESPONSE: "elogit.field.response", engine.EVENT: "elogit.field.event",
           engine.PREDICTORS: "elogit.field.predictors", engine.ROW_LABELS: "elogit.field.labels",
           engine.ALPHA: "elogit.field.alpha", engine.CHOICE: "elogit.field.choice",
           engine.LAMBDA: "elogit.field.lambda", engine.LAMBDAS: "elogit.field.lambdas",
           engine.ASSIGNMENT: "elogit.field.assignment", engine.FOLDS: "elogit.field.folds",
           engine.SEED: "elogit.field.seed", engine.FOLD_COLUMN: "elogit.field.fold_column",
           engine.SHEET: "elogit.field.sheet", engine.COLUMNS: "elogit.field.columns",
           engine.SHEET_LABELS: "elogit.field.sheet_labels", engine.LINKED: "elogit.field.linked"}


def caption(title):
    return tr(f"elogit.table.{title}") if title in engine.TITLES else str(title)


def shown_number(text):
    return text.replace(".", ",") if active_language() == "it" else text


def headers(frame):
    found = {}
    for name in frame.columns:
        if not isinstance(name, str):
            continue
        key = f"elogit.header.{name}"
        if tr(key) != key:
            found[name] = tr(key)
        elif (match := _CV.match(name)) is not None:
            found[name] = tr("elogit.header.cv", value=shown_number(match.group(1)))
        elif (match := _PATH.match(name)) is not None:
            found[name] = tr("elogit.header.path", name=match.group(1))
    return found


def labels(title, frame=None):
    """(caption, header names) of the table ``title``; English keeps the canonical names."""
    if active_language() == "en" or title not in engine.TITLES:
        return str(title), {}
    return caption(title), headers(frame) if frame is not None else {}


def word(value):
    """A fixed word of the tables in the active language."""
    key = f"elogit.value.{value}"
    return tr(key) if isinstance(value, str) and tr(key) != key else value


def cells(title, frame):
    """``frame`` with the fixed words and the sentences of its text columns translated."""
    if active_language() == "en" or title not in engine.TITLES:
        return frame
    shown = frame
    if title == engine.SUMMARY and {"Item", "Value"}.issubset(shown.columns):
        values = [word(value) if item in _WORD_ITEMS else value for item, value in zip(shown["Item"], shown["Value"])]
        shown = shown.assign(Value=pd.Series(values, index=shown.index, dtype=object))
    for column, words in _CELLS.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, words=words: tr(words[value]) if isinstance(value, str) and value in words else value)})
    for column, prefix in _SENTENCES.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, prefix=prefix: translate_message(value, prefix, _CONVERT) if isinstance(value, str)
                and value else value)})
    return shown


_DECIMAL = re.compile(r"[+-]?\d+\.\d+(?:[eE][+-]?\d+)?\Z")


def _decimal(text):
    """A λ or α quoted by the engine with the decimal comma (text that is not a plain number stays as typed)."""
    return text.replace(".", ",") if _DECIMAL.match(text) else text


def translate_error(error):
    """An engine message in the active language; worksheet names inside it are copied literally."""
    convert = {"limit": number, "count": number, "value": _decimal, "kkt": _decimal}
    return translate_message(str(error), "elogit.error.", convert)


_CONVERT = {"problem": lambda text: translate_error(text)}


def describe_error(error, field=None):
    """The dialog banner for an error: translated, and naming the field it belongs to."""
    field = getattr(error, "field", field)
    message = translate_error(error)
    if not field:
        return message
    label = tr(_FIELDS[field]) if field in _FIELDS else ui(field)
    named = message.lower()
    if field.lower() not in named and label.lower() not in named:
        message = f"{label}: {message}"
    return message
