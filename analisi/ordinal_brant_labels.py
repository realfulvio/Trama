"""Titles, column headers and fixed cell values of the Brant test sheets of Ordinal logistic regression.

The engine writes canonical English frames (what a copy, an export and a linked table read). The result view shows the
translation of the titles, the headers and the fixed words, and copies worksheet text (thresholds, terms) literally.
"""
from . import ordinal_brant as engine
from .i18n import active_language, tr

_VALUES = {engine.GLOBAL, engine.INTERCEPT, *engine.STATUSES}
_NOTES = {text: f"ord.brant.note.{key}" for key, text in engine.NOTES.items()}


def owns(title):
    return title in engine.SHEETS


def labels(title, frame=None):
    """(caption, header names) of a Brant sheet in the active language."""
    if active_language() == "en" or not owns(title):
        return str(title), {}
    names = (*frame.columns, frame.index.name) if frame is not None else ()
    headers = {name: tr(f"ord.brant.header.{name}") for name in names if isinstance(name, str)
               and tr(f"ord.brant.header.{name}") != f"ord.brant.header.{name}"}
    return tr(f"ord.brant.table.{title}"), headers


def _word(value):
    if isinstance(value, str) and value in _VALUES:
        return tr(f"ord.brant.value.{value}")
    if isinstance(value, str) and value in _NOTES:
        return tr(_NOTES[value])
    return value


def cells(title, frame):
    """``frame`` with the fixed words translated; the index (terms, thresholds) only where it is a fixed word."""
    if active_language() == "en" or not owns(title):
        return frame
    shown = frame
    for column in ("Term", "Status", "Note"):
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(_word)})
    if shown.index.name in ("Term", "Threshold"):
        shown = shown.rename(index=_word)
    return shown
