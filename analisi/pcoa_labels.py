"""Titles, headers, fixed words and settings of the Principal coordinates and PERMDISP tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export, a linked graph and a linked table read).
The result view shows the sheet names, the fixed headers, the status, distance and source words and the settings sheet
translated, and keeps worksheet text (column names, groups, identifiers) literal. Axis columns read "Asse k".
"""
import re

import pandas as pd

from . import pcoa as engine
from .i18n import active_language, tr
from .pcoa_text import HEADER_PREFIX, LIMITS, SETTINGS, SHEET_PREFIX

_WORDS = {engine.OK: "pcoa.word.ok", engine.RANK_ZERO: "pcoa.word.rank_zero", engine.ONE_AXIS: "pcoa.word.one_axis",
          engine.RESIDUAL_ZERO: "pcoa.word.residual_zero", engine.RESIDUAL_ZERO_MEDIAN: "pcoa.word.residual_zero_median",
          engine.STATUS_SINGLE: "pcoa.word.single_blocks",
          engine.STATUS_COUNT: "pcoa.word.enumeration_count", engine.STATUS_WORK: "pcoa.word.enumeration_work",
          engine.REASON_SINGLE: "pcoa.word.reason_single", engine.REASON_COUNT: "pcoa.word.reason_count",
          engine.REASON_WORK: "pcoa.word.reason_work", engine.REASON_RESIDUAL: "pcoa.word.reason_residual",
          engine.NOT_REQUESTED: "pcoa.word.not_requested",
          engine.YES: "pcoa.word.yes", engine.NO: "pcoa.word.no", engine.NONE: "pcoa.word.none",
          engine.SOURCE_GROUPS: "pcoa.word.groups", engine.SOURCE_RESIDUAL: "pcoa.word.residual",
          engine.SOURCE_TOTAL: "pcoa.word.total", **engine.CHOICE_KEYS}
_STATE = {engine.MISSING: "pcoa.word.missing", engine.EXCLUDED: "pcoa.word.excluded", engine.TEXT: "pcoa.word.text",
          engine.INFINITE: "pcoa.word.infinite"}
_FIXED = {engine.SUMMARY: engine.SUMMARY_COLUMNS, engine.EIGEN: engine.EIGEN_COLUMNS,
          engine.COORDINATES: (*engine.ROW_COLUMNS, "Group"),
          engine.DISTANCES_SHEET: (*engine.ROW_COLUMNS, "Group", engine.DISTANCE_COLUMN, engine.MEDIAN_DISTANCE_COLUMN),
          engine.GROUPS_SHEET: engine.GROUPS_COLUMNS, engine.TABLE: engine.TABLE_COLUMNS,
          engine.PAIRS_SHEET: engine.PAIRS_COLUMNS, engine.CENTERS_SHEET: ("Group",),
          engine.OMITTED_SHEET: engine.OMITTED_COLUMNS, engine.SETTINGS_SHEET: ("Value",)}
# Settings whose value is worksheet text or a number, never a fixed word.
_LITERAL = {"Variables", "Group", "Row identifier column", "N", "Omitted rows", "Positive axes", "Permutations", "Seed",
            "Minimum eigenvalue (original)", "Lingoes constant", "Blocks", "Single-row blocks"}
_AXIS = re.compile(r"Axis (\d+)")


def owns(title, frame=None):
    return title in engine.SHEETS


def labels(title, frame=None):
    """(caption, header names) of the table ``title``."""
    if title not in engine.SHEETS:
        return str(title), {}
    if (title == engine.DISTANCES_SHEET and frame is not None
            and engine.MEDIAN_DISTANCE_COLUMN in frame.columns):
        caption = tr("pcoa.graph.dispersion_median")
    else:
        caption = tr(SHEET_PREFIX + title)
    if active_language() == "en":
        return caption, {}
    fixed = set(_FIXED.get(title, ()))
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and name in fixed and tr(key) != key:
            names[name] = tr(key)
        elif title in (engine.COORDINATES, engine.CENTERS_SHEET) and isinstance(name, str) and _AXIS.fullmatch(name):
            names[name] = tr("pcoa.graph.axis_plain", axis=_AXIS.fullmatch(name).group(1))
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


def status_text(value):
    """A summary status, including a spatial-median failure that names the groups."""
    if isinstance(value, str) and value.startswith(engine.MEDIAN_FAILURE_MANY):
        return tr("pcoa.word.median_groups", groups=value[len(engine.MEDIAN_FAILURE_MANY):])
    if isinstance(value, str) and value.startswith(engine.MEDIAN_FAILURE_ONE):
        return tr("pcoa.word.median_group", group=value[len(engine.MEDIAN_FAILURE_ONE):])
    return word(value)


def _setting(name, value):
    if not isinstance(value, str):
        return value
    if name in ("Group", "Block", "Reference group") and value not in (engine.NONE, "None (the whole sample is one block)"):
        return value  # a worksheet column or a group level
    if name == "Pairwise comparisons" and isinstance(value, str) and value.startswith(engine.PAIRS_REFERENCE + ": "):
        return SETTINGS[engine.PAIRS_REFERENCE] + value[len(engine.PAIRS_REFERENCE):]
    if isinstance(value, str) and value.startswith("Spatial median did not converge"):
        return status_text(value)
    if name in _LITERAL:
        return value
    if name == "Limits" and value == LIMITS[0].format(**engine.LIMIT_VALUES):
        return LIMITS[1].format(**{key: number.replace(",", ".") for key, number in engine.LIMIT_VALUES.items()})
    if name == "Reference":
        return value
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
        shown = frame.assign(Distance=frame["Distance"].map(word),
                             **{"Dispersion test": frame["Dispersion test"].map(word),
                                "Status": frame["Status"].map(status_text)})
        return shown.assign(Group=[word(value) if value == engine.NONE else value for value in frame["Group"]])
    if title == engine.TABLE:
        return frame.assign(Source=frame["Source"].map(word))
    if title == engine.OMITTED_SHEET:
        return frame.assign(Reason=frame["Reason"].map(reason))
    if title == engine.PAIRS_SHEET:
        return frame.assign(Reason=frame["Reason"].map(lambda value: word(value) if value else value))
    return frame
