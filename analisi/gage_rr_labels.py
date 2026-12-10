"""Titles, headers, fixed words and settings of the Gage R&R tables, in the active language.

The engine writes canonical English frames (they are what a copy, an export, a linked graph and a linked table read).
The result view shows the short sheet names (Design, Omitted rows, ANOVA, Variance components, Means, Summary,
Settings) translated, the fixed headers, sources, kinds, notes and reasons, and keeps worksheet text (column names,
parts, operators, identifiers) literal.
"""
import pandas as pd

from . import gage_rr as engine
from .gage_rr_text import HEADER_PREFIX, SETTINGS, SHEET_PREFIX, WORDS
from .i18n import active_language, tr

# Settings and statistics whose value is worksheet text or a number: never translated.
_LITERAL = {"Measurement", "Part column", "Operator column", "Replicate column", "Row identifier column",
            "Measurement column (original units)"}
_WORD_COLUMNS = ("Source", "Kind", "Within", "F denominator", "Note", "Model")
_SOURCES = {engine.SOURCE_PART, engine.SOURCE_OPERATOR, engine.SOURCE_INTERACTION, engine.REPEATABILITY,
            engine.REPRODUCIBILITY, engine.GRR, engine.PART_TO_PART, engine.TOTAL_VARIATION}


def owns(title, frame=None):
    return title in engine.SHEETS


def labels(title, frame=None):
    """(caption, header names) of the table ``title``: short translated sheet names in both languages."""
    if title not in engine.SHEETS:
        return str(title), {}
    caption = tr(SHEET_PREFIX + title)
    crossed_design = title == engine.DESIGN and not _nested_design(frame)
    if active_language() == "en" or crossed_design:  # the crossed design columns are operators: worksheet text
        return caption, {}
    names = {}
    for name in (frame.columns if frame is not None else ()):
        key = HEADER_PREFIX + str(name)
        if isinstance(name, str) and tr(key) != key:
            names[name] = tr(key)
    return caption, names


def _nested_design(frame):
    return frame is not None and list(frame.columns) == engine.NESTED_DESIGN_COLUMNS


def notice(text):
    """A notice of a Gage R&R result in the active language; component names inside it are translated too."""
    from .gage_rr_text import TEXT
    if not isinstance(text, str) or active_language() == "en":
        return text
    if text == TEXT["notice.zero_total"]:
        return tr("grr.notice.zero_total")
    head, _, tail = TEXT["notice.truncated"].partition("{sources}")
    if text.startswith(head) and text.endswith(tail) and len(text) > len(head) + len(tail):
        sources = text[len(head):len(text) - len(tail)]
        return tr("grr.notice.truncated", sources=", ".join(word(part) for part in sources.split(", ")))
    return text


def word(value):
    if not isinstance(value, str) or active_language() == "en":
        return value
    return WORDS.get(value, value)


def reason(text):
    """A reason ('column: state' parts joined by '; ') in the active language; column names stay literal."""
    if not isinstance(text, str) or not text or active_language() == "en":
        return text
    parts = []
    for part in text.split("; "):
        column, separator, state = part.rpartition(": ")
        if separator and state in engine.REASON_STATES:
            parts.append(f"{column}{separator}{WORDS[state]}")
        else:
            parts.append(WORDS.get(part, part))
    return "; ".join(parts)


def _value(name, value):
    if name in _LITERAL or not isinstance(value, str):
        return value
    if name in ("Model", engine.DESIGN_TYPE):
        return tr(engine.CHOICE_KEYS[value]) if value in engine.CHOICE_KEYS else value
    if name == "Part codes local to each operator":
        return WORDS.get(value, value)
    if name == "Negative estimates reported as zero":
        return ", ".join(WORDS.get(part, part) for part in value.split(", ")) if value != "None" else SETTINGS["None"]
    return SETTINGS.get(value) or WORDS.get(value, value)


def cells(title, frame):
    """``frame`` with the fixed words, and the setting names and fixed sentences, in Italian."""
    if active_language() == "en" or title not in engine.SHEETS:
        return frame
    if title == engine.DESIGN:
        shown = frame.copy(deep=False)
        shown.index = shown.index.rename(tr(HEADER_PREFIX + ("Operator" if _nested_design(frame) else "Part")))
        return shown
    if title in (engine.SETTINGS_SHEET, engine.SUMMARY):
        values = [_value(name, value) for name, value in zip(frame.index, frame["Value"])]
        shown = frame.assign(Value=pd.Series(values, index=frame.index, dtype=object)).rename(
            index=lambda name: SETTINGS.get(name, name) if isinstance(name, str) else name)
        shown.index.name = tr(HEADER_PREFIX + ("Setting" if title == engine.SETTINGS_SHEET else "Statistic"))
        return shown
    changes = {name: frame[name].map(word) for name in _WORD_COLUMNS if name in frame.columns}
    if "Reason" in frame.columns:
        changes["Reason"] = frame["Reason"].map(reason)
    return frame.assign(**changes) if changes else frame
