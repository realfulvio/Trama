"""Titles, headers, fixed words and settings of the Fine–Gray tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the headers, the status words, the model measures and the settings sheet, and
keeps worksheet text (column names, codes, level and profile labels) literal.
"""
from . import fine_gray as engine
from .fine_gray_text import HEADER_PREFIX, SETTINGS, SHEET_PREFIX
from .i18n import active_language, tr

_STATUS = {engine.OK: "fg.word.ok", engine.BEYOND: "fg.word.beyond"}
_FIXED = {*engine.COEFFICIENT_COLUMNS, *engine.REFERENCE_COLUMNS, *engine.BASELINE_COLUMNS, *engine.PROFILE_COLUMNS,
          *engine.PREDICTED_COLUMNS, "Value", "Term", "Measure", "Predictor", "Profile", "Setting"}


def labels(title, frame=None):
    """(caption, header names) of the table ``title``. Predictor columns keep their worksheet names."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and name in _FIXED and tr(key) != key:
            names[name] = tr(key)
    return tr(SHEET_PREFIX + title), names


def cells(title, frame):
    """``frame`` with the fixed words, the measure and setting names and the fixed sentences in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title in (engine.SETTINGS_SHEET, engine.MODEL):
        shown = frame.rename(index=lambda name: SETTINGS.get(name, name) if isinstance(name, str) else name)
        if title == engine.SETTINGS_SHEET:
            shown = shown.assign(Value=frame["Value"].map(
                lambda value: SETTINGS.get(value, value) if isinstance(value, str) else value).to_numpy())
        shown.index.name = tr(HEADER_PREFIX + ("Setting" if title == engine.SETTINGS_SHEET else "Measure"))
        return shown
    if frame.index.name in _FIXED:
        frame = frame.rename_axis(tr(HEADER_PREFIX + frame.index.name))
    if title == engine.PREDICTED:
        return frame.assign(Status=frame["Status"].map(lambda value: tr(_STATUS[value]) if value in _STATUS else value),
                            Profile=frame["Profile"].map(
                                lambda value: tr("fg.word.baseline") if value == engine.BASELINE_LABEL else value))
    if title == engine.PROFILE_SHEET:
        return frame.rename(index=lambda value: tr("fg.word.baseline") if value == engine.BASELINE_LABEL else value)
    return frame
