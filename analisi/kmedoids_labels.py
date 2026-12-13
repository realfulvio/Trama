"""Titles, headers, fixed words and settings of the K-medoids (PAM) tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export, a linked graph and a linked table read).
The result view shows the sheet names, the fixed headers, the status, phase, distance and medoid words and the settings
sheet translated, and keeps worksheet text (variable names, identifiers) and every number literal.
"""
import pandas as pd

from . import kmedoids as engine
from .i18n import active_language, tr
from .kmedoids_text import HEADER_PREFIX, LIMITS, SETTINGS, SHEET_PREFIX

_WORDS = {engine.LOCAL: "kmedoids.word.local", engine.YES: "kmedoids.word.yes", engine.NO: "kmedoids.word.no",
          engine.NONE: "kmedoids.word.none", engine.BUILD: "kmedoids.word.build", engine.SWAP: "kmedoids.word.swap",
          engine.ALL: "kmedoids.word.all", **engine.CHOICE_KEYS}
_STATE = {engine.MISSING: "kmedoids.word.missing", engine.EXCLUDED: "kmedoids.word.excluded",
          engine.TEXT: "kmedoids.word.text", engine.INFINITE: "kmedoids.word.infinite"}
_FIXED = {engine.SUMMARY: engine.SUMMARY_COLUMNS, engine.MEDOIDS: engine.MEDOID_COLUMNS,
          engine.ASSIGNMENTS: engine.ASSIGNMENT_COLUMNS, engine.TRACE: engine.TRACE_COLUMNS,
          engine.SILHOUETTE: engine.SILHOUETTE_COLUMNS, engine.SILHOUETTE_GROUPS: engine.SILHOUETTE_GROUP_COLUMNS,
          engine.OMITTED_SHEET: engine.OMITTED_COLUMNS, engine.SETTINGS_SHEET: ("Value",)}
# Settings whose value is worksheet text or a number, never a fixed word.
_LITERAL = {"Variables", "Row identifier column", "N", "Omitted rows", "Distinct points", "k", "Tie tolerance", "Swaps",
            "Work", "Reference"}


def owns(title, frame=None):
    return title in engine.SHEETS


def labels(title, frame=None):
    """(caption, header names) of the table ``title``."""
    if title not in engine.SHEETS:
        return str(title), {}
    caption = tr(SHEET_PREFIX + title)
    if active_language() == "en":
        return caption, {}
    fixed = set(_FIXED.get(title, ()))
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and name in fixed and tr(key) != key:
            names[name] = tr(key)
    return caption, names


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
    if name == "Row identifier column" and value == "None (source rows)":
        return SETTINGS[value]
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
    if title == engine.SUMMARY:
        return frame.assign(**{name: frame[name].map(word) for name in ("Distance", "Status")})
    if title == engine.ASSIGNMENTS:
        return frame.assign(Medoid=frame["Medoid"].map(word))
    if title == engine.TRACE:
        return frame.assign(Phase=frame["Phase"].map(word))
    if title == engine.SILHOUETTE_GROUPS:
        return frame.assign(Cluster=frame["Cluster"].map(word))
    if title == engine.OMITTED_SHEET:
        return frame.assign(Reason=frame["Reason"].map(reason))
    return frame
