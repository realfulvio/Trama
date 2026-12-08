"""Titles, headers, fixed words and settings of the exact sign test tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the fixed headers, the status, sign and reason words, the choices and the settings
sheet, and keeps worksheet text (column names, identifiers) literal.
"""
import pandas as pd

from . import sign_test as engine
from .i18n import active_language, tr
from .sign_test_text import HEADER_PREFIX, SETTINGS, SHEET_PREFIX, WORDS

_FIXED = {engine.SUMMARY: engine.SUMMARY_COLUMNS, engine.DETAIL_SHEET: engine.DETAIL_COLUMNS,
          engine.OMITTED_SHEET: engine.OMITTED_COLUMNS, engine.SETTINGS_SHEET: ("Value",)}
# Settings whose value is worksheet text or a number: never translated.
_LITERAL = {engine.VALUES, engine.FIRST, engine.SECOND, "Z", "Row identifier column", "n", "Omitted rows",
            "Threshold δ", "Requested level"}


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
    if name == "Numerical method" and value == engine.numerical_method().format(**engine.LIMIT_VALUES):
        return SETTINGS[engine.numerical_method()].format(
            **{key: number.replace(",", ".") for key, number in engine.LIMIT_VALUES.items()})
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
        return frame.assign(**{name: frame[name].map(word) for name in ("Data", "Interval", "Alternative",
                                                                        "p status")})
    if title == engine.DETAIL_SHEET:
        return frame.assign(Sign=frame["Sign"].map(word), Reason=frame["Reason"].map(reason))
    if title == engine.OMITTED_SHEET:
        return frame.assign(Reason=frame["Reason"].map(reason))
    return frame
