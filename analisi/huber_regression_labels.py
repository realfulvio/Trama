"""Titles, column headers and fixed cell values of the Huber robust regression tables, in the active language.

The engine writes canonical English frames (what a copy, an export and a linked table read); the result view shows the
translation. Worksheet text (variable names, labels, values quoted in a reason) is copied literally.
"""
import re

import pandas as pd

from . import huber_regression as engine
from .i18n import active_language, localized_count as number, tr, translate_message, ui

_WORD_ITEMS = frozenset({"Scale estimate", "Fit status", "External predictions"})
_CELLS = {
    "Status": {word: f"huber.value.{word}" for word in engine.WORDS},
    "Term": {engine.INTERCEPT: f"huber.value.{engine.INTERCEPT}"},
    "Item": {item: f"huber.item.{item}" for item in engine.ITEMS},
}
_SENTENCES = {"Reason": "huber.reason.", "Note": "huber.note."}
_FIELDS = {engine.RESPONSE: "huber.field.response", engine.PREDICTORS: "huber.field.predictors",
           engine.ROW_LABELS: "huber.field.labels", engine.K: "huber.field.k", engine.SHEET: "huber.field.sheet",
           engine.COLUMNS: "huber.field.columns", engine.SHEET_LABELS: "huber.field.sheet_labels",
           engine.LINKED: "huber.field.linked"}
_DECIMAL = re.compile(r"[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\Z")


def labels(title, frame=None):
    """(caption, header names) of the table ``title``; English keeps the canonical names."""
    if active_language() == "en" or title not in engine.TITLES:
        return str(title), {}
    found = {}
    for name in frame.columns if frame is not None else ():
        key = f"huber.header.{name}"
        if tr(key) != key:
            found[name] = tr(key)
    return tr(f"huber.table.{title}"), found


def cells(title, frame):
    """``frame`` with the fixed words and the sentences of its text columns translated."""
    if active_language() == "en" or title not in engine.TITLES:
        return frame
    shown = frame
    if title == engine.SUMMARY:
        values = [tr(f"huber.value.{value}") if item in _WORD_ITEMS else value
                  for item, value in zip(shown["Item"], shown["Value"])]
        shown = shown.assign(Value=pd.Series(values, index=shown.index, dtype=object))
    for column, words in _CELLS.items():
        if column in shown and title != engine.MAPPING_TABLE:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, words=words: tr(words[value]) if isinstance(value, str) and value in words else value)})
    for column, prefix in _SENTENCES.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, prefix=prefix: translate_message(value, prefix, _CONVERT) if value else value)})
    return shown


def _decimal(text):
    """A number quoted by the engine with the decimal comma (text that is not a plain number stays as typed)."""
    return text.replace(".", ",") if active_language() == "it" and _DECIMAL.match(text) else text


def translate_error(error):
    """An engine message in the active language; worksheet names inside it are copied literally."""
    convert = {"limit": number, "count": number, "value": _decimal, "change": _decimal,
               "reason": lambda text: translate_message(text, "huber.reason.")}
    return translate_message(str(error), "huber.error.", convert)


_CONVERT = {"problem": translate_error}


def describe_error(error, field=None):
    """The dialog banner for an error: translated, and naming the field it belongs to."""
    field = getattr(error, "field", field)
    text = translate_error(error)
    if not field:
        return text
    label = tr(_FIELDS[field]) if field in _FIELDS else ui(field)
    return text if label.lower() in text.lower() or field.lower() in text.lower() else f"{label}: {text}"
