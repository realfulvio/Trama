"""Titles, column headers and fixed cell words of the subgroup sheets of Meta-analysis of effect estimates.

The engine writes canonical English frames (what a copy, an export and a linked table read). The result view shows
the translation of titles, headers and fixed words; subgroup levels, study labels and numbers are shown literally.
"""
from . import meta_subgroups as engine
from .i18n import active_language, tr
from .meta_subgroups_text import CHANGES_IT, HEADERS_IT, VALUES_IT

_WORD_COLUMNS = ("Tau² status", "Prediction status", "Measure", "Model scale", "Heterogeneity model", "Inference",
                 "Test", "Weights", "Contrast")


def owns(title):
    return title in engine.SHEETS


def labels(title, frame=None):
    """(caption, header names) of a subgroup sheet in the active language."""
    if active_language() == "en" or not owns(title):
        return str(title), {}
    names = list(frame.columns) if frame is not None else []
    return tr(f"metasub.table.{title}"), {name: HEADERS_IT[name] for name in names if name in HEADERS_IT}


def _word(value):
    return VALUES_IT.get(value, value) if isinstance(value, str) else value


def _causes(value):
    if not isinstance(value, str):
        return value
    return "; ".join(VALUES_IT.get(part, part) for part in value.split("; "))


def _changes(value):
    if not isinstance(value, str) or value == engine.NO_CHANGES:
        return _word(value)
    for english, italian in CHANGES_IT.items():
        value = value.replace(english, italian) if value.startswith(english) or f"; {english}" in value else value
    return value


def cells(title, frame):
    """``frame`` with the fixed words translated; levels, labels and numbers are unchanged."""
    if active_language() == "en" or not owns(title):
        return frame
    shown = frame
    for column in _WORD_COLUMNS:
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(_word)})
    if "Cause" in shown:
        shown = shown.assign(Cause=shown["Cause"].map(_causes))
    if "Level changes" in shown:
        shown = shown.assign(**{"Level changes": shown["Level changes"].map(_changes)})
    return shown
