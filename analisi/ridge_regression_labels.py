"""Titles, column headers and fixed cell values of the ridge regression tables, in the active language.

The engine writes canonical English frames (what a copy, an export and a linked table read); the result view shows the
translation. Worksheet text (variable names, labels, values quoted in a reason) is copied literally.
"""
import re

import pandas as pd

from . import ridge_regression as engine
from .i18n import active_language, localized_count as number, tr, translate_message, ui

_CV = re.compile(r"Out-of-fold prediction \(λ = (.+)\)\Z")
_WORD_ITEMS = frozenset({"Standardize predictors", "Scale of the predictors", "Lambda choice"})
_CELLS = {
    "Status": {word: f"ridge.value.{word}" for word in engine.WORDS},
    "Term": {engine.INTERCEPT: f"ridge.value.{engine.INTERCEPT}"},
    "Item": {item: f"ridge.item.{item}" for item in engine.ITEMS},
}
_SENTENCES = {"Reason": "ridge.reason.", "Note": "ridge.note."}
# The captions of this dialog: a field name shared with other analyses (Folds, Seed) keeps the wording shown here.
_FIELDS = {engine.RESPONSE: "ridge.field.response", engine.PREDICTORS: "ridge.field.predictors",
           engine.ROW_LABELS: "ridge.field.labels", engine.STANDARDIZE: "ridge.field.standardize",
           engine.CHOICE: "ridge.field.choice", engine.LAMBDA: "ridge.field.lambda",
           engine.LAMBDAS: "ridge.field.lambdas", engine.FOLDS: "ridge.field.folds", engine.SEED: "ridge.field.seed"}


def caption(title):
    return tr(f"ridge.table.{title}") if title in engine.TITLES else str(title)


def shown_number(text):
    return text.replace(".", ",") if active_language() == "it" else text


def headers(frame):
    found = {}
    for name in frame.columns:
        if not isinstance(name, str):
            continue
        key = f"ridge.header.{name}"
        if tr(key) != key:
            found[name] = tr(key)
        elif (match := _CV.match(name)) is not None:
            found[name] = tr("ridge.header.cv", value=shown_number(match.group(1)))
    return found


def labels(title, frame=None):
    """(caption, header names) of the table ``title``; English keeps the canonical names."""
    if active_language() == "en" or title not in engine.TITLES:
        return str(title), {}
    return caption(title), headers(frame) if frame is not None else {}


def word(value):
    """A fixed word of the tables in the active language."""
    key = f"ridge.value.{value}"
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
                lambda value, prefix=prefix: translate_message(value, prefix) if isinstance(value, str) and value
                else value)})
    return shown


_DECIMAL = re.compile(r"[+-]?\d+\.\d+(?:[eE][+-]?\d+)?\Z")


def _decimal(text):
    """A λ quoted by the engine with the decimal comma (text that is not a plain number stays as typed)."""
    return text.replace(".", ",") if _DECIMAL.match(text) else text


def translate_error(error):
    """An engine message in the active language; worksheet names inside it are copied literally."""
    convert = {"limit": number, "count": number, "value": _decimal}
    return translate_message(str(error), "ridge.error.", convert)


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
