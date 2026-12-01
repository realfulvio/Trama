"""Titles, column headers and fixed words of the Meta-regression (REML) tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the headers and the fixed words, and copies worksheet text (study labels, column
names, levels) literally.
"""
from . import meta_regression as engine
from .i18n import active_language, tr, ui
from .meta_regression_text import HEADER_PREFIX, SHEET_PREFIX

_WORDS = {"Scale": {"Difference": "metareg.word.difference", engine.LOG_SCALE: "metareg.word.ln_ratio"},
          "Tau² status": {engine.BOUNDARY: "metareg.word.boundary", engine.INTERIOR: "metareg.word.interior"},
          "Inference": {engine.WALD: "metareg.choice.wald", engine.MODIFIED_KH: "meta.choice.mkh"}}


def caption(title):
    return tr(SHEET_PREFIX + title) if title in engine.SHEETS else str(title)


def headers(frame):
    """Display names of the fixed columns of ``frame``; worksheet columns (moderators, profile) stay as they are."""
    names = {}
    own = set(frame.attrs.get("moderators", ()))
    for name in frame.columns:
        if name in own:
            continue
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and tr(key) != key:
            names[name] = tr(key)
    return names


def labels(title, frame=None):
    """(caption, header names) of the table ``title``; ``frame`` is needed for the headers only."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    return caption(title), headers(frame) if frame is not None else {}


def cells(title, frame):
    """``frame`` with the fixed words of the model and coefficient tables translated."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    shown = frame
    for column, words in _WORDS.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, words=words: tr(words[value]) if value in words else value)})
    return shown
