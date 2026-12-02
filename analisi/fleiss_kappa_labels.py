"""Titles, headers, fixed words and settings of the Fleiss' kappa tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the headers, the status and reason words and the settings sheet, and keeps
worksheet text (column names, category labels, subject labels) literal.
"""
import math
import re

import numpy as np

from . import fleiss_kappa as engine
from .fleiss_kappa_text import HEADER_PREFIX, NUMBERED_SETTINGS, SETTINGS, SHEET_PREFIX
from .i18n import active_language, tr

_WORDS = {
    "Status": {engine.OK: "fleiss.word.ok", engine.UNDEFINED: "fleiss.word.undefined",
               engine.TOO_FEW: "fleiss.word.too_few", engine.NO_VALID: "fleiss.word.no_valid"},
    "Reason": {engine.MISSING_RATING: "fleiss.word.missing_rating", engine.MISSING_COUNT: "fleiss.word.missing_count"},
}
_NUMBERED = re.compile(r"(Rater column|Category column|Category) (\d+)")


def labels(title, frame=None):
    """(caption, header names) of the table ``title``. Category columns keep their literal labels."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    fixed = set(engine.SUMMARY_COLUMNS + engine.CATEGORY_COLUMNS + list(engine.SUBJECT_FIXED)
                + engine.DISCARDED_COLUMNS + ["Value"])
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and name in fixed and tr(key) != key:
            names[name] = tr(key)
    return tr(SHEET_PREFIX + title), names


def _setting(name):
    if not isinstance(name, str):
        return name
    if name in SETTINGS:
        return SETTINGS[name]
    match = _NUMBERED.fullmatch(name)
    return f"{NUMBERED_SETTINGS[match.group(1)]} {match.group(2)}" if match else name


def cells(title, frame):
    """``frame`` with the fixed words, and the setting names and fixed sentences, in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title == engine.SETTINGS_SHEET:
        values = frame["Value"].map(lambda value: SETTINGS.get(value, value) if isinstance(value, str) else value)
        shown = frame.assign(Value=values).rename(index=_setting)
        shown.index.name = tr(HEADER_PREFIX + "Setting")
        return shown
    shown = frame
    for column, words in _WORDS.items():
        if column in shown and column in (engine.SUMMARY_COLUMNS if title == engine.SUMMARY else
                                          engine.DISCARDED_COLUMNS if title == engine.DISCARDED_SHEET else ()):
            shown = shown.assign(**{column: shown[column].map(
                lambda value, words=words: tr(words[value]) if value in words else value)})
    return shown


def full_digits(name, value, metric=None):
    """Every digit of a stored real number: the shortest text that reads back as the same value.

    The result grid otherwise shows ten significant digits; a number format chosen for the
    column still wins, because the grid applies it before this renderer.
    """
    if isinstance(value, (float, np.floating)) and math.isfinite(value) and not float(value).is_integer():
        return repr(float(value))
    return None
