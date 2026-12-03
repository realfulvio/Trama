"""Titles, headers, fixed words and settings of the time-dependent AUC comparison tables, in the active language.

The engine writes canonical English frames (copies, exports, linked tables and the linked graph read them). The view
translates titles, headers, status and reason words and the settings sheet with this catalog first and the one of
the single-score time-dependent ROC for everything they share; worksheet text (column names, codes, IDs) stays
literal, and so do the markers A and B.
"""
from . import time_roc as single
from . import time_roc_compare as engine
from .i18n import active_language, tr
from .time_roc_compare_text import HEADER_PREFIX, SETTINGS, SHEET_PREFIX, WORDS
from .time_roc_text import HEADER_PREFIX as SINGLE_HEADER, SETTINGS as SINGLE_SETTINGS, WORDS as SINGLE_WORDS

_FIXED = {*engine.SUMMARY_COLUMNS, *engine.BOOTSTRAP_COLUMNS, *engine.COORDINATE_COLUMNS, *engine.DATA_COLUMNS,
          "Setting", "Value"}
_WORD_COLUMNS = {engine.SUMMARY: ("Status", "Interval"), engine.DATA_USED: ("Event or censoring", "Used", "Reason")}
_ALL_WORDS = {**SINGLE_WORDS, **WORDS}
_ALL_SETTINGS = {**SINGLE_SETTINGS, **SETTINGS}


def _header(name):
    for prefix in (HEADER_PREFIX, SINGLE_HEADER):
        if tr(prefix + name) != prefix + name:
            return tr(prefix + name)
    return name


def labels(title, frame=None):
    """(caption, header names) of the table ``title``."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    names = {name: _header(name) for name in (frame.columns if frame is not None else ())
             if isinstance(name, str) and name in _FIXED and _header(name) != name}
    return tr(SHEET_PREFIX + title), names


def _word(value):
    return _ALL_WORDS.get(value, value) if isinstance(value, str) else value


def cells(title, frame):
    """``frame`` with the fixed words, the setting names and the fixed sentences in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title == engine.SETTINGS_SHEET:
        values = frame["Value"].map(lambda value: _ALL_SETTINGS.get(value, _word(value)) if isinstance(value, str)
                                    else value)
        shown = frame.assign(Value=values.to_numpy()).rename(
            index=lambda name: _ALL_SETTINGS.get(name, name) if isinstance(name, str) else name)
        shown.index.name = _header("Setting")
        return shown
    shown = frame
    changes = {name: frame[name].map(_word).to_numpy() for name in _WORD_COLUMNS.get(title, ()) if name in frame}
    if changes:
        shown = shown.assign(**changes)
    if shown.index.name in _FIXED:
        shown = shown.rename_axis(_header(shown.index.name))
    return shown


__all__ = ["cells", "labels", "single"]
