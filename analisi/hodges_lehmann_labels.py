"""Titles and fixed words of the Hodges–Lehmann sheet, in the active language.

The engine stores canonical English. The result view translates the sheet title, the row names
and the fixed outcome and note. Group names stay literal.
"""
from . import hodges_lehmann as engine
from .i18n import tr

_ROWS = {
    "First group": "hl.row.first",
    "Second group": "hl.row.second",
    "N first": "hl.row.n_first",
    "N second": "hl.row.n_second",
    "Differences": "hl.row.differences",
    "Direction": "hl.row.direction",
    "Requested level": "hl.row.level",
    "Estimate": "hl.row.estimate",
    "Lower limit": "hl.row.lower",
    "Upper limit": "hl.row.upper",
    "Actual coverage": "hl.row.coverage",
    "Critical index": "hl.row.index",
    "Outcome": "hl.row.outcome",
    "Note": "hl.row.note",
}
_OUTCOMES = {
    engine.OK: "hl.outcome.ok",
    engine.TIES: "hl.outcome.ties",
    engine.BUDGET: "hl.outcome.budget",
    engine.INSUFFICIENT: "hl.outcome.insufficient",
    engine.UNREPRESENTABLE: "hl.outcome.unrepresentable",
}


def labels(title, frame):
    if title != engine.SHEET:
        return str(title), {}
    return tr("hl.sheet"), {}


def cells(title, frame):
    if title != engine.SHEET or frame is None:
        return frame
    display = frame.rename(index={name: tr(key) for name, key in _ROWS.items() if name in frame.index})
    outcome_key = _OUTCOMES.get(frame.at["Outcome", "Value"]) if "Outcome" in frame.index else None
    if outcome_key:
        display.at[tr("hl.row.outcome"), "Value"] = tr(outcome_key)
    if "Note" in frame.index:
        display.at[tr("hl.row.note"), "Value"] = _note(frame.at["Note", "Value"])
    if "Direction" in frame.index:
        first = frame.at["First group", "Value"]
        second = frame.at["Second group", "Value"]
        display.at[tr("hl.row.direction"), "Value"] = tr("hl.direction", first=first, second=second)
    return display


def _note(text):
    parts = []
    if engine.NOTE_MODEL in str(text):
        parts.append(tr("hl.note.model"))
    if engine.NOTE_TIES in str(text):
        parts.append(tr("hl.note.ties"))
    elif engine.NOTE_BUDGET in str(text):
        parts.append(tr("hl.note.budget"))
    elif engine.NOTE_INSUFFICIENT in str(text):
        parts.append(tr("hl.note.insufficient"))
    elif engine.NOTE_UNREPRESENTABLE in str(text):
        parts.append(tr("hl.note.unrepresentable"))
    elif "two-sided" in str(text):
        parts.append(tr("hl.note.interval"))
    return " ".join(parts) if parts else text
