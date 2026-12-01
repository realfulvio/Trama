"""Titles, column headers and fixed words of the Cochran's Q tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export and a linked table read). The result view
shows the translation of the titles, the headers and the fixed words, and copies worksheet text (condition names,
subject labels) literally.
"""
from . import cochran_q as engine
from .cochran_q_text import HEADER_PREFIX, SHEET_PREFIX
from .i18n import active_language, tr

_WORDS = {"Distribution": {engine.CHI_SQUARE: "cochran.word.chi_square"},
          "Note": {engine.NO_VARIATION: "cochran.word.no_variation"}}


def labels(title, frame=None):
    """(caption, header names) of the table ``title``."""
    if active_language() == "en" or title not in engine.SHEETS:
        return str(title), {}
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and tr(key) != key:
            names[name] = tr(key)
    return tr(SHEET_PREFIX + title), names


def cells(title, frame):
    """``frame`` with the fixed words of the test table translated."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    shown = frame
    for column, words in _WORDS.items():
        if column in shown:
            shown = shown.assign(**{column: shown[column].map(
                lambda value, words=words: tr(words[value]) if value in words else value)})
    return shown
