"""Titles, headers, fixed words and settings of the MANOVA tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the fixed headers, the notes, cell and matrix words, reasons, choices and the
settings sheet, and keeps worksheet text (column names, levels, identifiers, the model formula) literal.
"""
import pandas as pd

from . import manova as engine
from .i18n import active_language, tr
from .manova_text import HEADER_PREFIX, SETTINGS, SHEET_PREFIX, WORDS

_FIXED = {engine.TESTS: engine.TEST_COLUMNS, engine.CELLS: engine.CELL_FIXED, engine.MATRIX_SHEET: engine.MATRIX_FIXED,
          engine.OMITTED_SHEET: engine.OMITTED_COLUMNS, engine.SETTINGS_SHEET: ("Value",)}
# Settings whose value is worksheet text, a formula or a number: never translated.
_LITERAL = {"Responses", "Factor A", "Covariates", "Row identifier column", "Model", "Levels",
            "Levels without complete rows", "Covariate centre", "Rows used", "Omitted rows", "Model columns",
            "Residual df", "Factor B"}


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


def note(text):
    """A note of the tests sheet; two notes are joined by '; '."""
    if not isinstance(text, str) or not text:
        return text
    return "; ".join(WORDS.get(part, part) for part in text.split("; "))


def reason(text):
    """A reason ('column: state' parts joined by '; ') in the active language; column names stay literal."""
    if not isinstance(text, str) or not text:
        return text
    parts = []
    for part in text.split("; "):
        column, separator, state = part.rpartition(": ")
        parts.append(f"{column}{separator}{WORDS[state]}" if separator and state in engine.STATES else part)
    return "; ".join(parts)


def _matrix(value):
    if isinstance(value, str) and value.startswith("H: "):
        return value  # H: <term>, the term is worksheet text
    return word(value)


def _setting(name, value):
    if not isinstance(value, str):
        return value
    if name in _LITERAL:
        return SETTINGS.get(value, value) if value in ("None", "None (source rows)") else value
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
    if title == engine.TESTS:
        return frame.assign(Note=frame["Note"].map(note))
    if title == engine.CELLS:
        factors = [name for name in frame.columns if name not in engine.CELL_FIXED]
        return frame.assign(**{name: frame[name].map(lambda value: engine_word(value)) for name in factors})
    if title == engine.MATRIX_SHEET:
        return frame.assign(Matrix=frame["Matrix"].map(_matrix))
    if title == engine.OMITTED_SHEET:
        return frame.assign(Reason=frame["Reason"].map(reason))
    return frame


def engine_word(value):
    """Only the fixed 'All rows' label of the cell table is translated; levels are worksheet text."""
    return WORDS[value] if value == engine.ALL_ROWS else value
