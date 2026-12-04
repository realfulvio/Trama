"""Titles, column headers and fixed cell values of the Canonical correlation tables, in the active language.

The engine writes canonical English frames (what a copy, an export and a linked table read); the result view shows the
translation. Worksheet text (variable names, labels, column names, values quoted in a reason) is copied literally.
"""
import re

from . import canonical_correlation as engine
from .i18n import active_language, localized_count as number, tr, translate_message, ui

_PAIR = re.compile(r"Pair (\d+)\Z")
_CELLS = {
    "Status": {word: f"cca.value.{word}" for word in engine.WORDS},
    "Item": {word: f"cca.value.{word}" for word in engine.ITEMS},
}
_SENTENCES = {"Reason": "cca.reason.", "Note": "cca.note."}


def caption(title):
    return tr(f"cca.table.{title}") if title in engine.TITLES else str(title)


def headers(frame):
    found = {}
    for name in frame.columns:
        if not isinstance(name, str):
            continue
        key = f"cca.header.{name}"
        if tr(key) != key:
            found[name] = tr(key)
        elif (match := _PAIR.match(name)) is not None:
            found[name] = tr("cca.caption.pair", pair=match.group(1))
    return found


def labels(title, frame=None):
    """(caption, header names) of the table ``title``; English keeps the canonical names."""
    if active_language() == "en" or title not in engine.TITLES:
        return str(title), {}
    return caption(title), headers(frame) if frame is not None else {}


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
    return translate_message(str(error), "cca.error.", convert)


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
