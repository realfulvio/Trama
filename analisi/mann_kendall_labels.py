"""Titles, headers, fixed words and settings of the Mann–Kendall tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the fixed headers, the status and the choices, and keeps worksheet text (column
names, identifiers, reasons' column names) literal.
"""
import pandas as pd

from . import mann_kendall as engine
from .i18n import active_language, tr
from .mann_kendall_text import HEADER_PREFIX, SETTINGS, SHEET_PREFIX, WORDS

_FIXED = {engine.SUMMARY: engine.SUMMARY_COLUMNS, engine.OMITTED_SHEET: engine.OMITTED_COLUMNS,
          engine.SETTINGS_SHEET: ("Value",)}
# Setting names whose value is a worksheet column, a count, or already a number: never translated.
_LITERAL = {engine.RESPONSE, engine.TIME, "Row identifier", "n", "Omitted rows"}


def labels(title, frame=None):
    """(caption, header names) of the table ``title``."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    fixed = set(_FIXED.get(title, ()))
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and name in fixed and tr(key) != key:
            names[name] = tr(key)
    return tr(SHEET_PREFIX + title), names


def word(value):
    return WORDS.get(value, value) if isinstance(value, str) else value


def status(value):
    """A status sentence, or two of them joined by '; ', each translated on its own."""
    if not isinstance(value, str):
        return value
    return "; ".join(WORDS.get(part, part) for part in value.split("; "))


def reason(text):
    """A reason ('column: state' parts joined by '; ') in the active language; column names stay literal."""
    if not isinstance(text, str) or not text:
        return text
    parts = []
    for part in text.split("; "):
        column, separator, state = part.rpartition(": ")
        parts.append(f"{column}{separator}{WORDS[state]}" if separator and state in engine.STATES else part)
    return "; ".join(parts)


def _setting(name, value):
    if name in _LITERAL or not isinstance(value, str):
        return value
    return SETTINGS.get(value) or WORDS.get(value, value)


def cells(title, frame):
    """``frame`` with the fixed words, and the setting names and fixed sentences, in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title == engine.SETTINGS_SHEET:
        values = [_setting(name, value) for name, value in zip(frame.index, frame["Value"])]
        shown = frame.assign(Value=pd.Series(values, index=frame.index, dtype=object)).rename(
            index=lambda name: SETTINGS.get(name, name) if isinstance(name, str) else name)
        shown.index.name = tr(HEADER_PREFIX + "Setting")
        return shown
    if title == engine.SUMMARY:
        return frame.assign(**{
            "Alternative": frame["Alternative"].map(word),
            "Requested p method": frame["Requested p method"].map(word),
            "p method": frame["p method"].map(word),
            "Status": frame["Status"].map(status),
            "Sen slope unit": frame["Sen slope unit"].map(word),
            # The time cell is a worksheet column name, or the fixed words "Row number".
            "Time": frame["Time"].map(lambda value: WORDS.get(value, value)),
        })
    if title == engine.OMITTED_SHEET and len(frame):
        return frame.assign(Reason=frame["Reason"].map(reason))
    return frame
