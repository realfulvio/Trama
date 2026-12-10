"""Titles, column headers and fixed cell values of the PLS regression tables, in the active language.

The engine writes canonical English frames (what a copy, an export and a linked table read); the result view shows the
translation. Worksheet text (variable names, labels, column names, values quoted in a reason) is copied literally.
"""
import re

from . import pls_regression as engine
from .i18n import active_language, localized_count as number, tr, translate_message, ui

_COMPONENT = re.compile(r"Component (\d+)\Z")
_CV = re.compile(r"CV prediction \((\d+)\)\Z")
_CELLS = {
    "Status": {word: f"pls.value.{word}" for word in engine.WORDS},
    "Role": {word: f"pls.value.{word}" for word in engine.WORDS},
    "Term": {engine.INTERCEPT: f"pls.value.{engine.INTERCEPT}"},
    "Item": {word: f"pls.value.{word}" for word in engine.ITEMS},
    "Value": {word: f"pls.value.{word}" for word in (*engine.SCALINGS, *engine.CHOICES, *engine.ASSIGNMENTS)},
}
_SENTENCES = {"Reason": "pls.reason.", "Note": "pls.note."}


def caption(title):
    return tr(f"pls.table.{title}") if title in engine.TITLES else str(title)


def headers(frame):
    found = {}
    for name in frame.columns:
        if not isinstance(name, str):
            continue
        key = f"pls.header.{name}"
        if tr(key) != key:
            found[name] = tr(key)
        elif (match := _COMPONENT.match(name)) is not None:
            found[name] = tr("pls.header.component", index=match.group(1))
        elif (match := _CV.match(name)) is not None:
            found[name] = tr("pls.header.cv", index=match.group(1))
    return found


def labels(title, frame=None):
    """(caption, header names) of the table ``title``; English keeps the canonical names."""
    if active_language() == "en" or title not in engine.TITLES:
        return str(title), {}
    return caption(title), headers(frame) if frame is not None else {}


def word(value):
    """A fixed word of the tables in the active language."""
    key = f"pls.value.{value}"
    return tr(key) if isinstance(value, str) and tr(key) != key else value


def cells(title, frame):
    """``frame`` with the fixed words and the sentences of its text columns translated."""
    if active_language() == "en" or title not in engine.TITLES:
        return frame
    shown = frame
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


def translate_error(error):
    """An engine message in the active language; worksheet names inside it are copied literally."""
    convert = {"limit": number, "count": number}
    return translate_message(str(error), "pls.error.", convert)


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
