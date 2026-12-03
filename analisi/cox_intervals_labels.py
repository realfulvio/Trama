"""Titles, headers, fixed words and messages of the Cox regression on intervals, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the sheets that only the interval format writes, of its measure and note names and of the
"Model SE" header; worksheet text (subjects, strata, column names, levels) stays literal. The sheets shared with the
single-time Cox regression keep their usual captions.
"""
from . import cox_intervals as engine
from .cox_intervals_catalog import EN, LABEL_KEYS
from .i18n import active_language, translate_message, tr, ui

OWN = (engine.RISK_SHEET, engine.EXCLUDED_SHEET, engine.NOTES_SHEET)
_STATUS = {EN["coxint.status.estimated"]: "coxint.status.estimated",
           EN["coxint.status.no_events"]: "coxint.status.no_events"}
_NOTES = {value: key for key, value in EN.items() if key.startswith("coxint.note.") and "{" not in value}


def owns(title, frame=None):
    """True for a sheet written by the interval format (the shared ones are recognised by their own rows/columns)."""
    if title in OWN:
        return True
    if frame is None:
        return False
    if title == engine.MODEL:
        return "Subjects" in frame.index and "Intervals" in frame.index
    if title == engine.STRATA_SHEET:
        return "Subjects" in frame.columns and "Intervals" in frame.columns
    if title == engine.COEFFICIENTS:
        return "Model SE" in frame.columns
    return False


def _header(name):
    key = "coxint.header." + str(name)
    return tr(key) if isinstance(name, str) and key in EN else None


def labels(title, frame=None):
    """(caption, header names) of an interval sheet."""
    if active_language() == "en":
        return str(title), {}
    caption = tr("coxint.sheet." + title) if title in OWN else str(title)
    names = {}
    for name in (frame.columns if frame is not None else ()):
        shown = _header(name)
        if shown and (title in OWN or name in ("Model SE", "Subjects", "Intervals", "Status")):
            names[name] = shown
    return caption, names


def _note(text):
    if text in _NOTES:
        return tr(_NOTES[text])
    return translate_message(text, "coxint.note.")


def cells(title, frame):
    """``frame`` with the fixed words, measure and topic names and the fixed sentences in Italian."""
    if active_language() == "en":
        return frame
    if title == engine.MODEL:
        shown = frame.rename(index=lambda name: tr("coxint.measure." + name) if isinstance(name, str) else name)
        shown.index.name = tr("coxint.header.Measure")
        return shown
    if title == engine.NOTES_SHEET:
        shown = frame.rename(index=lambda name: tr("coxint.topic." + name) if isinstance(name, str) else name)
        shown.index.name = tr("coxint.header.Topic")
        return shown.assign(Note=[_note(text) if isinstance(text, str) else text for text in frame["Note"]])
    if title == engine.EXCLUDED_SHEET:
        return frame.assign(Problem=frame["Problem"].map(
            lambda value: tr("coxint.problem." + value) if ("coxint.problem." + str(value)) in EN else value))
    if title == engine.STRATA_SHEET and "Status" in frame:
        shown = frame.assign(Status=frame["Status"].map(lambda value: tr(_STATUS[value]) if value in _STATUS
                                                          else value))
        shown.index.name = tr("coxint.header.Stratum")
        return shown
    if title == engine.RISK_SHEET:
        return frame
    return frame


def _field(name):
    """A field caption as the interval dialog shows it: Time is the end of the interval there."""
    if name == engine.TIME:
        return tr("coxint.field.stop")
    return tr(LABEL_KEYS[name]) if name in LABEL_KEYS else ui(name)


def message(error):
    """An engine message of the interval format in the active language; anything else is returned unchanged."""
    states = {"empty": "vuota", "excluded": "esclusa"}
    return translate_message(str(error), "coxint.error.", convert={
        "field": _field, "other": _field, "output": ui,
        "state": lambda value: states.get(value, value) if active_language() == "it" else value})
