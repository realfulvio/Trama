"""Titles, headers, fixed words and settings of the Exploratory factor analysis tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result
view shows the translation of the titles, the fixed headers ("Factor 2" becomes "Fattore 2"), the status, reason and
row words and the settings sheet, and keeps worksheet text (column names, identifiers) literal.
"""
import re

import pandas as pd

from . import factor_analysis as engine
from .factor_analysis_text import HEADER_PREFIX, INTERFACE, SETTINGS, SHEET_PREFIX
from .i18n import active_language, tr

_FACTOR = re.compile(r"Factor (\d+)")
_UNROTATED = re.compile(r"Unrotated (\d+)")
_WORDS = {english: "efa." + key for key, (english, _) in INTERFACE.items()
          if key.startswith("word.") and "{" not in english}
_REASON = {"efa." + key: re.compile("^" + re.escape(INTERFACE[key][0]).replace(re.escape("{column}"), "(?P<column>.+)")
                                    + "$")
           for key in engine.STATE_WORDS.values()}
_FIXED_VALUES = {"Complete rows", "Correlations", "Estimation", "Test of fit", "Rotation", "Order and signs",
                 "Factor scores", "Sampling adequacy", "Not included", "Reference", "Promax", "Loadings", "Variance",
                 "Parallel analysis", "Random numbers", "Reference (Promax)", "Reference (parallel analysis)"}


def _header(name):
    if not isinstance(name, str):
        return None
    match = _FACTOR.fullmatch(name)
    if match:
        return tr("efa.word.factor", number=match.group(1))
    key = HEADER_PREFIX + name
    shown = tr(key)
    return shown if shown != key else None


def labels(title, frame=None):
    """(caption, header names) of the table ``title``."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    names = {}
    matrix = title in engine.MATRIX_SHEETS
    for name in (frame.columns if frame is not None else ()):
        if matrix:
            continue  # worksheet column names
        shown = _header(name)
        if shown is not None:
            names[name] = shown
    return tr(SHEET_PREFIX + title), names


def word(text):
    """A fixed word (status parts joined by '; ', Yes/No, Overall, the variance rows) in the active language."""
    if not isinstance(text, str):
        return text
    return "; ".join(tr(_WORDS[part]) if part in _WORDS else part for part in text.split("; "))


def reason(text):
    """A reason of the omitted rows ('X2 missing; X4 excluded') in the active language; column names stay literal."""
    if not isinstance(text, str):
        return text
    parts = []
    for part in text.split("; "):
        for key, pattern in _REASON.items():
            match = pattern.fullmatch(part)
            if match:
                part = tr(key, column=match.group("column"))
                break
        parts.append(part)
    return "; ".join(parts)


def _index_name(frame, default):
    name = frame.index.name
    return tr(HEADER_PREFIX + name) if isinstance(name, str) and tr(HEADER_PREFIX + name) != HEADER_PREFIX + name \
        else default


def cells(title, frame):
    """``frame`` with the fixed words, the row names and the settings in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title == engine.SETTINGS_SHEET:
        values = [SETTINGS.get(value, value) if isinstance(value, str) and (
                      name in _FIXED_VALUES or (name == "Row identifier column" and value == "None (source rows)"))
                  else value for name, value in zip(frame.index, frame["Value"])]  # worksheet names stay literal
        shown = frame.assign(Value=pd.Series(values, index=frame.index, dtype=object))
        shown = shown.rename(index=lambda name: SETTINGS.get(name, name) if isinstance(name, str) else name)
        shown.index.name = tr(HEADER_PREFIX + "Setting")
        return shown
    if title == engine.LOADINGS:
        shown = frame.assign(**{"At lower bound": frame["At lower bound"].map(word)})
        shown.index.name = _index_name(frame, frame.index.name)
        return shown
    if title == engine.STRUCTURE:
        shown = frame.copy(deep=False)
        shown.index.name = _index_name(frame, frame.index.name)
        return shown
    if title == engine.PHI:
        shown = frame.rename(index=lambda name: _header(name) or name)
        shown.index.name = _index_name(frame, frame.index.name)
        return shown
    if title == engine.COMMON:
        shown = frame.rename(index=word)
        shown.index.name = _index_name(frame, frame.index.name)
        return shown
    if title == engine.PARALLEL_SHEET:
        return frame.assign(**{"Above threshold": frame["Above threshold"].map(word)})
    if title == engine.PARALLEL_SUMMARY:
        return frame.assign(Note=frame["Note"].map(word))
    if title == engine.FIT:
        return frame.assign(Status=frame["Status"].map(word),
                            Rotation=frame["Rotation"].map(lambda value: SETTINGS.get(value, value)))
    if title == engine.ADEQUACY:
        shown = frame.rename(index=lambda name: word(name) if name == engine.OVERALL else name)
        shown.index.name = _index_name(frame, frame.index.name)
        return shown
    if title == engine.VARIANCE:
        shown = frame.rename(index=word)
        shown.index.name = _index_name(frame, frame.index.name)
        return shown
    if title == engine.ROTATION_SHEET:
        shown = frame.rename(index=lambda name: tr("efa.word.unrotated", number=_UNROTATED.fullmatch(name).group(1))
                             if isinstance(name, str) and _UNROTATED.fullmatch(name) else name)
        shown.index.name = _index_name(frame, frame.index.name)
        return shown
    if title == engine.OMITTED_SHEET:
        return frame.assign(Reason=frame["Reason"].map(reason))
    if title in engine.MATRIX_SHEETS:
        shown = frame.copy(deep=False)
        shown.index.name = _index_name(frame, frame.index.name)
        return shown
    return frame
