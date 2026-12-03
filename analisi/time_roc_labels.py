"""Titles, headers, fixed words and settings of the time-dependent ROC tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export, a linked table and the linked AUC graph
read). The result view shows the translation of the titles, the headers, the status and reason words and the settings
sheet, and keeps worksheet text (column names, codes, subject IDs) literal.
"""
from . import time_roc as engine
from .i18n import active_language, tr
from .time_roc_text import HEADER_PREFIX, SETTINGS, SHEET_PREFIX, WORDS

_FIXED = {*engine.SUMMARY_COLUMNS, *engine.BOOTSTRAP_COLUMNS, *engine.COORDINATE_COLUMNS, *engine.DATA_COLUMNS,
          "Source row", "Setting", "Value"}
_WORD_COLUMNS = {engine.SUMMARY: ("Status", "Interval"), engine.DATA_USED: ("Event or censoring", "Used", "Reason")}


def labels(title, frame=None):
    """(caption, header names) of the table ``title``."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and name in _FIXED and tr(key) != key:
            names[name] = tr(key)
    return tr(SHEET_PREFIX + title), names


def _word(value):
    return WORDS.get(value, value) if isinstance(value, str) else value


def cells(title, frame):
    """``frame`` with the fixed words, the setting names and the fixed sentences in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title == engine.SETTINGS_SHEET:
        values = frame["Value"].map(lambda value: SETTINGS.get(value, _word(value)) if isinstance(value, str)
                                    else value)
        shown = frame.assign(Value=values.to_numpy()).rename(
            index=lambda name: SETTINGS.get(name, name) if isinstance(name, str) else name)
        shown.index.name = tr(HEADER_PREFIX + "Setting")
        return shown
    shown = frame
    changes = {name: frame[name].map(_word).to_numpy() for name in _WORD_COLUMNS.get(title, ()) if name in frame}
    if changes:
        shown = shown.assign(**changes)
    if shown.index.name in _FIXED:
        shown = shown.rename_axis(tr(HEADER_PREFIX + shown.index.name))
    return shown
