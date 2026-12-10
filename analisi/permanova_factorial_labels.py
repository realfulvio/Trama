"""Titles, headers, fixed words and settings of the factorial PERMANOVA tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the fixed headers, the status, method and section words, the choices and the
settings sheet, and keeps worksheet text (column names, levels, blocks, identifiers, formulas) literal.
"""
import pandas as pd

from . import permanova_factorial as engine
from .permanova_factorial_text import HEADER_PREFIX, LIMITS, SETTINGS, SHEET_PREFIX
from .i18n import active_language, tr

_WORDS = {engine.OK: "pfact.word.ok", engine.RESIDUAL_ZERO: "pfact.word.residual_zero",
          engine.SINGLE: "pfact.word.single", engine.AUTO_MC: "pfact.word.automatic_mc",
          engine.AUTO_EXACT: "pfact.word.automatic_exact", engine.NOT_COMPUTED: "pfact.word.not_computed",
          engine.OVER: "pfact.word.over", engine.NONE: "pfact.word.none", engine.CELL: "pfact.word.cell",
          engine.BLOCK_ROW: "pfact.word.block", engine.ALL_ROWS: "pfact.word.all_rows",
          engine.EXACT: "pfact.choice.exact", engine.MONTE_CARLO: "pfact.choice.monte_carlo"}
_STATE = {engine.MISSING: "pfact.word.missing", engine.EXCLUDED: "pfact.word.excluded",
          engine.TEXT: "pfact.word.text", engine.INFINITE: "pfact.word.infinite"}
_FIXED = {engine.MODEL_SHEET: engine.MODEL_COLUMNS, engine.TERMS_SHEET: engine.TERM_COLUMNS,
          engine.DESIGN_SHEET: engine.DESIGN_COLUMNS, engine.OMITTED_SHEET: engine.OMITTED_COLUMNS,
          engine.SETTINGS_SHEET: ("Value",)}
# Settings whose value is worksheet text, a formula with worksheet names or a number, never a fixed word.
_LITERAL = {"Responses", "Factor A", "Factor B", "Model", "Row identifier column", "N", "Omitted rows",
            "Levels of Factor A", "Levels of Factor B", "Blocks", "Seed", "Permutations", "Reference"}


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
    if title in (engine.MODEL_SHEET, engine.TERMS_SHEET):
        return frame.assign(**{name: frame[name].map(word) for name in ("p method", "Status")})
    if title == engine.DESIGN_SHEET:
        return frame.assign(**{"Section": frame["Section"].map(word),
                               "Block": [word(value) if value == engine.ALL_ROWS else value
                                         for value in frame["Block"]],
                               "Row permutations": frame["Row permutations"].map(word)})
    if title == engine.OMITTED_SHEET:
        return frame.assign(Reason=frame["Reason"].map(reason))
    return frame
