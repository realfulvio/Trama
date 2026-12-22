"""Titles, column headers and fixed cell values of the linear discriminant analysis tables, in the active language.

The engine writes canonical English frames (what a copy, an export and a linked table read); the result view shows the
translation. Worksheet text (class labels, folds, column names, values quoted in a reason) is copied literally: a class
called "Used" or "Empirical" is never translated.
"""
import re

import pandas as pd

from . import lda as engine
from .i18n import active_language, localized_count as number, tr, translate_message, ui

_WORD_ITEMS = {"Prior probabilities": frozenset(engine.PRIOR_CHOICES)}
_CELLS = {
    "Status": {word: f"lda.value.{word}" for word in engine.WORDS},
    "Set": {word: f"lda.value.{word}" for word in (engine.TRAINING, engine.NEW)},
    "Item": {item: f"lda.item.{item}" for item in engine.ITEMS},
}
_SENTENCES = {"Reason": "lda.reason.", "Note": "lda.note."}
_FIELDS = {engine.CLASS: "lda.field.class", engine.PREDICTORS: "lda.field.predictors",
           engine.ROW_LABELS: "lda.field.labels", engine.PRIORS: "lda.field.priors",
           engine.VALIDATE: "lda.field.validate", engine.FOLD: "lda.field.fold", engine.SHEET: "lda.field.sheet",
           engine.COLUMNS: "lda.field.columns", engine.SHEET_LABELS: "lda.field.sheet_labels",
           engine.LINKED: "lda.field.linked"}
_PATTERNS = ((re.compile(r"Mean\((?P<label>.*)\)\Z", re.DOTALL), "lda.header.mean", (engine.MEANS,)),
             (re.compile(r"Predicted: (?P<label>.*)\Z", re.DOTALL), "lda.header.predicted",
              (engine.APPARENT_MATRIX, engine.CROSS_MATRIX)),
             (re.compile(r"Standardized (?P<axis>LD\d+)\Z"), "lda.header.standardized", (engine.COEFFICIENTS,)))


def _header(title, name):
    for pattern, key, titles in _PATTERNS:
        if title in titles and (match := pattern.match(name)):
            return tr(key, **match.groupdict())
    key = f"lda.header.{name}"
    return tr(key) if tr(key) != key else None


def labels(title, frame=None):
    """(caption, header names) of the table ``title``; English keeps the canonical names."""
    if active_language() == "en" or title not in engine.TITLES:
        return str(title), {}
    found = {}
    for name in frame.columns if frame is not None else ():
        shown = _header(title, str(name))
        if shown is not None:
            found[name] = shown
    return tr(f"lda.table.{title}"), found


def _summary_value(item, value, following):
    """The words of the summary; a column or a sheet with the same name as a word stays literal."""
    if item in _WORD_ITEMS and value in _WORD_ITEMS[item]:
        return tr(f"lda.value.{value}")
    if item == "Fold column" and value == engine.NOT_ASKED and following != "Folds":
        return tr(f"lda.value.{value}")
    if (item == "New cases sheet" and value in (engine.NOT_ASKED, engine.UNAVAILABLE)
            and following != "New cases listed"):
        return tr(f"lda.value.{value}")
    return value


def cells(title, frame):
    """``frame`` with the fixed words and the sentences of its text columns translated."""
    if active_language() == "en" or title not in engine.TITLES:
        return frame
    shown = frame
    if title == engine.SUMMARY:
        items = shown["Item"].tolist()
        values = [_summary_value(item, value, following)
                  for item, value, following in zip(items, shown["Value"], [*items[1:], None])]
        shown = shown.assign(Value=pd.Series(values, index=shown.index, dtype=object))
    for column, words in _CELLS.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, words=words: tr(words[value]) if isinstance(value, str) and value in words else value)})
    for column, prefix in _SENTENCES.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, prefix=prefix: translate_message(value, prefix, _CONVERT) if value else value)})
    return shown


def translate_error(error):
    """An engine message in the active language; worksheet names inside it are copied literally."""
    convert = {"limit": number, "count": number, "reason": lambda text: translate_message(text, "lda.reason.")}
    return translate_message(str(error), "lda.error.", convert)


_CONVERT = {"problem": translate_error}


def describe_error(error, field=None):
    """The dialog banner for an error: translated, and naming the field it belongs to."""
    field = getattr(error, "field", field)
    text = translate_error(error)
    if not field:
        return text
    label = tr(_FIELDS[field]) if field in _FIELDS else ui(field)
    return text if label.lower() in text.lower() or field.lower() in text.lower() else f"{label}: {text}"
