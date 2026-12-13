"""Titles, headers, status words and summary of the HC3 robust sheets, in the active language.

The engine writes canonical English frames (they are what a copy, an export and the acceptance adapter read). The
result view shows the translation of the titles, the fixed headers, the status and reason words and the summary items
and sentences; term labels, contrast names, cells and numbers stay literal.
"""
import pandas as pd

from . import anova_hc3 as engine
from .anova_hc3_text import HEADER_PREFIX, SHEET_PREFIX, SUMMARY, WORD_PREFIX, WORDS
from .i18n import active_language, tr


def labels(title, frame=None):
    """(caption, header names) of the robust sheet ``title``."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and tr(key) != key:
            names[name] = tr(key)
    return tr(SHEET_PREFIX + title), names


def word(value):
    """A status or reason word in the active language; anything else unchanged."""
    if isinstance(value, str) and value in WORDS:
        return tr(WORD_PREFIX + value)
    return value


def _summary_value(value):
    if isinstance(value, str):
        return SUMMARY.get(value, word(value))
    return value


def cells(title, frame):
    """``frame`` with the fixed words and the summary items and sentences in Italian."""
    if active_language() == "en" or title not in engine.SHEETS or frame is None:
        return frame
    if title == engine.SUMMARY_SHEET:
        values = pd.Series([_summary_value(value) for value in frame["Value"]], index=frame.index, dtype=object)
        shown = frame.assign(Value=values).rename(index=lambda name: SUMMARY.get(name, name))
        shown.index.name = tr(HEADER_PREFIX + "Item")
        return shown
    if title in (engine.WALD_SHEET, engine.CONTRAST_SHEET):
        columns = {name: frame[name].map(word) for name in ("Status", "Reason") if name in frame}
        return frame.assign(**columns)
    return frame
