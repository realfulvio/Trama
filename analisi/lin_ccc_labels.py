"""Titles, headers, fixed words and settings of the Lin's CCC tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the fixed headers, the status and reason words and the settings sheet, and keeps
worksheet text (column names, identifiers, cells of the omitted rows) literal.
"""
import pandas as pd

from . import lin_ccc as engine
from .i18n import active_language, tr
from .lin_ccc_text import HEADER_PREFIX, SETTINGS, SHEET_PREFIX

_STATUS = {engine.OK: "lin.word.ok", engine.R_UNDEFINED: "lin.word.r_undefined",
           engine.UNDEFINED: "lin.word.undefined"}
_INTERVAL = {engine.OK: "lin.word.ok", engine.NOT_REQUESTED: "lin.word.not_requested",
             engine.TOO_FEW: "lin.word.too_few", engine.NO_VALID: "lin.word.no_valid",
             engine.FISHER_NA: "lin.word.fisher_na", engine.NO_CCC: "lin.word.no_ccc"}
_STATE = {engine.MISSING: "missing", engine.EXCLUDED: "excluded", engine.TEXT: "text", engine.INFINITE: "infinite"}
_REASON = {text: f"lin.word.{side.lower()}_{_STATE[state]}" for (side, state), text in engine.REASONS.items()}
_FIXED_VALUES = {"Pairs used", "Moments", "CCC", "Pearson r and Cb", "Shifts", "Confidence interval",
                 "Interval method", "Not included", "Reference"}
_FIXED = {engine.SUMMARY: engine.SUMMARY_COLUMNS, engine.METHODS_SHEET: engine.METHODS_COLUMNS,
          engine.PAIRS_SHEET: engine.PAIRS_COLUMNS, engine.OMITTED_SHEET: engine.OMITTED_COLUMNS,
          engine.SETTINGS_SHEET: ("Value",)}
_NAMES = {"Pairs": "Coppie", "Omitted rows": "Righe omesse", "Valid resamples": "Repliche valide",
          "Non-estimable resamples": "Repliche non stimabili"}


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
    """A reason of the omitted rows (one or two parts joined by '; ') in the active language."""
    if not isinstance(text, str):
        return text
    return "; ".join(tr(_REASON[part]) if part in _REASON else part for part in text.split("; "))


def _setting(name):
    if not isinstance(name, str):
        return name
    return _NAMES.get(name) or SETTINGS.get(name, name)


def cells(title, frame):
    """``frame`` with the fixed words, and the setting names and fixed sentences, in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title == engine.SETTINGS_SHEET:
        values = [SETTINGS.get(value, value) if isinstance(value, str) and (
                      name in _FIXED_VALUES or (name == "Row identifier column" and value == "None (source rows)"))
                  else value for name, value in zip(frame.index, frame["Value"])]  # worksheet names stay literal
        shown = frame.assign(Value=pd.Series(values, index=frame.index, dtype=object)).rename(index=_setting)
        shown.index.name = tr(HEADER_PREFIX + "Setting")
        return shown
    if title == engine.SUMMARY:
        return frame.assign(**{
            "Status": frame["Status"].map(lambda value: tr(_STATUS[value]) if value in _STATUS else value),
            "Interval status": frame["Interval status"].map(
                lambda value: tr(_INTERVAL[value]) if value in _INTERVAL else value)})
    if title == engine.OMITTED_SHEET:
        return frame.assign(Reason=frame["Reason"].map(reason))
    return frame
