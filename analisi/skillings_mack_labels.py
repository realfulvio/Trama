"""Italian and English captions for Skillings–Mack results."""

from .i18n import translate_message
from .skillings_mack import (
    ADJUSTED, ASSIGNMENTS, BLOCK_COUNT, BLOCK_LABEL, BLOCK_REASON, BLOCKS_SHEET, CO_SHEET,
    COMPONENTS, CONDITION, CONDITIONS_SHEET, DF, DISCARDED_COUNT, EFFECTIVE, EXCLUDED_CELLS,
    INCLUDED, MISSING_CELLS, NOTE, OBSERVED, P_CHI2, P_PERM, Q_STAT, REPLICATIONS, REQUESTED,
    SEED_COLUMN, STATUS, SUMMARY, TAIL_COUNT,
)
from .skillings_mack_text import text

_SHEETS = {
    SUMMARY: "sm.sheet.summary",
    CONDITIONS_SHEET: "sm.sheet.conditions",
    CO_SHEET: "sm.sheet.cooccurrence",
    BLOCKS_SHEET: "sm.sheet.blocks",
}
_HEADERS = {
    REQUESTED: "sm.header.requested",
    EFFECTIVE: "sm.header.effective",
    Q_STAT: "sm.header.q",
    DF: "sm.header.df",
    P_CHI2: "sm.header.p_chi2",
    P_PERM: "sm.header.p_perm",
    ASSIGNMENTS: "sm.header.assignments",
    TAIL_COUNT: "sm.header.tail",
    REPLICATIONS: "sm.header.replications",
    SEED_COLUMN: "sm.header.seed",
    INCLUDED: "sm.header.included",
    DISCARDED_COUNT: "sm.header.discarded",
    MISSING_CELLS: "sm.header.missing",
    EXCLUDED_CELLS: "sm.header.excluded",
    COMPONENTS: "sm.header.components",
    STATUS: "sm.header.status",
    NOTE: "sm.header.note",
    CONDITION: "sm.header.condition",
    BLOCK_COUNT: "sm.header.blocks",
    ADJUSTED: "sm.header.sum",
    BLOCK_LABEL: "sm.header.block",
    OBSERVED: "sm.header.observed",
    BLOCK_REASON: "sm.header.reason",
}
_SUMMARY_TEXT = (REQUESTED, EFFECTIVE, STATUS, NOTE)
_BLOCK_TEXT = (STATUS, BLOCK_REASON)


def labels(title, frame):
    """Translate a sheet title and its fixed headers. Condition names stay as written."""
    names = []
    if frame.index.name and not (title == CO_SHEET and frame.index.name in frame.columns):
        names.append(frame.index.name)
    if title == CO_SHEET:
        names = [name for name in names if name == CONDITION]
    else:
        names.extend(frame.columns)
    headers = {name: translate_message(text(key), "sm.") for name, key in _HEADERS.items() if name in names}
    return translate_message(text(_SHEETS[title]), "sm."), headers


def cells(title, frame):
    """Translate stored English words. Block labels and condition names stay as written."""
    shown = frame.copy()
    if title == SUMMARY:
        for name in _SUMMARY_TEXT:
            if name in shown.columns:
                shown[name] = [_translate(value) for value in shown[name]]
    elif title == BLOCKS_SHEET:
        for name in _BLOCK_TEXT:
            if name in shown.columns:
                shown[name] = [_translate(value) for value in shown[name]]
    return shown


def _translate(value):
    if not isinstance(value, str) or not value:
        return value
    return translate_message(value, "sm.")
