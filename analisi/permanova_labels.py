"""Titles, headers, fixed words and settings of the PERMANOVA tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the fixed headers, the status, method and source words, the choices and the
settings sheet, and keeps worksheet text (column names, levels, identifiers) literal.
"""
import pandas as pd

from . import permanova as engine
from .permanova_text import HEADER_PREFIX, LIMITS, SETTINGS, SHEET_PREFIX
from .i18n import active_language, tr

_WORDS = {engine.OK: "permanova.word.ok", engine.TOTAL_ZERO: "permanova.word.total_zero",
          engine.RESIDUAL_ZERO: "permanova.word.residual_zero", engine.SINGLE: "permanova.word.single",
          engine.AUTO_MC: "permanova.word.automatic_mc", engine.AUTO_EXACT: "permanova.word.automatic_exact",
          engine.NOT_COMPUTED: "permanova.word.not_computed", engine.OVER: "permanova.word.over",
          engine.NONE: "permanova.word.none", engine.SOURCE_GROUPS: "permanova.word.groups",
          engine.SOURCE_RESIDUAL: "permanova.word.residual", engine.SOURCE_TOTAL: "permanova.word.total",
          **engine.CHOICE_KEYS}
_STATE = {engine.MISSING: "permanova.word.missing", engine.EXCLUDED: "permanova.word.excluded",
          engine.TEXT: "permanova.word.text", engine.INFINITE: "permanova.word.infinite"}
_FIXED = {engine.SUMMARY: engine.SUMMARY_COLUMNS, engine.TABLE: engine.TABLE_COLUMNS,
          engine.GROUPS_SHEET: engine.GROUPS_COLUMNS, engine.BLOCKS_SHEET: engine.BLOCKS_COLUMNS,
          engine.OMITTED_SHEET: engine.OMITTED_COLUMNS, engine.SETTINGS_SHEET: ("Value",)}
# Settings whose value is worksheet text or a number, never a fixed word.
_LITERAL = {"Responses", "Factor", "Row identifier column", "N", "Omitted rows", "Groups", "Blocks", "Tie tolerance",
            "Seed", "Permutations"}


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


def word(value):
    if isinstance(value, str) and value in _WORDS:
        return tr(_WORDS[value])
    return value


def _setting(name, value):
    if not isinstance(value, str):
        return value
    if name == "Block" and value != engine.NONE:
        return value  # a worksheet column
    if name in _LITERAL:
        return value
    if name == "Limits" and value == LIMITS[0].format(**engine.LIMIT_VALUES):
        return LIMITS[1].format(**{key: number.replace(",", ".") for key, number in engine.LIMIT_VALUES.items()})
    if name == "Reference":
        return value
    if value in SETTINGS:
        return SETTINGS[value]
    return word(value)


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
        shown = frame.assign(**{name: frame[name].map(word) for name in ("Distance", "p method", "Status",
                                                                          "Distinct assignments")})
        return shown.assign(Block=[word(value) if value == engine.NONE else value for value in frame["Block"]])
    if title == engine.TABLE:
        return frame.assign(Source=frame["Source"].map(word))
    if title == engine.BLOCKS_SHEET:
        return frame.assign(**{"Distinct assignments": frame["Distinct assignments"].map(word)})
    if title == engine.OMITTED_SHEET:
        return frame.assign(Reason=frame["Reason"].map(reason))
    return frame
