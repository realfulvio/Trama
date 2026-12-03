"""Italian and English captions for the generalized ESD results."""

import pandas as pd

from .i18n import tr, translate_message
from .rosner_esd import (
    COLUMN, DISCARDED, EXCEEDS, FLAGGED, FLAGGED_COUNT, IDENTITY, IS_FLAGGED, LAMBDA, N_VALID, NOTE,
    REQUESTED, R_STAT, SOURCE_ROW, STATUS, STEP, STOPPING, SUMMARY, VALUE, _STATUS_KEYS,
)

_SHEETS = {
    "Summary": "rosner.sheet.summary",
    "Steps": "rosner.sheet.steps",
    "Flagged observations": "rosner.sheet.flagged",
}
_HEADERS = {
    COLUMN: "rosner.header.column",
    N_VALID: "rosner.header.n",
    DISCARDED: "rosner.header.discarded",
    REQUESTED: "rosner.header.requested",
    STOPPING: "rosner.header.stopping",
    FLAGGED_COUNT: "rosner.header.flagged_count",
    STATUS: "rosner.header.status",
    NOTE: "rosner.header.note",
    STEP: "rosner.header.step",
    SOURCE_ROW: "rosner.header.source",
    IDENTITY: "rosner.header.id",
    VALUE: "rosner.header.value",
    R_STAT: "rosner.header.r",
    LAMBDA: "rosner.header.lambda",
    EXCEEDS: "rosner.header.exceeds",
    IS_FLAGGED: "rosner.header.flagged",
}


def labels(title, frame=None):
    """Sheet caption and column captions. Column names and row ids are not captions."""
    del frame
    headers = {name: tr(key) for name, key in _HEADERS.items()}
    return tr(_SHEETS.get(title, title)), headers


def cells(title, frame):
    """Translated status, notes and yes/no flags. Numbers and identities stay as stored."""
    del title
    shown = frame.copy()
    if STATUS in shown:
        shown[STATUS] = [tr(_STATUS_KEYS.get(value, value)) for value in shown[STATUS]]
    if NOTE in shown:
        shown[NOTE] = [translate_message(value, "rosner.note.") if isinstance(value, str) else value
                       for value in shown[NOTE]]
    yes, no = tr("rosner.value.yes"), tr("rosner.value.no")
    for name in (EXCEEDS, IS_FLAGGED):
        if name in shown:
            shown[name] = ["" if pd.isna(value) else yes if bool(value) else no for value in shown[name]]
    return shown


def status_key(code):
    """The catalog key of a stored status code, used by the status color."""
    return _STATUS_KEYS.get(code, "")
