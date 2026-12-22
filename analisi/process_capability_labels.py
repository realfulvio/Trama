"""Titles, headers, fixed words and settings of the process capability tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and the linked graph read). The result
view shows the short sheet names translated, the fixed headers, dispersions, sides, notes and reasons, and keeps
worksheet text (column names, subgroups, identifiers, the unit) literal. Numbers are never touched.
"""
import pandas as pd

from . import process_capability as engine
from .i18n import active_language, tr
from .process_capability_text import HEADER_PREFIX, SETTINGS, SHEET_PREFIX, WORDS

# Settings whose value is worksheet text or a number: never translated.
_LITERAL = {"Measurement column", "Subgroup column", "Row identifier column", "Unit"}
_WORD_COLUMNS = ("Dispersion", "Side", "Note")


def owns(title, frame=None):
    return title in engine.SHEETS


def labels(title, frame=None):
    """(caption, header names) of the table ``title``: short translated sheet names in both languages."""
    if title not in engine.SHEETS:
        return str(title), {}
    caption = tr(SHEET_PREFIX + title)
    if active_language() == "en":
        return caption, {}
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and tr(key) != key:
            names[name] = tr(key)
    return caption, names


def word(value):
    return WORDS.get(value, value) if isinstance(value, str) else value


def reason(text):
    """A reason ('column: state' parts joined by '; ') in the active language; column names stay literal."""
    if not isinstance(text, str) or not text:
        return text
    parts = []
    for part in text.split("; "):
        column, separator, state = part.rpartition(": ")
        if separator and state in engine.STATES:
            parts.append(f"{column}{separator}{WORDS[state]}")
        else:
            parts.append(WORDS.get(part, part))
    return "; ".join(parts)


def _setting(name, value):
    if not isinstance(value, str):
        return value
    if name in _LITERAL:
        return WORDS["None"] if value == "None" else value
    return SETTINGS.get(value) or WORDS.get(value, value)


def cells(title, frame):
    """``frame`` with the fixed words, and the setting names and fixed sentences, in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title in (engine.SETTINGS_SHEET, engine.SUMMARY):
        values = [_setting(name, value) for name, value in zip(frame.index, frame["Value"])]
        shown = frame.assign(Value=pd.Series(values, index=frame.index, dtype=object)).rename(
            index=lambda name: SETTINGS.get(name, name) if isinstance(name, str) else name)
        shown.index.name = tr(HEADER_PREFIX + ("Setting" if title == engine.SETTINGS_SHEET else "Statistic"))
        return shown
    changes = {name: frame[name].map(word) for name in _WORD_COLUMNS if name in frame.columns}
    if title == engine.OUTSIDE and "Side" in frame.columns:
        changes["Side"] = frame["Side"].map(word)
    if "Reason" in frame.columns:
        changes["Reason"] = frame["Reason"].map(reason)
    return frame.assign(**changes) if changes else frame
