"""Titles, headers, fixed words and settings of the Krippendorff's alpha tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the fixed headers, the metric, status and reason words and the settings sheet,
and keeps worksheet text (column names, category labels, subject labels) literal.
"""
import re

import pandas as pd

from . import krippendorff_alpha as engine
from .i18n import active_language, tr
from .krippendorff_alpha_text import HEADER_PREFIX, NUMBERED_SETTINGS, SETTINGS, SHEET_PREFIX

_WORDS = {
    "Status": {engine.OK: "kripp.word.ok", engine.UNDEFINED: "kripp.word.undefined",
               engine.UNDEFINED_PERIOD: "kripp.word.undefined_period",
               engine.TOO_FEW: "kripp.word.too_few", engine.NO_VALID: "kripp.word.no_valid"},
    "Reason": {engine.NO_RATINGS: "kripp.word.none", engine.ONE_RATING: "kripp.word.one"},
    "Metric": {name: key for name, key in engine.CHOICE_KEYS.items() if name in engine.METRICS},
}
_COLUMNS = {engine.SUMMARY: ("Status", "Metric"), engine.OMITTED_SHEET: ("Reason",)}
_FIXED_VALUES = {"Metric", "Category order", "Subjects used", "Category labels", "Coincidences",
                 "Expected coincidences", "Distance", "Alpha", "Confidence interval", "Bootstrap method",
                 "Not included", "Reference", "Circular distances"}
_NUMBERED = re.compile(r"(Rater column|Category) (\d+)")
_FIXED = {engine.SUMMARY: (*engine.SUMMARY_COLUMNS, engine.PERIOD_COLUMN), engine.COINCIDENCE_SHEET: engine.MATRIX_FIXED,
          engine.EXPECTED_SHEET: engine.MATRIX_FIXED, engine.DISTANCE_SHEET: engine.MATRIX_FIXED,
          engine.SUBJECT_SHEET: engine.SUBJECT_FIXED, engine.OMITTED_SHEET: engine.OMITTED_COLUMNS,
          engine.SETTINGS_SHEET: ("Value",)}


def labels(title, frame=None):
    """(caption, header names) of the table ``title``. Category columns keep their literal labels."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    fixed = set(_FIXED.get(title, ()))
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and name in fixed and tr(key) != key:
            names[name] = tr(key)
    return tr(SHEET_PREFIX + title), names


def _setting(name):
    if not isinstance(name, str):
        return name
    if name in SETTINGS:
        return SETTINGS[name]
    if name == "Order labels not in the data":
        return "Etichette dell’ordine assenti dai dati"
    match = _NUMBERED.fullmatch(name)
    return f"{NUMBERED_SETTINGS[match.group(1)]} {match.group(2)}" if match else name


def cells(title, frame):
    """``frame`` with the fixed words, and the setting names and fixed sentences, in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title == engine.SETTINGS_SHEET:
        values = [SETTINGS.get(value, value) if isinstance(value, str) and (
                      name in _FIXED_VALUES or (name == "Subject column" and value == "None (source rows)")) else value
                  for name, value in zip(frame.index, frame["Value"])]  # worksheet names and labels stay literal
        shown = frame.assign(Value=pd.Series(values, index=frame.index, dtype=object)).rename(index=_setting)
        shown.index.name = tr(HEADER_PREFIX + "Setting")
        return shown
    shown = frame
    for column in _COLUMNS.get(title, ()):
        if column in shown:
            words = _WORDS[column]
            shown = shown.assign(**{column: shown[column].map(
                lambda value, words=words: tr(words[value]) if value in words else value)})
    return shown
