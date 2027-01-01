"""Titles and fixed words of the paired Hodges–Lehmann sheet, in the active language.

The engine stores canonical English. The result view translates the sheet title, the row names
and the fixed outcome, note, direction, method and zero convention.
"""
from . import wilcoxon_walsh as engine
from .i18n import tr

_ROWS = {
    "Pairs": "walsh.row.pairs",
    "Zero differences": "walsh.row.zeros",
    "Walsh averages": "walsh.row.averages",
    "Zero convention": "walsh.row.zero_policy",
    "Direction": "walsh.row.direction",
    "Requested level": "walsh.row.level",
    "Estimate": "walsh.row.estimate",
    "Raw median": "walsh.row.raw",
    "Lower limit": "walsh.row.lower",
    "Upper limit": "walsh.row.upper",
    "Actual coverage": "walsh.row.coverage",
    "Critical index": "walsh.row.index",
    "Interval method": "walsh.row.method",
    "Outcome": "walsh.row.outcome",
    "Note": "walsh.row.note",
}
_OUTCOMES = {
    engine.OK: "walsh.outcome.ok",
    engine.ZEROS: "walsh.outcome.zeros",
    engine.TIES: "walsh.outcome.ties",
    engine.BUDGET: "walsh.outcome.budget",
    engine.SMALL: "walsh.outcome.small",
    engine.UNREPRESENTABLE: "walsh.outcome.unrepresentable",
}
_ZEROS = {"Discard": "walsh.zero.discard", "Pratt": "walsh.zero.pratt"}


def labels(title, frame):
    if title != engine.SHEET:
        return str(title), {}
    return tr("walsh.sheet"), {}


def cells(title, frame):
    if title != engine.SHEET or frame is None:
        return frame
    display = frame.rename(index={name: tr(key) for name, key in _ROWS.items() if name in frame.index})
    outcome_key = _OUTCOMES.get(frame.at["Outcome", "Value"]) if "Outcome" in frame.index else None
    if outcome_key:
        display.at[tr("walsh.row.outcome"), "Value"] = tr(outcome_key)
    if "Note" in frame.index:
        display.at[tr("walsh.row.note"), "Value"] = _note(frame.at["Note", "Value"])
    if "Direction" in frame.index:
        display.at[tr("walsh.row.direction"), "Value"] = tr("walsh.direction")
    if "Interval method" in frame.index:
        display.at[tr("walsh.row.method"), "Value"] = tr("walsh.method")
    if "Zero convention" in frame.index:
        policy = _ZEROS.get(frame.at["Zero convention", "Value"])
        if policy:
            display.at[tr("walsh.row.zero_policy"), "Value"] = tr(policy)
    return display


def _note(text):
    parts = []
    if engine.NOTE_MODEL in str(text):
        parts.append(tr("walsh.note.model"))
    if engine.NOTE_ZEROS in str(text):
        parts.append(tr("walsh.note.zeros"))
    elif engine.NOTE_TIES in str(text):
        parts.append(tr("walsh.note.ties"))
    elif engine.NOTE_BUDGET in str(text):
        parts.append(tr("walsh.note.budget"))
    elif engine.NOTE_SMALL in str(text):
        parts.append(tr("walsh.note.small"))
    elif engine.NOTE_UNREPRESENTABLE in str(text):
        parts.append(tr("walsh.note.unrepresentable"))
    elif engine.NOTE_INTERVAL in str(text):
        parts.append(tr("walsh.note.interval"))
    return " ".join(parts) if parts else text
