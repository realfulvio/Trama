"""Sheet names, headers and fixed words of the pivot table result, in the active language.

The engine writes canonical English frames (what a copy, an export, a linked graph and a linked table read). The
result view translates the sheet names, the fixed headers, the kinds and roles, the statistics, the settings and the
two special labels ``[Total]`` and ``[Missing level]``; worksheet text (key columns, levels, aliases) stays literal.
"""
import re

import pandas as pd

from . import pivot_table as engine
from .i18n import active_language, tr
from .pivot_table_text import SETTINGS, WORDS

_SPECIAL = {engine.TOTAL_LABEL, engine.MISSING_LABEL}
_WORD_COLUMNS = ("Kind", "Role", "Aggregation")
_NUMBERED = re.compile(r"(Row key|Measure) (\d+)(.*)\Z")


def owns(title, frame=None):
    return title in engine.SHEETS


def _special_header(name, special):
    for label in special:
        suffix = f" · {label}"
        if isinstance(name, str) and name.endswith(suffix):
            return name[:-len(suffix)] + f" · {WORDS[label]}"
    return None


def _pivot_specials(frame):
    """Result columns whose level is the total or the missing level, from the provenance."""
    provenance = frame.attrs.get(engine.PROVENANCE) if frame is not None else None
    if provenance is None or provenance.column_key is None:
        return {}
    specials = {}
    for name, spec in zip(provenance.titles, provenance.columns):
        if spec is None:
            continue
        code = spec[0]
        if code == engine._ALL:
            specials[name] = engine.TOTAL_LABEL
        elif provenance.column_levels[code].kind == engine.MISSING:
            specials[name] = engine.MISSING_LABEL
    return specials


def labels(title, frame=None):
    """(caption, header names) of the table ``title``."""
    if title not in engine.SHEETS:
        return str(title), {}
    caption = tr(f"pivot.sheet.{title}")
    if active_language() == "en":
        return caption, {}
    names = {}
    if title == engine.PIVOT:
        for name, label in _pivot_specials(frame).items():
            shown = _special_header(name, (label,))
            if shown is not None:
                names[name] = shown
        return caption, names
    for name in (frame.columns if frame is not None else ()):
        key = f"pivot.header.{name}"
        if isinstance(name, str) and tr(key) != key:
            names[name] = tr(key)
    return caption, names


def word(value):
    if not isinstance(value, str) or active_language() == "en":
        return value
    return WORDS.get(value, value)


def setting(name):
    if active_language() == "en" or not isinstance(name, str):
        return name
    if name in SETTINGS:
        return SETTINGS[name]
    match = _NUMBERED.match(name)
    if match:
        template = SETTINGS.get(f"{match.group(1)} {{number}}{match.group(3)}")
        if template:
            return template.format(number=match.group(2))
    return name


def cells(title, frame):
    """``frame`` with the fixed words in Italian; worksheet text untouched."""
    if active_language() == "en" or title not in engine.SHEETS or frame is None:
        return frame
    shown = frame.copy(deep=False)
    if title == engine.PIVOT:
        provenance = frame.attrs.get(engine.PROVENANCE)
        # Without a provenance (the preview) only the key columns hold text: every text column is looked at.
        keys = provenance.rows_keys if provenance is not None else [
            name for name in shown.columns if shown[name].dtype == object]
        for name in keys:
            if name in shown.columns:
                shown[name] = pd.Series([WORDS[value] if isinstance(value, str) and value in _SPECIAL else value
                                         for value in shown[name]], index=shown.index, dtype=object)
        return shown
    if title in (engine.ROWS, engine.COLUMNS):
        for name in _WORD_COLUMNS:
            if name in shown.columns:
                shown[name] = pd.Series([word(value) for value in shown[name]], index=shown.index, dtype=object)
        if "Label" in shown.columns:
            shown["Label"] = pd.Series([WORDS[value] if isinstance(value, str) and value in _SPECIAL else value
                                        for value in shown["Label"]], index=shown.index, dtype=object)
        return shown
    if title == engine.SOURCE_MAP and "Column level" in shown.columns:
        shown["Column level"] = pd.Series([WORDS[value] if isinstance(value, str) and value in _SPECIAL else value
                                           for value in shown["Column level"]], index=shown.index, dtype=object)
        return shown
    if title == engine.OMITTED and "Reason" in shown.columns:
        prefix = "Missing key: "
        shown["Reason"] = pd.Series([("Chiave mancante: " + value[len(prefix):]) if isinstance(value, str)
                                     and value.startswith(prefix) else value for value in shown["Reason"]],
                                    index=shown.index, dtype=object)
        return shown
    if title == engine.SETTINGS:
        literal = {"Column key"}
        names = [setting(name) for name in shown["Setting"]]
        values = []
        for name, value in zip(shown["Setting"], shown["Value"]):
            statistic = isinstance(name, str) and name.endswith(" statistic")
            fixed = name in ("Missing keys", "Total row", "Total column") or statistic or (
                name in literal and value == "None")
            values.append(word(value) if fixed else value)
        shown["Setting"] = pd.Series(names, index=shown.index, dtype=object)
        shown["Value"] = pd.Series(values, index=shown.index, dtype=object)
        return shown
    return shown


__all__ = ["cells", "labels", "owns", "setting", "word"]
