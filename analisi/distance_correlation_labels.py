"""Titles, headers, fixed words and settings of the distance correlation tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the fixed headers, the status and reason words, the choices and the settings
sheet, and keeps worksheet text (column names, identifiers) literal.
"""
import pandas as pd

from . import distance_correlation as engine
from .distance_correlation_text import HEADER_PREFIX, LIMITS, SETTINGS, SHEET_PREFIX
from .i18n import active_language, tr

_STATUS = {engine.OK: "dcor.word.ok", engine.CONSTANT_X: "dcor.word.constant_x",
           engine.CONSTANT_Y: "dcor.word.constant_y", engine.CONSTANT_BOTH: "dcor.word.constant_both",
           engine.NOT_POSITIVE: "dcor.word.not_positive", engine.NOT_RUN: "dcor.word.not_run"}
_STATE = {engine.MISSING: "dcor.word.missing", engine.EXCLUDED: "dcor.word.excluded", engine.TEXT: "dcor.word.text",
          engine.INFINITE: "dcor.word.infinite"}
_CHOICES = {name: tr_key for name, tr_key in engine.CHOICE_KEYS.items()}
_FIXED = {engine.SUMMARY: engine.SUMMARY_COLUMNS, engine.TEST_SHEET: engine.TEST_COLUMNS,
          engine.VARIABLES_SHEET: engine.VARIABLES_COLUMNS, engine.OMITTED_SHEET: engine.OMITTED_COLUMNS,
          engine.SETTINGS_SHEET: ("Value",)}
_LITERAL = {"X variables", "Y variables", "Row identifier column", "N", "Omitted rows", "Tie tolerance",
            "Permutations enumerated", "Seed"}  # settings whose value is worksheet text or a number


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


def reason(text):
    """A reason of the omitted rows ('column: state' parts joined by '; ') in the active language."""
    if not isinstance(text, str):
        return text
    parts = []
    for part in text.split("; "):
        column, separator, state = part.rpartition(": ")
        parts.append(f"{column}{separator}{tr(_STATE[state])}" if separator and state in _STATE else part)
    return "; ".join(parts)


def _word(value):
    if isinstance(value, str) and value in _STATUS:
        return tr(_STATUS[value])
    if isinstance(value, str) and value in _CHOICES:
        return tr(_CHOICES[value])
    if value == engine.TAIL_RULE:
        return SETTINGS[value]
    return value


def cells(title, frame):
    """``frame`` with the fixed words, and the setting names and fixed sentences, in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title == engine.SETTINGS_SHEET:
        values = [value if name in _LITERAL or not isinstance(value, str) else
                  (SETTINGS.get(value) or (_word(value) if value in _STATUS or value in _CHOICES else value))
                  for name, value in zip(frame.index, frame["Value"])]
        limits = LIMITS[0].format(**engine.LIMIT_VALUES)
        values = [SETTINGS["None (source rows)"] if name == "Row identifier column" and value == "None (source rows)"
                  else LIMITS[1].format(**{key: number.replace(",", ".") for key, number in engine.LIMIT_VALUES.items()})
                  if name == "Limits" and value == limits else value for name, value in zip(frame.index, values)]
        shown = frame.assign(Value=pd.Series(values, index=frame.index, dtype=object)).rename(
            index=lambda name: SETTINGS.get(name, name) if isinstance(name, str) else name)
        shown.index.name = tr(HEADER_PREFIX + "Setting")
        return shown
    if title == engine.SUMMARY:
        return frame.assign(**{name: frame[name].map(_word) for name in ("Scale", "Statistic", "Status")})
    if title == engine.TEST_SHEET:
        return frame.assign(**{name: frame[name].map(_word) for name in ("Method", "Tail rule", "Status")})
    if title == engine.OMITTED_SHEET:
        return frame.assign(Reason=frame["Reason"].map(reason))
    return frame
