"""Titles, headers, fixed words and settings of the control chart tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export, a linked graph and a linked table read).
The result view shows the short sheet names (Statistics, Limits, Signals, Omitted rows, Points, Settings) translated,
the fixed headers, phases, charts, rules, states and reasons, and keeps worksheet text (column names, phase levels,
identifiers, subgroups) literal.
"""
import pandas as pd

from . import control_chart as engine
from .control_chart_text import HEADER_PREFIX, SETTINGS, SHEET_PREFIX, WORDS
from .i18n import active_language, tr

# Settings and statistics whose value is worksheet text or a number: never translated.
_LITERAL = {"Measurement", "Phase column", "Reference phase", "Monitoring phase", "Subgroup column",
            "Reference interval", "Monitoring interval"}
_WORD_COLUMNS = ("Phase", "Chart", "Value signal", "Dispersion signal", "Eight on one side", "Status", "Rule", "Kind",
                 "Note")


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
    if name in _LITERAL or not isinstance(value, str):
        return value
    if name == "Chart":
        return tr(engine.CHOICE_KEYS[value]) if value in engine.CHOICE_KEYS else value
    if name in ("Order", "Row identifier column") and value not in SETTINGS:
        return value  # a column name
    return SETTINGS.get(value) or WORDS.get(value, value)


_ORDER_RULES = {
    "Ascending by the order column; equal keys keep their worksheet order; a row without a key is omitted":
        "Crescente per la colonna d’ordine; a parità di chiave resta l’ordine del foglio; una riga senza chiave è "
        "omessa",
    "Worksheet rows from top to bottom": "Righe del foglio dall’alto in basso",
}


def cells(title, frame):
    """``frame`` with the fixed words, and the setting names and fixed sentences, in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title in (engine.SETTINGS_SHEET, engine.STATISTICS):
        values = [_ORDER_RULES.get(value, _setting(name, value)) if isinstance(value, str) else value
                  for name, value in zip(frame.index, frame["Value"])]
        shown = frame.assign(Value=pd.Series(values, index=frame.index, dtype=object)).rename(
            index=lambda name: SETTINGS.get(name, "Regola dell’ordine" if name == "Order rule" else name)
            if isinstance(name, str) else name)
        shown.index.name = tr(HEADER_PREFIX + ("Setting" if title == engine.SETTINGS_SHEET else "Statistic"))
        return shown
    changes = {name: frame[name].map(word) for name in _WORD_COLUMNS if name in frame.columns}
    if "Reason" in frame.columns:
        changes["Reason"] = frame["Reason"].map(reason)
    return frame.assign(**changes) if changes else frame
