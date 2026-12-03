"""Italian and English captions for Quade's test results."""

from .i18n import tr, translate_message
from .quade import (
    ASSIGNMENTS, BLOCK_LABEL, COMPLETE, CONDITION, CONDITIONS_SHEET, DF1, DF2, DISCARDED_COUNT,
    DISCARDED_SHEET, EFFECTIVE, F_STAT, NOTE, P_F, P_PERM, REASON, REPLICATIONS, REQUESTED, SEED_COLUMN,
    STATUS, SUMMARY, TAIL_COUNT, TOTAL,
)
from .quade_text import EN

_SHEETS = {
    SUMMARY: "quade.sheet.summary",
    CONDITIONS_SHEET: "quade.sheet.conditions",
    DISCARDED_SHEET: "quade.sheet.discarded",
}
_HEADERS = {
    REQUESTED: "quade.header.requested",
    EFFECTIVE: "quade.header.effective",
    STATUS: "quade.header.status",
    F_STAT: "quade.header.f",
    DF1: "quade.header.df1",
    DF2: "quade.header.df2",
    P_F: "quade.header.p_f",
    P_PERM: "quade.header.p_perm",
    ASSIGNMENTS: "quade.header.assignments",
    TAIL_COUNT: "quade.header.tail",
    REPLICATIONS: "quade.header.replications",
    SEED_COLUMN: "quade.header.seed",
    COMPLETE: "quade.header.complete",
    DISCARDED_COUNT: "quade.header.discarded",
    NOTE: "quade.header.note",
    CONDITION: "quade.header.condition",
    TOTAL: "quade.header.total",
    BLOCK_LABEL: "quade.header.block",
    REASON: "quade.header.reason",
}
_STATUS = {
    "ok": "quade.status.ok",
    "constant": "quade.status.constant",
    "zero_residual": "quade.status.zero_residual",
}
_REASONS = {"missing": "quade.reason.missing", "excluded": "quade.reason.excluded"}
_NOTES = sorted((item for key, item in EN.items() if key.startswith("quade.note.")), key=len, reverse=True)


def labels(title, frame=None):
    """Sheet caption and column captions. Condition names and block labels are cell values, not captions."""
    names = () if frame is None else frame.columns
    headers = {name: tr(_HEADERS[name]) for name in names if name in _HEADERS}
    return tr(_SHEETS.get(title, title)), headers


def cells(title, frame):
    """Translated methods, status, reasons and notes. Condition names and block labels stay as stored."""
    shown = frame.copy()
    if title == SUMMARY:
        for name in (REQUESTED, EFFECTIVE):
            if name in shown:
                shown[name] = [translate_message(str(value), "quade.choice.") for value in shown[name]]
        if STATUS in shown:
            shown[STATUS] = [tr(_STATUS.get(value, value)) for value in shown[STATUS]]
        if NOTE in shown:
            shown[NOTE] = [_note(value) for value in shown[NOTE]]
    if title == DISCARDED_SHEET and REASON in shown:
        shown[REASON] = [tr(_REASONS.get(value, value)) for value in shown[REASON]]
    return shown


def _note(value):
    if not isinstance(value, str) or not value:
        return value
    translated = translate_message(value, "quade.note.")
    if translated != value:
        return translated
    for english in _NOTES:
        if value.startswith(english):
            rest = value[len(english):].lstrip()
            return f"{translate_message(english, 'quade.note.')} {_note(rest)}".rstrip()
    return value
